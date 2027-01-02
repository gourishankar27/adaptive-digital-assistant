"""One authorized current action per underlying item."""

from math import ceil
from time import perf_counter
from uuid import uuid4

from sqlalchemy import insert, select
from test_features import change, put, setup
from test_work import body, save

from ada.models import User, now_ms
from ada.records import DAY
from ada.work_models import WorkItem

URL = "/v1/me/moves"


def queue(h, scope, who="a", status=200, **params):
    r = h["client"].get(URL, headers=h[who] if who else {}, params={"scope_id": scope, **params})
    assert r.status_code == status, r.text
    return r.json()


def grant(h):
    sid = setup(h, "status,moves")
    for key in ("status", "moves"):
        put(h, change(h, sid, key))
    return sid


def request(page, item, action="tomorrow"):
    return dict(
        operation_id=str(uuid4()),
        scope_id=page["scope_id"],
        epoch=page["epoch"],
        expected_revision=page["revision"],
        stamp=item["stamp"],
        action=action,
    )


def action(h, item, params, who="a", status=200):
    r = h["client"].post(
        URL + "/" + item["id"] + "/actions", headers=h[who] if who else {}, json=params
    )
    assert r.status_code == status, r.text
    return r.json()


def test_moves_auth_revocation_and_no_writes_on_wrong_item(harness):
    h = harness
    sid = setup(h, "status,moves")
    queue(h, sid, None, 401)
    assert not queue(h, sid)["items"]
    put(h, change(h, sid, "moves", False))
    queue(h, sid, status=404)
    for key in ("status", "moves"):
        put(h, change(h, sid, key))
    queue(h, sid, "b", 404)
    queue(h, sid, status=422, cursor=-1)
    k = str(uuid4())
    assert save(h, sid, k, body()).status_code == 200
    page = queue(h, sid)
    row = page["items"][0]
    p = request(page, row)
    action(h, row, p, None, 401)
    action(h, row, p, "b", 404)
    action(h, row, p | {"epoch": 999}, status=409)
    action(h, row, p | {"action": "approve"}, status=422)
    action(h, row, p | {"action": "dismiss"}, status=409)
    assert queue(h, sid) == page
    put(h, change(h, sid, "moves", False))
    action(h, row, p, status=404)


def test_defer_twice_and_stale_work_is_never_modified(harness):
    h = harness
    sid = grant(h)
    server = h["app"].state.features
    key = str(uuid4())
    original = body()
    assert save(h, sid, key, original).status_code == 200
    start = now_ms()
    server.time.now = lambda: start
    page = queue(h, sid)
    row = page["items"][0]
    p = request(page, row)
    done = action(h, row, p)
    assert done == action(h, row, p)
    assert queue(h, sid)["total"] == 0
    action(h, row, request(page, row), status=409)
    action(h, row, p | {"action": "week"}, status=409)
    server.time.now = lambda: start + DAY
    later = queue(h, sid)["items"][0]
    assert later["deferrals"] == 1
    assert row["stamp"] != later["stamp"]
    action(h, row, request(page, row), status=409)
    assert (
        save(
            h, sid, key, body(expected_revision=1, fields=original["fields"] | {"status": "done"})
        ).status_code
        == 200
    )
    action(h, later, request(page, later), status=409)
    assert queue(h, sid)["total"] == 0


def seed(h, sid, goal=False, size=1):
    now = now_ms()
    with h["sessions"].begin() as db:
        from ada.models import Scope

        user = db.get(User, db.scalar(select(Scope.owner_id).filter_by(id=sid)))
        db.execute(
            insert(WorkItem),
            [
                dict(
                    id=str(uuid4()),
                    owner_id=user.id,
                    scope_id=sid,
                    epoch=user.data_epoch,
                    status="planned",
                    revision=1,
                    fields={"description": f"Item {i}"},
                    provenance="owner_created",
                    kind="goal" if goal else "task",
                    created_at=now - 16 * DAY,
                    updated_at=now - 15 * DAY,
                    due_at=None if goal else now - 10000,
                )
                for i in range(size)
            ],
        )


