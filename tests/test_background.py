"""The real clients may poll during quiet hours without starting or blocking work."""

import threading
import time
from uuid import uuid4

import pytest
from test_features import change, put, read, setup
from test_night_memory import begin, enroll, sentence, view
from test_recall_trial import approve, prepare
from test_reflection import SAFE_RESOURCES

from ada.models import now_ms
from ada.schedule_time import DAY

URL = "/v1/me/background"
MIN = 60_000


def get(h, s, code=200, who="a"):
    r = h["client"].get(URL, headers=h.get(who, {}), params={"scope_id": s})
    assert r.status_code == code, r.text
    return r.json()


def set_up(h, s, f):
    h["settings"].features += ",time_sense,background"
    home = read(h, s)["home_id"]
    if home != s:
        put(h, change(h, home, "background", False))
    for name in ("time_sense", "background"):
        put(h, change(h, s, name))
    state = read(h, s)
    r = h["client"].put(
        "/v1/me/clock",
        headers=h["a"],
        json=dict(
            operation_id=str(uuid4()),
            scope_id=s,
            expected_revision=state["revision"],
            epoch=state["epoch"],
            clock_revision=0,
            observed_at=now_ms(),
            zone="UTC",
        ),
    )
    assert r.status_code == 200, r.text
    h["settings"].consolidation_worker_enabled = True
    h["settings"].scheduler_enabled = True
    runner = f.background
    tick = [(now_ms() // DAY + 1) * DAY + 120 * MIN]
    runner.clock = f.idle.clock = f.nights.clock = f.trials.clock = lambda: tick[0]
    runner.activity(h["a_id"])
    runner.sample(SAFE_RESOURCES)
    return runner, tick


def advance(b, t, n=41, values=SAFE_RESOURCES):
    for _ in range(n):
        t[0] += 30000
        b.sample(values)


def test_denied_status_and_replayed_pause(harness):
    h = harness
    s = setup(h, "time_sense,background")
    f = h["app"].state.features
    get(h, s, 401, None)
    put(h, change(h, s, "background", False))
    get(h, s, 404)
    h["settings"].features = "mind"
    b, t = set_up(h, s, f)
    get(h, s, 404, "b")
    st = get(h, s)
    assert st["reason"] == "foreground"
    op = dict(
        scope_id=s,
        operation_id=str(uuid4()),
        epoch=st["epoch"],
        expected_revision=st["revision"],
        paused=True,
    )

    def pause(body, code):
        r = h["client"].put(URL, json=body, headers=h["a"])
        assert r.status_code == code, r.text
        return r.json()

    pause(op | {"run": True}, 422)
    pause(op | {"expected_revision": 9999}, 409)
    assert pause(op, 200) == pause(op, 200)
    pause(op | {"paused": False}, 409)
    assert get(h, s)["reason"] == "paused"
    advance(b, t)
    from ada.background import Background

    assert Background(f).status_for(h["a_id"], s).paused
    assert not b.tick()


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"ac_power": False}, "battery"),
        ({"ac_power": None}, "power_unknown"),
        ({"memory_available_percent": None}, "memory_unknown"),
        ({"disk_free_bytes": 10}, "disk_pressure"),
        ({"thermal_c": 93}, "thermal_pressure"),
        ({"memory_available_percent": 3}, "memory_pressure"),
    ],
)
def test_resources_and_clock(harness, values, reason):
    h = harness
    s = setup(h)
    b, t = set_up(h, s, h["app"].state.features)
    advance(b, t, values=SAFE_RESOURCES | values)
    assert get(h, s)["reason"] == reason
    assert not b.tick()
    t[0] += 91_000
    assert get(h, s)["reason"] == "observation_stale"
    b.sample(SAFE_RESOURCES)
    assert get(h, s)["reason"] == "foreground"
    t[0] -= 12_000
    assert get(h, s)["reason"] == "clock_rollback"
    b.sample(SAFE_RESOURCES)
    assert get(h, s)["reason"] == "foreground"


def test_half_hour_polling_then_scheduled_read(harness):
    h = harness
    cid, s, f = begin(h, False)
    sentence(h, cid, s, "I prefer quartz.")
    enroll(h, cid, s)
    b, t = set_up(h, s, f)
    for i in range(60):
        advance(b, t, 1)
        for url in ("/v1/me/features", "/v1/scheduling/inbox", "/v1/scheduling/policy", URL):
            r = h["client"].get(url, headers=h["a"], params={"scope_id": s})
            assert r.status_code == 200, r.text
    assert get(h, s)["reason"] == "ready"
    assert f.generation.provider.calls == 0
    assert b.tick()
    assert get(h, s)["last"] == "completed"
    assert not b.tick()
    assert view(h, s)["ideas"][0]["value"] == "quartz"
    assert f.generation.provider.calls == 1


