"""Attribution, failure and deletion across manual quiet-window work."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from test_companion import turn
from test_features import change, put, read, setup, space
from test_forget import visible
from test_memory import correct, note
from test_retrieval import conversation_scope
from test_windows_coaching import annotate

from ada.models import now_ms
from ada.night_evidence import extractable, parse_sentence
from ada.providers import Completion
from ada.records import DAY


class Reader:
    match = staticmethod(parse_sentence)

    def __init__(self):
        self.calls = 0
        self.hook = None
        self.corrupt = False
        self.made_up = False

    def complete(self, messages, schema, *, cancel, timeout, temperature):
        self.calls += 1
        assert schema["title"] == "NightExtraction" and temperature == 0
        if self.hook:
            self.hook()
        items = json.loads(messages[-1]["content"])["items"]
        assert "password" not in str(items).casefold()
        if self.corrupt:
            return Completion("{", "fixture")
        facts = []
        for k, item in items.items():
            match = self.match(item)
            if match:
                facts.append(
                    dict(
                        key=k,
                        subject="user",
                        predicate=match.predicate,
                        value="invented" if self.made_up else match.value,
                        start=0,
                        end=len(item),
                        utterance="statement",
                    )
                )
        return Completion(json.dumps(dict(facts=facts)), "fixture")


def begin(h, automatic=True):
    setup(h, "forget,memory_changes,said_by,word_fixes,night_memory,auto_memory")
    h["settings"].conversation_deletion_enabled = True
    f = h["app"].state.features
    f.generation.provider = Reader()
    cid, sid = conversation_scope(h)
    if not automatic:
        put(h, change(h, sid, "auto_memory", False))
    for name in ["mind", "forget", "memory_changes", "said_by", "word_fixes", "night_memory"] + (
        ["auto_memory"] if automatic else []
    ):
        put(h, change(h, sid, name))
    return cid, sid, f


def sentence(h, cid, sid, text, origin="typed"):
    rid, _ = turn(h, cid, text)
    annotate(h, cid, sid, rid, text, origin, revision=read(h, sid)["revision"])
    return rid


def view(h, sid, cid=None, who="a", status=200):
    r = h["client"].get(
        f"/v1/scopes/{sid}/memory/ideas",
        params=dict(conversation_id=cid) if cid else {},
        headers=h.get(who, {}),
    )
    assert r.status_code == status, r.text
    return r.json()


def packet(h, sid, action, **more):
    st = read(h, sid)
    return dict(
        action=action,
        epoch=st["epoch"],
        expected_revision=st["revision"],
        operation_id=str(uuid4()),
        **more,
    )


def action(h, sid, name=None, *, body=None, status=200, **more):
    r = h["client"].post(
        f"/v1/scopes/{sid}/memory/ideas", headers=h["a"], json=body or packet(h, sid, name, **more)
    )
    assert r.status_code == status, r.text
    return r.json()


def enroll(h, cid, sid, enable=True):
    return action(
        h,
        sid,
        "allow" if enable else "exclude",
        conversation_id=cid,
        stamp=view(h, sid, cid)["stamp"],
    )


def quiet(f):
    tick = now_ms() + 31 * 60000
    f.nights.clock = lambda: tick
    return tick


def test_corpus():
    for i in range(20):
        for line in (
            f"I prefer cobalt{i}.",
            f"I use relay{i}.",
            f"My favorite color is violet{i}.",
        ):
            m = parse_sentence(line)
            assert m and m.safe and m.value in line and extractable(line)
        for line in (
            f"I prefer X{i}?",
            f"I wish I used X{i}.",
            f"I prefer secret password {i}.",
            f"My friend likes X{i}.",
            f'I said "I prefer X{i}".',
            f"I prefer X{i} as a joke.",
            f"I would use X{i} if I had to.",
            f"I prefer X{i} but no longer use it.",
        ):
            assert not extractable(line)


def test_scan_reuses_verified_links_only_inside_one_selection(harness, monkeypatch):
    from ada import records
    from ada.models import User
    from ada.night_memory import select_batch

    h = harness
    cid, sid, f = begin(h)
    for name in ("quartz", "copper", "violet"):
        sentence(h, cid, sid, f"I prefer {name}.")
    quiet(f)
    for _ in range(2):
        assert action(h, sid, "run")["result"] == "reviewed"
    scans = []
    original = records.edge_rows

    def counted(db, user, history, scope=None):
        scans.append((user.id, scope))
        return original(db, user, history, scope)

    monkeypatch.setattr(records, "edge_rows", counted)
    with h["sessions"].begin() as db:
        store = f.nights.store(db, db.get(User, h["a_id"]), sid)
        for repeat in (1, 2):
            status, batch = select_batch(f, store)
            assert status == "ready" and batch.spans[0].text == "I prefer violet."
            assert scans == [(h["a_id"], sid)] * repeat


def test_selected_source_review_and_exact_approval(harness):
    h = harness
    cid, sid, f = begin(h, False)
    view(h, sid, cid, None, 401)
    view(h, sid, cid, "b", 404)
    view(h, space(h), cid, status=404)
    assert not enroll(h, cid, sid, False)["allowed"]
    sentence(h, cid, sid, "I prefer quartz.")
    sentence(h, cid, sid, "I prefer iron.", "pasted")
    sentence(h, cid, sid, "I use a password.")
    assert action(h, sid, "run")["result"] == "quiet"
    quiet(f)
    assert action(h, sid, "run")["result"] == "empty"
    assert enroll(h, cid, sid)["allowed"]
    out = action(h, sid, "run")
    assert not visible(h, sid)
    (suggestion,) = out["ideas"]
    assert suggestion["quote"] == "I prefer quartz."
    assert suggestion["value"] == "quartz"
    assert f.generation.provider.calls == 1
    op = packet(h, sid, "accept", target=suggestion["id"], stamp=suggestion["stamp"])
    action(h, sid, body=op | dict(stamp=str(uuid4())), status=409)
    action(h, sid, body=op)
    action(h, sid, body=op)
    assert len(visible(h, sid)) == 1
    assert not view(h, sid)["ideas"]
    assert enroll(h, cid, sid, False)["allowed"] is False


def test_night_undo_keeps_manual_edit_and_stops_relearning(harness):
    h = harness
    cid, sid, f = begin(h)
    sentence(h, cid, sid, "I prefer quartz. I use silver.")
    enroll(h, cid, sid)
    quiet(f)
    batch = action(h, sid, "run")
    assert len(batch["saved"]) == 2
    k = next(i for i in batch["saved"] if i["value"] == "silver")
    assert action(h, sid, "run")["result"] == "empty"
    preview = action(h, sid, "undo", night=k["night"])
    assert preview["affected"] == 2
    edit = correct(h, {"id": k["claim"]}, note(h, sid, "I use copper."), value="copper").json()
    action(
        h,
        sid,
        "undo",
        night=k["night"],
        token=preview["token"],
        expires=preview["expires"],
        status=409,
    )
    op = packet(h, sid, "undo", night=k["night"])
    review = action(h, sid, body=op)
    assert review["affected"] == 1 and review["protected"] == 1
    op |= dict(token=review["token"], expires=review["expires"])
    action(h, sid, body=op)
    action(h, sid, body=op)
    assert visible(h, sid) == {edit["id"]}
    sentence(h, cid, sid, "I prefer quartz.")
    quiet(f)
    action(h, sid, "run")
    assert visible(h, sid) == {edit["id"]}


def test_fabrication_retry_and_provider_failure(harness):
    h = harness
    cid, sid, f = begin(h)
    sentence(h, cid, sid, "I prefer quartz.")
    enroll(h, cid, sid)
    tick = quiet(f)
    r = f.generation.provider
    r.made_up = True
    assert not action(h, sid, "run")["saved"]
    assert not action(h, sid, "run")["ideas"]
    assert r.calls == 1
    f.nights.clock = lambda: tick + 21 * 3600000
    action(h, sid, "run")
    assert r.calls == 2
    f.nights.clock = lambda: tick + 2 * DAY
    action(h, sid, "run")
    assert r.calls == 2
    sentence(h, cid, sid, "I use copper.")
    r.corrupt = True
    for i in range(3):
        f.generation._backoff.clear()
        assert action(h, sid, "run", status=502)["detail"] == "invalid_feature_output"
    assert view(h, sid)["quarantined"] == 1
    assert not visible(h, sid)


def test_concurrent_revocation_and_cancellation(harness):
    import threading

    h = harness
    cid, sid, f = begin(h)
    sentence(h, cid, sid, "I prefer violet.")
    enroll(h, cid, sid)
    quiet(f)
    reader = f.generation.provider
    started, release = threading.Event(), threading.Event()

    def hold():
        assert h["sessions"].kw["bind"].pool.checkedout() == 0
        started.set()
        assert release.wait(10)

    reader.hook = hold
    with ThreadPoolExecutor(2) as pool:
        run = pool.submit(action, h, sid, "run", status=409)
        try:
            assert started.wait(10)
            action(h, sid, "run", status=409)
            put(h, change(h, sid, "auto_memory", False))
        finally:
            release.set()
        assert run.result()["detail"] in (
            "feature_cancelled",
            "feature_changed",
            "idle_interrupted",
        )
    assert not visible(h, sid)
    put(h, change(h, None, "pause_background"))
    action(h, sid, "run", status=409)


def test_real_deletion_while_model_is_active(harness):
    from test_chat_library import call

    h = harness
    cid, sid, f = begin(h)
    h["settings"].conversation_controls_enabled = True
    sentence(h, cid, sid, "I prefer tungsten.")
    enroll(h, cid, sid)
    quiet(f)

    def drop():
        op = str(uuid4())
        preview = call(h, "/preview", dict(operation_id=op, ids=[cid]))
        call(h, "/confirm", dict(operation_id=op, token=preview["token"]))

    # A manual HTTP request holds the existing owner gate against deletion.
    # Simulate the background worker where deletion can genuinely complete.
    import pytest

    from ada.errors import ServiceError

    f.generation.provider.hook = drop
    with pytest.raises(ServiceError) as exc:
        f.nights.run(None, sid, owner=h["a_id"])
    assert exc.value.status in {404, 409}
    assert not visible(h, sid)
    assert not view(h, sid)["ideas"]
    view(h, sid, cid, status=404)


def test_night_undo_against_an_earlier_image(harness):
    from sqlalchemy import select

    from ada.history_models import HistoryRecord as Row
    from ada.memory_visibility import address
    from ada.models import ClaimSearch, User
    from ada.night_memory import NightAction, night_review
    from ada.operations import deletion_ledger

    h = harness
    cid, sid, f = begin(h)
    sentence(h, cid, sid, "I prefer quartz. I use silver.")
    enroll(h, cid, sid)
    quiet(f)
    saved = action(h, sid, "run")["saved"]
    body = NightAction(**packet(h, sid, "undo", night=saved[0]["night"]))
    secret = "isolated-night-fixture"
    with h["sessions"].begin() as db:
        conn = db.connection()
        keys = f.history.export_keys(conn, secret)
        save = db.begin_nested()
        user = db.get(User, h["a_id"])
        state = f.snapshot(db, user, sid)
        store = f.nights.store(db, user, sid)
        mark = address(store, "user", "preference", "quartz")
        from types import SimpleNamespace

        principal = SimpleNamespace(digest="fixture-session")
        preview = night_review(f, principal, store, state, body)
        assert len(preview.saved) == 2
        night_review(
            f,
            principal,
            store,
            state,
            body.model_copy(update=dict(token=preview.token, expires=preview.expires)),
        )
        floor = deletion_ledger(conn)
        assert "quartz" not in str(floor)
        save.rollback()
        assert conn.execute(select(ClaimSearch.claim_id).where(ClaimSearch.scope_id == sid)).first()
        f.history.recover(conn, keys, secret, floor)
        assert not conn.execute(
            select(ClaimSearch.claim_id).where(ClaimSearch.scope_id == sid)
        ).first()
        assert conn.execute(select(Row.id).filter_by(kind="memory_block", anchor=mark)).first()
        assert len(conn.execute(select(Row.id).filter_by(kind="memory_hidden")).all()) == 2


def test_automatic_limit_defers_remaining_work(harness):
    h = harness
    cid, sid, f = begin(h)
    text = " ".join(f"I use device{i}." for i in range(51))
    sentence(h, cid, sid, text)
    enroll(h, cid, sid)
    tick = quiet(f)
    for _ in range(3):
        out = action(h, sid, "run")
    assert len(out["saved"]) == 50 and out["result"] == "limit"
    assert action(h, sid, "run")["result"] == "empty"
    f.nights.clock = lambda: tick + DAY
    assert len(action(h, sid, "run")["saved"]) == 1
    assert len(visible(h, sid)) == 51


def test_interruption_rolls_back_the_fact_and_its_cursor(harness, monkeypatch):
    from ada.errors import ServiceError
    from ada.night_memory import NightWork
    from ada.providers import ProviderError

    h = harness
    cid, sid, f = begin(h)
    sentence(h, cid, sid, "I prefer amber.")
    enroll(h, cid, sid)
    tick = quiet(f)
    op = packet(h, sid, "run")

    def truncated():
        raise ProviderError("response_truncated")

    f.generation.provider.hook = truncated
    action(h, sid, body=op, status=502)
    f.generation._backoff.clear()
    f.generation.provider.hook = None
    finish = f.idle.finish_in

    def abort(*args):
        finish(*args)
        raise ServiceError(409, "interrupted_after_flush")

    with monkeypatch.context() as patch:
        patch.setattr(f.idle, "finish_in", abort)
        assert action(h, sid, body=op, status=409)["detail"] == "interrupted_after_flush"
    assert not visible(h, sid) and not view(h, sid)["saved"]
    f.nights = NightWork(f)
    f.nights.clock = lambda: tick
    assert len(action(h, sid, body=op)["saved"]) == 1
    assert len(action(h, sid, body=op)["saved"]) == 1
    assert len(visible(h, sid)) == 1