def test_idle_goal_retirement_is_presentation_only(harness):
    h = harness
    sid = grant(h)
    seed(h, sid, True)
    start = now_ms()
    for n in range(4):
        h["app"].state.features.time.now = lambda n=n: start + n * 8 * DAY
        page = queue(h, sid)
        row = page["items"][0]
        assert row["deferrals"] == n and row["suggestion"]
        action(h, row, request(page, row, "week" if n < 3 else "dismiss"))
        assert queue(h, sid)["total"] == 0
    with h["sessions"]() as db:
        assert (
            db.get(WorkItem, (db.scalar(select(WorkItem.owner_id)), row["target"])).status
            == "planned"
        )


def test_queue_only_builds_revision_stamps_for_displayed_or_deferred_work(harness, monkeypatch):
    from ada import moves

    h = harness
    sid = grant(h)
    seed(h, sid, size=100)
    calls = []
    original = moves.digest

    def measured(*args):
        if len(args) == 2:
            calls.append(args[0])
        return original(*args)

    monkeypatch.setattr(moves, "digest", measured)
    page = queue(h, sid)
    assert set(calls) == {row["id"] for row in page["items"]}
    item = page["items"][0]
    action(h, item, request(page, item))
    calls.clear()
    second = queue(h, sid)
    assert second["total"] == 99
    assert set(calls) == {item["id"], *(row["id"] for row in second["items"])}


def test_moves_ties_and_warm_p95(harness):
    h = harness
    sid = grant(h)
    seed(h, sid, size=2000)
    first = queue(h, sid)
    assert first["total"] == 2000 and first["counts"]["work"] == 2000 and len(first["items"]) == 3
    nxt = queue(h, sid, source="work", cursor=3)
    ids = [r["id"] for r in first["items"] + nxt["items"]]
    assert len(set(ids)) == 6 and ids == sorted(ids)
    times = []
    for _ in range(20):
        t = perf_counter()
        assert queue(h, sid) == first
        times.append((perf_counter() - t) * 1000)
    p95 = sorted(times)[ceil(0.95 * len(times)) - 1]
    print(f"moves 2000 rows, 20 warm calls incl loopback client, p95 {p95:.1f} ms")


def test_scheduler_generation_guard_and_duplicate_action(harness):
    from test_schedules import BASE, setup_schedule

    from ada.schedule_models import Schedule

    h = harness
    setup(h, "moves,status")
    scheduler, scope, key, _, _ = setup_schedule(h)
    scheduler.clock = lambda: BASE + 61000
    assert scheduler.run_once()
    h["app"].state.features.time.now = scheduler.clock
    for k in ("status", "moves"):
        put(h, change(h, scope, k))
    page = queue(h, scope)
    row = page["items"][0]
    assert row["source"] == "reminder"
    url = f"/v1/scheduling/inbox/{row['target']}/reviewed"
    p = request(page, row)
    del p["action"]
    p["confirm"] = True
    assert h["client"].post(url, headers=h["b"], json=p).status_code == 404
    with h["sessions"].begin() as db:
        s = db.scalar(select(Schedule).where(Schedule.id == key))
        s.updated_at += 1
    assert h["client"].post(url, headers=h["a"], json=p).status_code == 409
    p["stamp"] = queue(h, scope)["items"][0]["stamp"]
    for _ in range(2):
        assert h["client"].post(url, headers=h["a"], json=p).status_code == 200
    assert queue(h, scope)["total"] == 0
    p["operation_id"] = str(uuid4())
    assert h["client"].post(url, headers=h["a"], json=p).status_code == 409


def test_moves_health_partial_and_fair_distribution(harness):
    import time

    from ada.moves import Target

    h = harness
    sid = grant(h)
    f = h["app"].state.features
    f.settings.features = "status,moves,trace"
    put(h, change(h, sid, "trace"))
    f.health._readings = {"disk_free_bytes": 0}
    f.health._expires = time.monotonic() + 40
    assert queue(h, sid)["items"][0]["source"] == "health"
    f.health._expires = 0
    f.move_sources["missing"] = lambda b: (_ for _ in ()).throw(ValueError())
    rows = [
        Target(name, str(uuid4()), 1, "Review one")
        for name in ("test", "proposal", "promise", "reading", "card")
        for _ in range(7)
    ]
    f.move_sources["samples"] = lambda b: rows + rows
    page = queue(h, sid)
    assert page["partial"] == ["missing"] and page["total"] == 35 and len(page["items"]) == 12
    assert all(c == 7 for c in page["counts"].values())
    assert queue(h, sid, source="test", cursor=3)["cursor"] == 6