def test_recall_and_arrival(harness):
    h = harness
    cid, s, k, f = prepare(h)
    approve(h, s, k)
    b, t = set_up(h, s, f)
    advance(b, t)
    started = threading.Event()
    from ada.providers import FakeProvider

    provider = f.chat.provider
    provider.complete = FakeProvider().complete
    original = provider.stream

    def block(messages, cancel):
        started.set()
        cancel.wait(4)
        yield from original(messages, cancel)

    provider.stream = block
    worker = threading.Thread(target=b.tick)
    worker.start()
    assert started.wait(8)
    assert get(h, s)["kind"] == "tests"
    start = time.monotonic()
    provider.stream = original
    r = h["client"].post(
        f"/v1/conversations/{cid}/messages",
        headers=h["a"] | {"X-ADA-Poll": "yes"},
        json={"request_id": str(uuid4()), "content": "Hello from the foreground."},
    )
    assert r.status_code == 200, r.text
    worker.join(2)
    assert not worker.is_alive() and time.monotonic() - start < 2
    assert get(h, s)["reason"] == "foreground"
    provider.stream = original
    advance(b, t)
    assert b.tick()
    assert get(h, s)["last"] == "completed"
    assert not b.tick()


@pytest.mark.parametrize("feature", ["style", "opinions"])
def test_scheduled_independent_review(harness, feature):
    from test_opinions import begin as opinions
    from test_opinions import observation, send
    from test_style_methods import page, vote
    from test_style_methods import prepare as methods

    h = harness
    c, s, f = (methods if feature == "style" else opinions)(h)
    h["settings"].features += ",background"
    for key in (feature, "background"):
        put(h, change(h, s, key))
    if feature == "style":
        vote(h, c, s, f, "Explain the compass.", "unhelpful")
    else:
        observation(h, c, s, f, 20)
    h["settings"].scheduler_enabled = h["settings"].consolidation_worker_enabled = True
    b = f.background
    t = [(now_ms() // DAY + 1) * DAY + 120 * MIN]
    b.clock = f.idle.clock = lambda: t[0]
    b.activity(h["a_id"])
    advance(b, t)
    assert b.tick(), get(h, s)
    assert not b.tick()
    assert (page if feature == "style" else send)(h, s)["items"]


def test_guarded_repair_and_revocation_mid_publish(harness):
    h = harness
    cid, s, f = begin(h, False)
    h["settings"].features += ",memory_checks"
    put(h, change(h, s, "memory_checks"))
    sentence(h, cid, s, "I prefer quartz.")
    enroll(h, cid, s)
    b, t = set_up(h, s, f)
    advance(b, t)
    assert b.tick(), get(h, s)
    assert ("repair", "completed") in f.idle.status(h["a_id"], s)
    f.generation.provider.hook = lambda: put(h, change(h, s, "background", False))
    assert not b.tick()
    assert not view(h, s)["ideas"]
    get(h, s, 404)


def test_joint_sensor_lifecycle(harness, monkeypatch, tmp_path):
    from ada import host_health
    from ada.host_runtime import attach_observer

    app = harness["app"]
    seen = []

    def measure(root):
        assert root == tmp_path
        seen.append(True)
        return SAFE_RESOURCES

    monkeypatch.setattr(host_health, "resources", measure)
    b = attach_observer(app, tmp_path)
    assert attach_observer(app, tmp_path) is b
    for _ in range(60):
        if b.current():
            break
        time.sleep(0.01)
    assert app.state.reflection.resources() == SAFE_RESOURCES and seen == [True]
    b.stop()
    assert not b.thread.is_alive()


def test_retention_and_deletion_share_dispatch(harness):
    from sqlalchemy import select
    from test_forget import act
    from test_forget import begin as facts

    from ada.history_models import HistoryRecord as Row
    from ada.models import Claim
    from ada.records import Decision, Records

    h = harness
    s, k, _, _ = facts(h)
    act(h, s, k)
    f = h["app"].state.features
    b, t = set_up(h, s, f)
    t[0] += 31 * DAY
    f.forget.clock = lambda: t[0]
    with f.locked(None, s, owner=h["a_id"]) as (db, user):
        store = Records(f.history, db, user, s, instant=t[0] - 31 * DAY)
        entry = store.save(
            "decision", Decision(producer="goal", outcome="abstained", cause="model")
        ).id
    advance(b, t, 43)
    for _ in range(2):
        assert b.tick(), get(h, s)
    with h["sessions"]() as db:
        assert not db.scalar(select(Row.id).filter_by(id=entry))
        assert not db.scalar(select(Claim.id).filter_by(id=k))
    assert not b.tick()


def test_four_open_panels_do_not_prevent_quiet_hours():
    from types import SimpleNamespace

    from ada.background import interactive

    def active(verb, path):
        return interactive(
            SimpleNamespace(scope={"route": SimpleNamespace(path=path)}, method=verb)
        )

    for url in (
        "/v1/me/clock",
        "/v1/conversations/{conversation_id}/feature-prompt",
        "/v1/scopes/{scope_id}/words",
        "/v1/scopes/{scope_id}/dictionary",
        "/v1/work/{item_id}/coaching",
    ):
        assert not active("GET", url)
        assert active("PUT", url)
    assert not active("POST", "/v1/me/search")
    assert active("POST", "/v1/requests/{request_id}/coaching")
