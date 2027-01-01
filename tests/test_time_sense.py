import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from conftest import make_conversation, send
from test_curiosity import scope_for
from test_features import change, put, setup
from test_work import body, save

from ada.models import Request, now_ms


def ms(value):
    return int(datetime.fromisoformat(value).timestamp() * 1000)


def enroll(h):
    setup(h, "time_sense")
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    grant = change(h, sid, "time_sense")
    put(h, grant)
    return (
        cid,
        sid,
        dict(
            operation_id=str(uuid4()),
            scope_id=sid,
            expected_revision=1,
            clock_revision=0,
            epoch=grant["epoch"],
            zone="America/New_York",
            observed_at=now_ms(),
        ),
    )


def test_clock_has_no_implicit_zone_or_overwrite(harness):
    h = harness
    cid, sid, data = enroll(h)
    url = "/v1/me/clock"
    for head, code in (({}, 401), (h["b"], 404)):
        assert h["client"].put(url, json=data, headers=head).status_code == code

    def write(**overrides):
        return h["client"].put(url, json=data | overrides, headers=h["a"])

    for values in [
        dict(zone="Unknown/Place"),
        dict(zone="../UTC"),
        dict(observed_at=1),
        dict(clock_revision=3),
    ]:
        assert write(**values).status_code in {409, 422}
    assert h["client"].get(url, params={"scope_id": sid}, headers=h["a"]).json()["zone"] is None
    done = write()
    assert done.status_code == 200, done.text
    assert done.json() == write().json() and done.json()["clock_revision"] == 1
    assert write(zone="UTC").status_code == 409
    assert write(operation_id=str(uuid4()), zone="UTC").status_code == 409
    assert (
        write(operation_id=str(uuid4()), zone=None, clock_revision=1, expected_revision=2).json()[
            "zone"
        ]
        is None
    )


@pytest.mark.parametrize(
    ("at", "phase"),
    [
        (0, "late night"),
        (4, "late night"),
        (5, "morning"),
        (11, "morning"),
        (12, "afternoon"),
        (16, "afternoon"),
        (17, "evening"),
        (21, "evening"),
        (22, "night"),
    ],
)
def test_intervals_and_calendar_days(at, phase):
    from ada.time_sense import elapsed, period, relation

    assert period(at) == phase
    baseline = ms("2028-02-29T12:00:00+00:00")
    assert not elapsed(baseline, baseline - 29 * 60_000)
    assert elapsed(baseline, baseline - 30 * 60_000) == "30 minutes"
    assert not elapsed(baseline, baseline + 100_000)
    assert relation("2028-03-01", "2028-02-29") == "tomorrow"
    assert relation("2028-02-28", "2028-02-29") == "yesterday"


def test_snapshot_and_travel_do_not_rewrite_history(harness):
    h = harness
    cid, sid, data = enroll(h)
    assert h["client"].put("/v1/me/clock", json=data, headers=h["a"]).status_code == 200
    prompt = f"/v1/conversations/{cid}/feature-prompt"
    rev = h["client"].get(prompt, headers=h["a"]).json()["revision"]
    assert (
        h["client"]
        .put(
            prompt,
            headers=h["a"],
            json=dict(operation_id=str(uuid4()), expected_revision=rev, epoch=data["epoch"]),
        )
        .status_code
        == 200
    )
    target = now_ms() + 86_400_000
    local = datetime.fromtimestamp(target / 1000, UTC)
    for status, description in [
        ("planned", "Practice telescope"),
        ("done", "Hidden homework"),
        ("dismissed", "Cancelled task"),
    ]:
        args = body()
        args["fields"].update(
            description=description,
            status=status,
            due_local=local.strftime("%Y-%m-%dT%H:%M"),
            timezone="UTC",
        )
        assert save(h, sid, str(uuid4()), args).status_code == 200
    rid = str(uuid4())
    result = send(h, cid, "What do I have due tomorrow?", rid)
    assert result.status_code == 200
    with h["sessions"]() as db:
        frozen = db.get(Request, (h["a_id"], rid)).messages
        assert "Practice telescope" in str(frozen) and "Hidden homework" not in str(frozen)
        assert "scheduled" in str(frozen) and "Cancelled task" not in str(frozen)
    # Same-space date context is unnecessary when permission to use history is absent.
    feature = h["app"].state.features
    from ada.models import Conversation

    with feature.locked(None, sid, owner=h["a_id"]) as (db, user):
        conversation = db.get(Conversation, cid)
        assert "Practice telescope" not in str(
            feature.time.context(db, user, conversation, include_history=False)
        )
        feature.time.now = lambda: target + 12 * 60_000
        assert "last chat" in str(feature.time.context(db, user, conversation))
        feature.time.now = now_ms
    updated = data | dict(
        clock_revision=1, operation_id=str(uuid4()), zone="Pacific/Auckland", expected_revision=2
    )
    assert h["client"].put("/v1/me/clock", json=updated, headers=h["a"]).status_code == 200
    assert result.json() == send(h, cid, "What do I have due tomorrow?", rid).json()
    with h["sessions"]() as db:
        assert frozen == db.get(Request, (h["a_id"], rid)).messages
    put(h, change(h, sid, "time_sense", False))
    assert (
        h["client"].get("/v1/me/clock", params={"scope_id": sid}, headers=h["a"]).status_code == 404
    )


