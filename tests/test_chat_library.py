"""Privacy boundaries, replay and cross-device changes with isolated owners."""

import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import func, select

from ada.history_models import HistoryRecord
from ada.models import Conversation, Event, Request, Source, User

ROOT = "/v1/chat-library"


def uid():
    return str(uuid4())


def call(h, route, payload=None, who="a", status=200):
    r = h["client"].post(ROOT + route, headers=h[who], json=payload or {})
    assert r.status_code == status, r.text
    return r.json()


def enable(h):
    from test_history import TestVault

    h["app"].state.private_history.history.vault = TestVault()
    h["settings"].conversation_controls_enabled = True
    return make_conversation(h)


def counts(h):
    with h["sessions"]() as db:
        return [
            db.scalar(select(func.count()).select_from(model))
            for model in (Conversation, Request, Event, Source, HistoryRecord)
        ] + [db.get(User, h["a_id"]).data_revision]


def test_library_isolation_and_group_replay(harness):
    h = harness
    call(h, "/search", status=404)
    cid, pid = enable(h)
    original = uid()
    first = send(h, cid, "synthetic baseline", original)
    assert first.status_code == 200
    g = dict(operation_id=uid(), name="Lab", shared=True)
    group = call(h, "/groups", g)
    assert call(h, "/groups", g) == group
    call(h, "/groups", dict(g, name="Changed"), status=409)
    new = dict(
        operation_id=uid(),
        group_id=group["id"],
        group_revision=1,
        mode="normal",
        personality_id=pid,
    )
    call(h, "/new", new, "b", 404)
    new_chat = call(h, "/new", new)
    assert new_chat["scope_id"] == group["scope_id"]
    call(h, "/groups", dict(g, operation_id=uid(), id=group["id"], revision=1, name="Updated"))
    call(h, "/new", dict(new, operation_id=uid()), status=409)
    call(h, "/move", dict(operation_id=uid(), id=cid, revision=0, group_id=group["id"]))
    assert call(h, "/search", dict(group_id=group["id"]))["total"] == 2
    assert call(h, "/search", who="b")["total"] == 0
    assert send(h, cid, "synthetic baseline", original).json() == first.json()


def test_incognito_no_persistence(harness):
    h = harness
    enable(h)
    before = counts(h)
    body = dict(
        request_id=uid(),
        content="test-only-marker",
        history=[dict(user="previous", assistant="ok")],
    )
    call(h, "/incognito", dict(body, scope_id=uid()), status=422)
    result = call(h, "/incognito", body)
    assert "test-only-marker" in result["answer"]
    assert h["provider"].calls[-1][-3]["content"] == "previous"
    assert counts(h) == before


def test_private_is_not_evidence_and_replays(harness):
    h = harness
    cid, pid = enable(h)
    scope = call(h, "/search")["items"][0]["scope_id"]
    chat = call(
        h, "/new", dict(operation_id=uid(), mode="private", scope_id=scope, personality_id=pid)
    )
    assert chat["id"] != cid
    before = counts(h)
    turn = dict(id=chat["id"], request_id=uid(), content="secret-synthetic", revision=0)
    call(h, "/private", turn, "b", 404)
    reply = call(h, "/private", turn)
    assert call(h, "/private", turn) == reply
    assert len(h["provider"].calls) == 1
    call(h, "/private", dict(turn, content="change"), status=409)
    assert counts(h)[:4] == before[:4]
    assert call(h, "/open", dict(id=chat["id"]))["history"][0]["user"] == turn["content"]
    call(h, "/open", dict(id=chat["id"]), "b", 404)
    assert send(h, chat["id"], "test").status_code == 404
    send(h, cid, "normal")
    assert "secret-synthetic" not in str(h["provider"].calls[-1])
    with h["sessions"]() as db:
        assert all(
            b"secret-synthetic" not in record.sealed for record in db.scalars(select(HistoryRecord))
        )


