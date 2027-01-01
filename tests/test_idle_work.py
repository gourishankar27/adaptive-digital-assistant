"""A read cannot cause work. All leases below use synthetic owners and clocks."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_features import change, put, setup

from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.models import now_ms
from ada.records import DAY, Decision, Records, StopTopic


def running(h):
    from ada.idle_work import Unit, Window

    sid = setup(h)
    put(h, change(h, sid))
    feature = h["app"].state.features
    runner = feature.idle
    now = now_ms()
    runner.clock = lambda: now
    unit = Unit("memory", "mind", str(uuid4()), now - 50, now + 240_000, 1)
    window = Window(str(uuid4()), now - 100, now + 300_000, 2)
    return runner, h["a_id"], sid, unit, window


def test_failed_permissions_produce_no_work(harness):
    runner, owner, sid, unit, window = running(harness)
    assert runner.status(owner, sid) == []
    for wrong_owner, candidate, when in (
        (harness["b_id"], unit, window),
        (owner, replace(unit, revision=99), window),
        (owner, replace(unit, due=runner.clock() + 1), window),
        (owner, unit, replace(window, limit=0)),
    ):
        with pytest.raises(ServiceError):
            runner.claim(wrong_owner, sid, candidate, when)
    assert runner.status(owner, sid) == []
    put(harness, change(harness, name="pause_background"))
    with pytest.raises(ServiceError):
        runner.claim(owner, sid, replace(unit, revision=2), window)


def test_claim_collision_expiry_stale_result_and_accounting(harness):
    runner, owner, sid, unit, window = running(harness)

    def reserve():
        try:
            return runner.claim(owner, sid, unit, window)
        except ServiceError:
            return None

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(reserve) for _ in range(2)]
        winners = [j.result() for j in jobs if j.result()]
    assert len(winners) == 1
    first = winners[0]
    assert runner.status(owner, sid) == [("memory", "running")]
    instant = runner.clock()
    runner.clock = lambda: instant + 60_001
    again = reserve()
    assert again and again.token != first.token
    published = []
    with pytest.raises(ServiceError):
        runner.finish(first, lambda *_: published.append("late"))
    runner.finish(again, lambda *_: published.append("ok"))
    assert not reserve()
    assert published == ["ok"]
    second = runner.claim(owner, sid, replace(unit, kind="creative"), window)
    assert second
    runner.finish(second, lambda *_: None)
    with pytest.raises(ServiceError, match="idle_budget"):
        runner.claim(owner, sid, replace(unit, checkpoint=str(uuid4())), window)
    assert runner.status(owner, sid) == [("creative", "completed"), ("memory", "completed")]


def test_foreground_yields_and_cancelled_publish_rolls_back(harness):
    runner, owner, sid, unit, window = running(harness)
    lease = runner.claim(owner, sid, unit, window)
    chat = runner.features.chat
    assert chat.acquire_foreground(owner)
    chat.capacity.release()
    assert lease.cancel.is_set()
    with pytest.raises(ServiceError):
        runner.finish(lease, lambda *_: pytest.fail("published"))
    runner.abandon(lease, "cancelled")
    assert runner.status(owner, sid) == [("memory", "cancelled")]
    lease = runner.claim(owner, sid, unit, window)
    put(harness, change(harness, name="pause_background"))
    with pytest.raises(ServiceError):
        runner.finish(lease, lambda *_: pytest.fail("published"))


def test_retention_and_fairness_under_pressure(harness):
    from ada.idle_work import ordered

    runner, owner, sid, unit, window = running(harness)
    kinds = ["memory", "creative", "tests", "backup", "repair", "study", "diary"]
    options = [replace(unit, kind=k) for k in kinds]
    results = [o.kind for o in ordered(options, runner.clock(), rotation=1, remaining=3)]
    assert results == ["backup", "repair", "creative"]
    with runner.features.locked(None, sid, owner=owner) as (db, user):
        store = Records(runner.features.history, db, user, sid, instant=runner.clock() - 31 * DAY)
        keep = store.save("topic_stop", StopTopic(stopped=True))
        store.save("decision", Decision(producer="goal", outcome="abstained", cause="model"))
        store.save("decision", Decision(producer="ideas", outcome="invalid", cause="model"))
        keep_id = keep.id
    assert runner.compact(owner, sid, limit=1) == 1
    assert runner.compact(owner, sid) == 1
    assert not runner.compact(owner, sid)
    with runner.features.locked(None, sid, owner=owner) as (db, user):
        assert db.get(HistoryRecord, (owner, keep_id))
        assert not db.scalar(select(HistoryRecord).filter_by(kind="decision"))
    job = runner.claim(owner, sid, unit, window)
    with runner.features.locked(None, sid, owner=owner) as (db, user):
        db.get(HistoryRecord, (owner, job.id)).sealed = b"broken"
    with pytest.raises(ServiceError):
        runner.finish(job, lambda *_: pytest.fail("damaged"))
    assert runner.features.chat.acquire_foreground(owner)
    runner.features.chat.capacity.release()


def test_manual_runner_resumes_after_backoff_without_stale_output(harness):
    runner, owner, sid, unit, window = running(harness)
    written = []

    def prepare(db, user):
        return "fresh"

    def produce(snapshot, cancel):
        assert not cancel.is_set()
        return snapshot.upper()

    def publish(db, user, value):
        written.append(value)

    def run(**changes):
        args = dict(prepare=prepare, produce=produce, publish=publish)
        return runner.run(owner, sid, unit, window, **(args | changes))

    def broken(*args):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        run(produce=broken)
    with pytest.raises(ServiceError, match="idle_backoff"):
        run()
    initial = runner.clock()
    runner.clock = lambda: initial + 2_500
    values = iter(["old", "changed"])
    with pytest.raises(ServiceError, match="source_changed"):
        run(prepare=lambda *_: next(values))
    assert not written
    run()
    assert written == ["FRESH"]
    with pytest.raises(ServiceError, match="already_completed"):
        run()


def test_tiny_windows_give_every_available_lane_an_equal_turn():
    from collections import Counter
    from uuid import uuid4

    from ada.idle_work import ROTATION, Unit, ordered

    for lanes in [ROTATION, ("creative", "tests"), ("memory", "creative", "diary")]:
        options = [Unit(name, "mind", str(uuid4()), 0, 10, 1) for name in lanes]
        counts = Counter(ordered(options, 0, rotation=i, remaining=1)[0].kind for i in range(90))
        assert set(counts) == set(lanes) and max(counts.values()) - min(counts.values()) <= 1