def enable(h, sid):
    for key in ("status", "moves"):
        put(h, change(h, sid, key))


def test_study_and_question_are_current_and_separate(harness):
    import test_curiosity as curiosity
    import test_study as study

    h = harness
    setup(h, "moves,status")
    _, sid, path, s = study.ready(h)
    h["app"].state.features.history.vault = s.history.vault
    b, _ = study.create(h, sid)
    card = study.post(h, path + "/cards", b).json()
    enable(h, sid)
    curiosity.enabled(h)
    receipt, _ = curiosity.create(h, sid, topic="interests")
    question = curiosity.question(h, receipt.json())
    page = queue(h, sid)
    assert {r["target"] for r in page["items"]} == {card["record_id"], question["id"]}
    result = study.post(h, path + "/practice", study.act(card, "erase"))
    assert result.status_code == 200, result.text
    assert queue(h, sid)["counts"] == {"question": 1}


def test_conflict_review_and_source_resolution(harness):
    import test_proposals as proposals

    h = harness
    setup(h, "moves,status")
    sid, n, _, p, _ = proposals.setup(h)
    enable(h, sid)
    k = proposals.extract(h, sid, p).json()["proposal_ids"][0]
    assert queue(h, sid)["counts"] == {"review": 1}
    old = proposals.add(
        h,
        sid,
        n,
        subject="Mira",
        predicate="drink",
        value="water",
        valid_from="2020-01-01T00:00:00Z",
    ).json()
    row = queue(h, sid)["items"][0]
    assert row["source"] == "conflict" and row["target"] == k
    preview = proposals.detail(h, k).json()
    assert (
        proposals.review(
            h, k, proposals.review_body(preview, replace_claim_id=old["id"])
        ).status_code
        == 201
    )
    assert queue(h, sid)["total"] == 0


def test_expired_connections_do_not_call_accounts(harness):
    import test_connected as connected

    h = harness
    setup(h, "moves,status")
    path, s, _ = connected.setup_connected(h)
    h["app"].state.features.history.vault = s.history.vault
    sid = path.split("/")[3]
    assert connected.grant(h, path, s).status_code == 200
    enable(h, sid)
    s.accounts = None
    f = h["app"].state.features
    f.time.now = lambda: connected.CLOCK
    assert queue(h, sid)["total"] == 0
    f.time.now = lambda: connected.CLOCK + DAY
    assert queue(h, sid)["counts"] == {"connection": 1}


def test_interrupted_chat_does_not_echo_input(harness):
    from conftest import make_conversation, send

    from ada.models import Request

    h = harness
    setup(h, "moves,status")
    cid, _ = make_conversation(h)
    sid = h["client"].get("/v1/conversations/" + cid, headers=h["a"]).json()["scope_id"]
    enable(h, sid)
    with h["sessions"].begin() as db:
        db.add(
            Request(
                owner_id=h["a_id"],
                id=str(uuid4()),
                conversation_id=cid,
                content_hash="a" * 64,
                status="failed",
                attempt=1,
                base_revision=0,
                messages=[{"role": "user", "content": "private-canary"}],
                provider="fake",
                model="fixture",
                finished_at=now_ms(),
            )
        )
    page = queue(h, sid)
    assert page["items"][0]["target"] == cid and "private-canary" not in str(page)
    send(h, cid, "A new turn.", str(uuid4()))
    assert queue(h, sid)["total"] == 0


def test_resolved_approach_is_not_repeated_the_same_day(harness):
    from conftest import send
    from test_initiative import show, start

    from ada.models import Request

    h = harness
    sid, rid, _ = start(h)
    server = h["app"].state.features
    server.settings.features = "moves,status"
    enable(h, sid)
    topic = str(uuid4())

    def reserve(key):
        with server.locked(None, sid, owner=h["a_id"]) as (db, user):
            req = db.get(Request, (user.id, key))
            return req.conversation_id, server.initiative.reserve(
                db, user, req, sid, "goal", topic, str(uuid4())
            )

    cid, claim = reserve(rid)
    assert claim and show(h, sid, rid, claim, "goal")
    key = str(uuid4())
    send(h, cid, "I have a few minutes to think.", key)
    assert not reserve(key)[1]