def test_delete_freezes_selection_and_fences_replay(harness):
    h = harness
    cid, _ = enable(h)
    rid = uid()
    assert send(h, cid, "remove", rid).status_code == 200
    preview = dict(operation_id=uid(), ids=[cid])
    call(h, "/preview", preview, "b", 404)
    frozen = call(h, "/preview", preview)
    confirm = dict(operation_id=preview["operation_id"], token=frozen["token"])
    call(h, "/confirm", confirm, status=403)
    h["settings"].conversation_deletion_enabled = True
    send(h, cid, "new turn")
    call(h, "/confirm", confirm, status=409)
    fresh = call(h, "/preview", dict(preview, operation_id=uid()))
    confirm = dict(operation_id=fresh["operation_id"], token=fresh["token"])
    result = call(h, "/confirm", confirm)
    assert result == call(h, "/confirm", confirm)
    call(h, "/confirm", confirm, "b", 404)
    assert send(h, cid, "remove", rid).status_code == 410
    assert call(h, "/search")["total"] == 0
    assert call(h, "/changes")["changes"][0]["ids"] == [cid]
    assert call(h, "/changes", who="b")["changes"] == []
    h["settings"].conversation_controls_enabled = False
    assert send(h, cid, "remove", rid).status_code == 410
    assert send(h, cid, "locally drafted message", uid()).status_code == 410


@pytest.mark.parametrize("private", [False, True])
def test_deletion_during_delayed_generation_never_recreates_a_reply(harness, monkeypatch, private):
    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    if private:
        cid = call(h, "/new", dict(operation_id=uid(), personality_id=pid, mode="private"))["id"]
    started, finish = threading.Event(), threading.Event()
    complete = h["provider"].complete

    def delayed(messages):
        started.set()
        assert finish.wait(30)
        return complete(messages)

    monkeypatch.setattr(h["provider"], "complete", delayed)
    rid = uid()
    body = dict(id=cid, request_id=rid, revision=0, content="delayed fixture")
    with ThreadPoolExecutor(max_workers=1) as pool:
        if private:
            reply = pool.submit(h["client"].post, ROOT + "/private", headers=h["a"], json=body)
        else:
            reply = pool.submit(send, h, cid, body["content"], rid)
        try:
            assert started.wait(15)
            plan = call(h, "/preview", dict(operation_id=uid(), ids=[cid]))
            confirm = dict(operation_id=plan["operation_id"], token=plan["token"])
            if private:
                assert not plan["blockers"]
                assert (
                    call(h, "/confirm", confirm, status=409)["detail"]
                    == "owner_operation_in_progress"
                )
            else:
                assert "active_request" in plan["blockers"]
                call(h, "/confirm", confirm, status=409)
        finally:
            finish.set()
        assert reply.result(timeout=20).status_code == 200
    # The arriving reply changes the review, even for encrypted Private turns.
    call(h, "/confirm", confirm, status=409)
    plan = call(h, "/preview", dict(operation_id=uid(), ids=[cid]))
    assert call(h, "/confirm", dict(operation_id=plan["operation_id"], token=plan["token"]))[
        "ids"
    ] == [cid]
    if private:
        call(h, "/private", body, status=410)
        call(h, "/open", dict(id=cid), status=410)
        with h["sessions"]() as db:
            assert db.get(HistoryRecord, (h["a_id"], rid)) is None
    else:
        assert send(h, cid, body["content"], rid).status_code == 410
    assert len(h["provider"].calls) == 1
    assert call(h, "/changes")["changes"][0]["ids"] == [cid]
    assert not call(h, "/changes", who="b")["changes"]