def test_daylight_transitions_and_local_midnight_are_absolute():
    from ada.schedule_time import zone
    from ada.time_sense import local, relation

    east = zone("America/New_York")
    before = local(ms("2028-02-29T04:59:59+00:00"), east)
    after = local(ms("2028-02-29T05:00:00+00:00"), east)
    assert relation(after.date().isoformat(), before.date().isoformat()) == "tomorrow"
    assert local(ms("2027-03-14T07:00:00+00:00"), east).hour == 3
    first = local(ms("2027-11-07T05:30:00+00:00"), east)
    second = local(ms("2027-11-07T06:30:00+00:00"), east)
    assert first.hour == second.hour == 1 and first.fold == 0 and second.fold == 1


@pytest.mark.parametrize("interruption", ["revoke", "reschedule", "zone", "unchanged"])
def test_clock_source_is_live_until_the_first_delta(harness, interruption):
    from test_streaming import status, submit
    from test_talk_flow import Quiet

    h = harness
    cid, sid, data = enroll(h)
    c = h["client"]
    assert c.put("/v1/me/clock", json=data, headers=h["a"]).status_code == 200
    url = f"/v1/conversations/{cid}/feature-prompt"
    revision = c.get(url, headers=h["a"]).json()["revision"]
    opts = dict(operation_id=str(uuid4()), expected_revision=revision, epoch=data["epoch"])
    assert c.put(url, json=opts, headers=h["a"]).status_code == 200
    key = str(uuid4())
    task = body()
    due = datetime.fromtimestamp((now_ms() + 86400000) / 1000, UTC)
    task["fields"].update(
        description="Practice compass", due_local=due.strftime("%Y-%m-%dT%H:%M"), timezone="UTC"
    )
    assert save(h, sid, key, task).status_code == 200
    h["app"].state.chat.provider = provider = Quiet()
    rid, result = submit(h, cid, content="What do I have due tomorrow?")
    try:
        assert result.status_code == 202 and provider.entered.wait(3)
        with h["sessions"]() as db:
            assert "Practice compass" in str(db.get(Request, (h["a_id"], rid)).messages)
        if interruption == "revoke":
            put(h, change(h, sid, "time_sense", False))
        elif interruption == "reschedule":
            moved = body(expected_revision=1)
            moved["fields"].update(task["fields"])
            moved["fields"]["due_local"] = (due + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
            assert save(h, sid, key, moved).status_code == 200
        elif interruption == "zone":
            updated = data | dict(
                clock_revision=1,
                operation_id=str(uuid4()),
                zone="Pacific/Auckland",
                expected_revision=2,
            )
            assert c.put("/v1/me/clock", json=updated, headers=h["a"]).status_code == 200
    finally:
        provider.release.set()
    for _ in range(200):
        outcome = status(h, rid).json()
        if outcome["stream_state"] != "running":
            break
        time.sleep(0.01)
    if interruption == "unchanged":
        assert outcome["stream_state"] == "completed"
    else:
        assert outcome["stream_state"] == "failed"
        assert not outcome["provisional"] and outcome["result"]["error_code"] == "context_changed"


def test_unconfigured_clock_needs_only_one_scoped_read_and_cannot_guess_a_zone(harness):
    from sqlalchemy import event, select

    from ada.models import Conversation, User

    h = harness
    cid, sid, _ = enroll(h)
    f = h["app"].state.features
    with h["sessions"]() as db:
        owner = db.get(User, h["a_id"])
        conv = db.scalar(select(Conversation).filter_by(owner_id=owner.id, id=cid))
        state = f.require(db, owner, sid, "time_sense")
        reads = []

        def counted(*_):
            reads.append(1)

        connection = db.connection()
        event.listen(connection, "before_cursor_execute", counted)
        try:
            assert not f.time.for_prompt(db, owner, conv, state, include_history=True)
        finally:
            event.remove(connection, "before_cursor_execute", counted)
        assert len(reads) == 1


def test_clock_and_trace_read_one_grant_before_inference(harness, monkeypatch):
    h = harness
    cid, sid, data = enroll(h)
    h["settings"].features = "time_sense,status,trace"
    c = h["client"]
    assert c.put("/v1/me/clock", json=data, headers=h["a"]).status_code == 200
    for name in ("status", "trace"):
        put(h, change(h, sid, name))
    url = f"/v1/conversations/{cid}/feature-prompt"
    revision = c.get(url, headers=h["a"]).json()["revision"]
    opts = dict(operation_id=str(uuid4()), expected_revision=revision, epoch=data["epoch"])
    assert c.put(url, json=opts, headers=h["a"]).status_code == 200
    f = h["app"].state.features
    read_state = f.snapshot
    before = []
    provider = h["provider"]
    ran = []
    complete = provider.complete

    def counted(*args, **kwargs):
        if not ran:
            before.append(1)
        return read_state(*args, **kwargs)

    def respond(messages):
        ran.append(1)
        return complete(messages)

    monkeypatch.setattr(f, "snapshot", counted)
    monkeypatch.setattr(provider, "complete", respond)
    rid = str(uuid4())
    assert send(h, cid, "What's the local time?", rid).status_code == 200
    assert ran and len(before) == 1
    from ada.models import RetrievalTrace

    with h["sessions"]() as db:
        assert "America/New_York" in str(db.get(Request, (h["a_id"], rid)).messages)
        assert "stage_metrics" in db.get(RetrievalTrace, (h["a_id"], rid)).plan
