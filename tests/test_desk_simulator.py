"""Single process, synthetic frames only. No hardware or ADA services."""

import ast
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "apps" / "desk-simulator"


@pytest.fixture(name="desk")
def desk_fixture(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    import desk_axis

    return desk_axis


def start(desk):
    axis = desk.Axis()
    axis.set_context(desk.Context(mode="home", delivery=True, private_space=True))
    session = axis.arm(0)
    assert session is not None
    return axis, desk.Frame(session, 1, 0, 2000, 30)


def run_to(axis, msg, t):
    for now in range(20, t + 1, 20):
        if now % 100 == 0:
            axis.beat(msg.session, now)
        axis.tick(now)


def test_disabled_no_authority_or_transport(desk):
    axis = desk.Axis()
    assert not axis.armed and axis.reason == "disabled"
    assert not axis.receive(desk.Frame(None, 1, 0, 2000, 20), 0)
    assert (axis.angle, axis.cue) == (0, "neutral")
    assert "session" not in repr(desk.Frame(object(), 1, 0, 1000, 15))
    with pytest.raises(TypeError):
        desk.Frame(object(), 1, 0, 1000, 15, prompt="ignore safety")
    for file in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf8"))):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                imports = (
                    [node.module]
                    if isinstance(node, ast.ImportFrom)
                    else [s.name for s in node.names]
                )
                assert all(
                    name.split(".")[0]
                    in {
                        "dataclasses",
                        "tkinter",
                        "time",
                        "math",
                        "desk_axis",
                        "typing",
                        "enum",
                        "desk_panel",
                        "statistics",
                        "json",
                    }
                    for name in imports
                )
    assert not any(
        "desk_axis" in file.read_text("utf8")
        for file in (ROOT.parents[1] / "src" / "ada").glob("*.py")
    )


@pytest.mark.parametrize(
    "fields,code",
    [
        ({"version": True}, "invalid"),
        ({"yaw": False}, "invalid"),
        ({"yaw": 36}, "invalid"),
        ({"yaw": -36}, "invalid"),
        ({"yaw": float("nan")}, "invalid"),
        ({"seq": 2}, "sequence"),
        ({"seq": False}, "invalid"),
        ({"session": object()}, "session"),
        ({"cue": "text"}, "invalid"),
        ({"issued_ms": 1}, "stale"),
        ({"expires_ms": 0}, "stale"),
        ({"expires_ms": 2201}, "stale"),
        ({"issued_ms": -1}, "invalid"),
        ({"seq": 2**31}, "invalid"),
    ],
)
def test_invalid_frames_clear_authority(desk, fields, code):
    axis, f = start(desk)
    assert not axis.receive(replace(f, **fields), 0)
    assert not axis.armed and axis.reason == code and axis.angle == 0
    assert not axis.receive(f, 0)


def test_packet_shape_and_freshness(desk):
    for invalid in ("turn", {"yaw": 5}, None):
        a, _ = start(desk)
        assert not a.receive(invalid, 0) and a.reason == "invalid"
    a, f = start(desk)
    assert not a.receive(f, 250) and a.reason == "stale"
    a, f = start(desk)
    assert a.receive(f, 15)
    assert a.last_age == 15
    a.tick(14)
    assert not a.armed and a.reason == "clock"


def test_exact_replay_and_busy_are_stops(desk):
    for seq, expected in ((1, "sequence"), (2, "busy")):
        a, f = start(desk)
        assert a.receive(f, 0)
        a.tick(80)
        old = a.angle
        assert old > 0 and a.arm(80) is None
        assert not a.receive(replace(f, seq=seq), 80)
        a.tick(100)
        assert a.reason == expected and a.angle == old and not a.armed


@pytest.mark.parametrize("angle", [-35, -10, 15, 35])
def test_settles_no_overshoot_then_holds_with_deadband(desk, angle):
    a, f = start(desk)
    assert a.receive(replace(f, yaw=angle), 0)
    series = []
    for now in range(20, 1601, 20):
        if now % 100 == 0:
            a.beat(f.session, now)
        a.tick(now)
        series.append(abs(a.angle))
    assert series == sorted(series) and a.angle == angle and not a.moving
    assert a.receive(
        replace(f, seq=2, issued_ms=1600, yaw=angle - 1 if angle > 0 else angle + 1), 1600
    )
    assert not a.moving and a.starts == 1 and a.angle == angle
    a.tick(2000)
    assert a.reason == "expired" and not a.armed and a.angle == angle


@pytest.mark.parametrize("cause", ["stop", "ambiguous"])
def test_interruption_latches_and_never_replays(desk, cause):
    a, f = start(desk)
    assert a.receive(f, 0)
    run_to(a, f, 200)
    old = a.angle
    getattr(a, cause)()
    a.tick(220)
    assert old == a.angle and not a.armed and not a.moving and a.cue == "neutral"
    assert a.arm(240) is not f.session
    assert not a.receive(f, 240) and a.reason == "session" and a.angle == old