def test_independent_record_repair_does_not_repeat_a_delete(harness, tmp_path, monkeypatch):
    from ada import host_backup
    from ada.host_security import HostError

    h = harness
    cid, _ = enable(h)
    h["settings"].conversation_deletion_enabled = True
    h["settings"].conversation_ledger_directory = str(tmp_path)
    preview = call(h, "/preview", dict(operation_id=uid(), ids=[cid]))
    op = dict(operation_id=preview["operation_id"])
    confirm = dict(**op, token=preview["token"])
    marker = tmp_path / "conversation-ledger.pending"

    def unavailable(*args):
        raise HostError("unavailable")

    monkeypatch.setattr(host_backup, "key", unavailable)
    call(h, "/confirm", confirm, status=503)
    assert call(h, "/search")["total"] == 1
    monkeypatch.setattr(host_backup, "key", lambda _root: "test")
    monkeypatch.setattr(host_backup, "refresh_ledger", unavailable)
    call(h, "/confirm", confirm, status=503)
    assert marker.is_file() and call(h, "/search")["total"] == 0
    call(h, "/status", op, "b", 404)
    assert marker.is_file()
    writes = []
    monkeypatch.setattr(host_backup, "refresh_ledger", lambda *args: writes.append(True))
    result = call(h, "/status", op)
    assert writes and not marker.exists()
    assert call(h, "/confirm", confirm) == result
    assert call(h, "/changes")["changes"] == [result]


def test_quote_survives_without_context_and_stale_restore_is_fenced(harness):
    import pytest
    from sqlalchemy import create_engine
    from test_history import TestVault
    from test_memory import add

    from ada.history import History, check_ledger
    from ada.models import Claim, SourceVersion
    from ada.operations import RecoveryError, deletion_ledger

    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    text = "marker-left 🙂 Cafe\u0301 Python marker-right"
    assert send(h, cid, text).status_code == 200
    with h["sessions"]() as db:
        s = db.scalar(select(SourceVersion).filter_by(content=text))
        source = dict(id=s.id, content=text)
        scope = s.scope_id
    a = text.index("Cafe")
    b = text.index(" marker-right")
    claim = add(h, scope, source, span_start=a, span_end=b).json()
    assert "id" in claim
    with h["sessions"]() as db:
        conn = db.connection()
        before = deletion_ledger(conn)
        if h["backend"] == "sqlite":
            password = "synthetic-key-restore-51"
            key = h["app"].state.private_history.history.export_keys(conn, password)
            snap = conn.connection.driver_connection.serialize()
    preview = call(h, "/preview", dict(operation_id=uid(), ids=[cid], keep=[claim["id"]]))
    assert not preview["blockers"]
    assert preview["memories"][0]["quotes"][0]["quote"] == text[a:b]
    call(h, "/confirm", {k: preview[k] for k in ("token", "operation_id")})
    with h["sessions"]() as db:
        after = deletion_ledger(db.connection())
        assert "Python" not in str(after)
        kept = db.get(Claim, claim["id"])
        assert db.get(SourceVersion, kept.source_version_id).content == text[a:b]
        assert db.get(SourceVersion, source["id"]) is None
        assert not db.scalar(select(Event))
        with pytest.raises(RecoveryError):
            check_ledger(before, after)
        if h["backend"] == "sqlite":
            second = db.connection().connection.driver_connection.serialize()
    kept_route = ROOT + "/retained"
    assert h["client"].get(kept_route, headers=h["a"]).json()[0]["id"] == claim["id"]
    assert not h["client"].get(kept_route, headers=h["b"]).json()
    final = call(h, "/preview", dict(operation_id=uid(), forget=[claim["id"]]))
    assert final["blockers"] == []
    call(h, "/confirm", {k: final[k] for k in ("token", "operation_id")})
    with h["sessions"]() as db:
        last = deletion_ledger(db.connection())
        assert not db.scalar(select(Claim)) and not db.scalar(select(SourceVersion))
        if h["backend"] == "sqlite":
            third = db.connection().connection.driver_connection.serialize()
    if h["backend"] == "sqlite":
        engine = create_engine("sqlite://")
        with engine.begin() as target:
            target.connection.driver_connection.deserialize(snap)
            History(TestVault()).recover(target, key, password, after)
            assert target.execute(select(SourceVersion.content)).scalars().all() == [text[a:b]]
            assert not target.execute(select(Conversation)).first()
        engine.dispose()
        for snapshot in (snap, second, third):
            engine = create_engine("sqlite://")
            with engine.begin() as target:
                target.connection.driver_connection.deserialize(snapshot)
                History(TestVault()).recover(target, key, password, last)
                assert not target.execute(select(SourceVersion)).first()
                assert not target.execute(select(Claim)).first()
                assert not target.execute(select(Conversation)).first()
            engine.dispose()


