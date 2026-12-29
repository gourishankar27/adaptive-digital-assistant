"""Manual disable always outranks virtual motion, including stale replays."""

from dataclasses import replace

import pytest
from test_desk_simulator import desk_fixture as desk_fixture
from test_desk_simulator import start


@pytest.mark.parametrize("call", ["beat", "tick", "receive"])
def test_heartbeat_deadline_precedes_processing(desk, call):
    axis, packet = start(desk)
    assert axis.receive(packet, 0)
    assert axis.beat(packet.session, 100)
    axis.tick(399)
    old = axis.angle
    assert 0 < old < 30
    if call == "beat":
        assert not axis.beat(packet.session, 400)
    elif call == "tick":
        axis.tick(400)
    else:
        assert not axis.receive(replace(packet, issued_ms=400, seq=2), 400)
    assert axis.reason == "heartbeat" and not axis.armed
    assert not axis.beat(packet.session, 401)
    axis.tick(900)
    assert not axis.armed and not axis.moving and axis.angle == old


def test_other_session_or_late_heartbeat_cannot_refresh(desk):
    a, p = start(desk)
    assert not a.beat(object(), 10) and not a.armed and a.reason == "session"
    a, p = start(desk)
    assert a.beat(p.session, 60)
    assert not a.beat(p.session, 59) and a.reason == "clock" and not a.armed
    a, p = start(desk)
    assert a.receive(replace(p, expires_ms=110), 0)
    assert not a.beat(p.session, 110) and a.reason == "expired" and a.angle == 0


@pytest.mark.parametrize("failure", ["disconnect", "sensor", "restart"])
def test_fault_holds_through_reconnect(desk, failure):
    a, p = start(desk)
    assert a.receive(p, 0)
    a.tick(100)
    angle = a.angle
    getattr(a, failure)()
    assert a.angle == angle and not a.armed and a.reason == failure
    assert not a.receive(p, 110) and not a.beat(p.session, 115)
    if failure != "restart":
        assert a.arm(118) is None
    a.recover()
    a.tick(120)
    assert not a.armed and not a.moving and a.angle == angle
    assert a.arm(125) is not p.session
    assert not a.receive(replace(p, issued_ms=130), 130)
    assert a.reason == "session" and a.angle == angle


def test_reset_and_multiple_faults_do_not_bypass_lockout(desk):
    a, p = start(desk)
    a.sensor()
    a.disconnect()
    a.restart()
    a.stop()
    assert a.arm(20) is None
    a.recover()
    assert not a.armed and not a.beat(p.session, 21)
    session = a.arm(22)
    assert session is not None and session is not p.session
    assert a.receive(replace(p, session=session, issued_ms=23), 23)


def test_traces_are_measured_and_repeatable(desk):
    from desk_trials import faults, orientation

    assert orientation() == orientation()
    result = orientation()
    assert result["latency_ms"] == 20 and result["age_ms"] == 40
    assert result["settle_ms"] == 660 and result["overshoot_deg"] == 0
    assert result["uncommanded_starts"] == result["idle_drift_deg"] == 0
    assert result["jitter_starts"] == 0 and result["armed_after_expiry"] is False
    records = faults()
    assert set(records) == {
        "stopped",
        "sequence",
        "heartbeat",
        "disconnect",
        "sensor",
        "restart",
        "ambiguous",
    }
    assert all(row["stop_drift_deg"] == 0 and not row["rearmed"] for row in records.values())
    assert all(row["angle_at_stop"] > 0 for row in records.values())