def test_filtered_freeze_and_protected_generation(harness):
    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    new = dict(personality_id=pid, mode="private", title="Sample")
    ids = [call(h, "/new", dict(new, operation_id=uid()))["id"] for _ in range(4)]
    first = call(h, "/search", dict(query="sAmPle", limit=2))
    assert len(first["items"]) == 2 and first["total"] == 4 and first["cursor"] == 2
    call(h, "/preview", dict(operation_id=uid(), filters={}), status=422)
    call(h, "/private", dict(id=ids[0], request_id=uid(), content="erasable", revision=0))
    review = call(
        h, "/preview", dict(operation_id=uid(), filters=dict(query="Sample"), exclude=ids[2:])
    )
    more = call(h, "/new", dict(new, operation_id=uid()))
    approved = {k: review[k] for k in ("operation_id", "token")}
    assert set(call(h, "/confirm", approved)["ids"]) == set(ids[:2])
    assert call(h, "/search")["total"] == 4
    assert call(h, "/open", dict(id=more["id"]))["history"] == []
    call(h, "/open", dict(id=ids[0]), status=410)
    assert call(h, "/ack", dict(after=1))["sequence"] == 1
    call(h, "/ack", dict(after=2), status=409)


def test_upgrade_populated_chat(harness):
    from alembic import command

    h = harness
    command.downgrade(h["config"], "0024")
    cid, pid = make_conversation(h)
    request_id = uid()
    before = send(h, cid, "migration test", request_id)
    assert before.status_code == 200
    command.upgrade(h["config"], "head")
    command.check(h["config"])
    h["settings"].conversation_controls_enabled = True
    assert send(h, cid, "migration test", request_id).json() == before.json()
    assert len(h["provider"].calls) == 1
    assert call(h, "/search")["items"][0]["mode"] == "normal"


def test_private_uses_only_allowed_space_and_incognito_stream_is_fresh(harness):
    from test_memory import add, note

    h = harness
    cid, pid = enable(h)
    sid = call(h, "/search")["items"][0]["scope_id"]
    assert add(h, sid, note(h, sid)).status_code == 201
    private = call(h, "/new", dict(operation_id=uid(), mode="private", scope_id=sid))
    question = "What is my preferred language?"
    call(h, "/private", dict(id=private["id"], request_id=uid(), revision=0, content=question))
    assert "Python" in str(h["provider"].calls[-1])
    response = h["client"].post(
        ROOT + "/incognito",
        headers=h["a"],
        json=dict(content=question, stream=True, request_id=uid()),
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.text.count('"answer"') == 1
    assert "Python" not in str(h["provider"].calls[-1])


def test_approved_dependency_blocks_replay_but_unrelated_answer_survives(harness):
    from test_memory import add

    from ada.models import SourceVersion

    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    sid = call(h, "/search")["items"][0]["scope_id"]
    other = call(
        h, "/new", dict(operation_id=uid(), mode="normal", scope_id=sid, personality_id=pid)
    )["id"]
    first = uid()
    original = send(h, other, "unrelated", first)
    assert send(h, cid, "I prefer Python.").status_code == 200
    with h["sessions"]() as db:
        source = db.scalar(select(SourceVersion).filter_by(content="I prefer Python."))
        raw = dict(id=source.id, content=source.content)
    claim = add(h, sid, raw).json()
    assert "id" in claim
    rid = uid()
    q = "What is my preferred language?"
    assert send(h, other, q, rid).status_code == 200
    args = dict(operation_id=uid(), ids=[cid])
    plan = call(h, "/preview", args)
    assert [row["id"] for row in plan["affected"]] == [rid]
    assert "approve_affected_turns" in plan["blockers"]
    plan = call(h, "/preview", dict(args, affected=[rid]))
    assert plan["blockers"] == []
    call(h, "/confirm", {k: plan[k] for k in ("operation_id", "token")})
    n = len(h["provider"].calls)
    assert send(h, other, q, rid).status_code == 410
    assert send(h, other, "unrelated", first).json() == original.json()
    assert len(h["provider"].calls) == n


def test_reviewed_claim_keeps_verified_support_only(harness):
    from test_proposals import detail, extract, pin, review, review_body, setup

    from ada.models import Claim, SourceVersion
    from ada.review_integrity import valid_review

    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    sid = call(h, "/search")["items"][0]["scope_id"]
    msg = "discard-before Mira prefers tea. discard-after"
    assert send(h, cid, msg).status_code == 200
    with h["sessions"]() as db:
        v = db.scalar(select(SourceVersion).filter_by(content=msg))
        source = dict(id=v.id, content=msg, version=v.version, content_hash=v.content_hash)
    _, _, candidate, body, _ = setup(h)
    item = pin(source)
    body["sources"] = [item]
    candidate["support"] = [
        dict(item, span_start=msg.index("Mira"), span_end=msg.index(" discard-after"))
    ]
    result = extract(h, sid, body)
    assert result.status_code == 201, result.text
    p = detail(h, result.json()["proposal_ids"][0]).json()
    receipt = review(h, p["id"], review_body(p))
    assert receipt.status_code == 201, receipt.text
    key = receipt.json()["claim_id"]
    plan = call(h, "/preview", dict(operation_id=uid(), ids=[cid], keep=[key]))
    assert plan["blockers"] == []
    call(h, "/confirm", {k: plan[k] for k in ("operation_id", "token")})
    with h["sessions"]() as db:
        claim = db.get(Claim, key)
        assert valid_review(db, claim)
        assert "Mira prefers tea." in db.scalars(select(SourceVersion.content)).all()
        assert not any("discard-before" in s for s in db.scalars(select(SourceVersion.content)))


def test_rollback_failure_after_cleanup_then_confirm(harness, monkeypatch):
    import pytest

    from ada import chat_removal

    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    send(h, cid, "rollback")
    review = call(h, "/preview", dict(operation_id=uid(), ids=[cid]))
    cmd = {k: review[k] for k in ("operation_id", "token")}
    original = chat_removal.apply

    def interrupted(*args):
        original(*args)
        raise RuntimeError("synthetic failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(chat_removal, "apply", interrupted)
        with pytest.raises(RuntimeError):
            call(h, "/confirm", cmd)
    assert call(h, "/changes")["changes"] == []
    assert call(h, "/search")["total"] == 1
    assert call(h, "/confirm", cmd)["sequence"] == 1
    assert call(h, "/status", dict(operation_id=cmd["operation_id"]))["sequence"] == 1


def test_linked_goal_stays_without_source(harness):
    from test_proposals import pin
    from test_work import body, save

    from ada.models import SourceVersion
    from ada.work_models import WorkItem

    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    rid = uid()
    send(h, cid, "synthetic suggestion", rid)
    with h["sessions"]() as db:
        v = db.scalar(select(SourceVersion).filter_by(trust_class="model_generated"))
        source = pin(
            dict(id=v.id, content=v.content, content_hash=v.content_hash, version=v.version)
        )
        sid = v.scope_id
    goal = uid()
    assert (
        save(
            h,
            sid,
            goal,
            body(
                fields=dict(
                    kind="goal", description="Keep this goal", origin_request_id=rid, pins=[source]
                )
            ),
        ).status_code
        == 200
    )
    plan = call(h, "/preview", dict(operation_id=uid(), ids=[cid]))
    assert plan["work"][0]["id"] == goal
    assert not plan["blockers"]
    call(h, "/confirm", {k: plan[k] for k in ("token", "operation_id")})
    with h["sessions"]() as db:
        work = db.get(WorkItem, (h["a_id"], goal))
        assert work.fields["description"] == "Keep this goal"
        assert not work.fields["origin_request_id"] and not work.fields["pins"]


def test_reviewed_speech_excerpts_remove_both_original_and_copied_note(harness):
    from test_memory import add
    from test_spoken import ask, body, lease, ready, reserve
    from test_streaming import wait_state

    from ada.evidence import content_hash
    from ada.models import Claim, SourceVersion

    h = harness
    cid, sid, voice = ready(h)
    voice.release.set()
    h["settings"].conversation_controls_enabled = True
    h["settings"].conversation_deletion_enabled = True
    speech = "before-private I prefer Python after-private"
    entry = body(sid) | dict(content=speech, transcript=speech)
    assert reserve(h, sid, lease(entry)).status_code == 200
    assert ask(h, cid, entry).status_code == 202
    wait_state(h, entry["request_id"], "completed")
    with h["sessions"]() as db:
        original = db.scalar(select(SourceVersion.id).filter_by(content=speech))
    result = h["client"].post(
        f"/v1/scopes/{sid}/spoken-endorsements",
        headers=h["a"],
        json=dict(
            operation_id=uid(),
            source_version_id=original,
            expected_hash=content_hash(speech),
            data_epoch=0,
            review="confirm",
        ),
    )
    assert result.status_code == 200
    reviewed = result.json()
    left = speech.index("I prefer")
    right = speech.index(" after")
    first = add(h, sid, reviewed, span_start=left, span_end=right)
    assert first.status_code == 201
    second = add(
        h,
        sid,
        reviewed,
        span_start=speech.index("Python"),
        span_end=right,
        predicate="likes",
        kind="fact",
    )
    assert second.status_code == 201, second.text
    keep_id = second.json()["id"]
    preview = call(h, "/preview", dict(operation_id=uid(), ids=[cid], keep=[keep_id]))
    assert not preview["blockers"]
    assert all(m["quotes"][0]["overlap"] for m in preview["memories"])
    call(h, "/confirm", dict(operation_id=preview["operation_id"], token=preview["token"]))
    with h["sessions"]() as db:
        assert db.get(SourceVersion, original) is None
        assert db.get(SourceVersion, reviewed["id"]) is None
        assert db.get(Claim, first.json()["id"]) is None
        kept = db.get(Claim, keep_id)
        assert db.get(SourceVersion, kept.source_version_id).content == "Python"
        assert not any(
            "before-private" in text or "after-private" in text
            for text in db.scalars(select(SourceVersion.content))
        )


def test_seventy_three_across_pages_exclude_two(harness):
    h = harness
    cid, pid = enable(h)
    h["settings"].conversation_deletion_enabled = True
    from ada.chat_models import ChatEntry

    sid = call(h, "/search")["items"][0]["scope_id"]
    ids = [uid() for _ in range(73)]
    with h["sessions"].begin() as db:
        for i, key in enumerate(ids):
            db.add(
                ChatEntry(
                    owner_id=h["a_id"],
                    scope_id=sid,
                    id=key,
                    mode="private",
                    title="Page",
                    revision=0,
                    activity=i,
                    created_at=i,
                )
            )
    page = call(h, "/search", dict(query="page"))
    assert page["total"] == 73 and len(page["items"]) == 50
    plan = call(
        h, "/preview", dict(operation_id=uid(), filters=dict(query="page"), exclude=ids[:2])
    )
    assert len(plan["ids"]) == 71
    new = call(h, "/new", dict(operation_id=uid(), mode="private", title="Page"))
    call(h, "/confirm", {k: plan[k] for k in ("token", "operation_id")})
    assert {r["id"] for r in call(h, "/search", dict(query="page"))["items"]} == {
        new["id"],
        *ids[:2],
    }
