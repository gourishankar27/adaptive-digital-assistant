"""The fake delivery decision can veto even a neutral or stationary cue."""

from dataclasses import replace

import pytest
from test_desk_simulator import desk_fixture as desk_fixture


def allowed(desk):
    return desk.Context(mode="home", delivery=True, private_space=True, expressions=True)


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "work"},
        {"mode": "public"},
        {"mode": "auto"},
        {"mode": "private"},
        {"delivery": False},
        {"private_space": False},
        {"focus": True},
        {"guests": True},
        {"quiet": True},
        {"call": True},
        {"shared": True},
        {"sensitive": True},
        {"delivery": 1},
        {"focus": 0},
        {"expressions": "yes"},
        {"noisy": None},
    ],
)
def test_denial_on_arm_and_during_motion(desk, change):
    a = desk.Axis()
    assert a.arm(0) is None and a.reason == "policy"
    opt = allowed(desk)
    a.set_context(opt)
    key = a.arm(10)
    assert a.receive(desk.Frame(key, 1, 10, 2100, -30, "rest"), 10)
    a.tick(80)
    old = a.angle
    assert old < 0 and a.cue == "rest"
    a.set_context(replace(opt, **change))
    assert not a.armed and a.cue == "neutral" and a.reason == "policy"
    a.tick(100)
    assert a.angle == old and a.arm(150) is None
    a.set_context(opt)
    assert not a.armed and not a.beat(key, 160) and a.angle == old
    assert a.arm(170) is not None
    assert not a.receive(desk.Frame(key, 1, 180, 2100, 30, "acknowledge"), 180)


@pytest.mark.parametrize("cue", ["neutral", "acknowledge", "rest"])
@pytest.mark.parametrize("consent,noisy", [(True, False), (False, False), (True, True)])
def test_stationary_cue_never_bypasses_policy_or_survives_expiry(desk, cue, consent, noisy):
    a = desk.Axis()
    a.set_context(replace(allowed(desk), expressions=consent, noisy=noisy))
    key = a.arm(0)
    assert a.receive(desk.Frame(key, 1, 0, 150, 0, cue), 10)
    assert a.cue == (cue if consent and not noisy else "neutral")
    assert not a.moving and not a.starts
    a.tick(150)
    assert a.cue == "neutral" and not a.armed


def test_revocation_stop_and_unrecognized_input(desk):
    a = desk.Axis()
    for bad in (None, {}, True, desk.Context()):
        a.set_context(bad)
        assert a.arm(0) is None
    ctx = allowed(desk)
    for cancel in (a.stop, lambda: a.set_context(replace(ctx, expressions=False))):
        a.set_context(ctx)
        key = a.arm(0)
        assert a.receive(desk.Frame(key, 1, 0, 500, 0, "acknowledge"), 0)
        assert a.cue == "acknowledge"
        cancel()
        assert a.cue == "neutral" and not a.armed
    a.set_context(ctx)
    assert not a.receive(desk.Frame(a.arm(0), 1, 0, 500, 30, "private"), 0)
    assert not a.armed and a.reason == "invalid" and a.cue == "neutral"


def test_no_spontaneous_reactions(desk):
    from desk_trials import expressions

    assert expressions() == dict(
        explicit="acknowledge",
        noisy="neutral",
        after_change="neutral",
        unauthorized_starts=0,
        held=True,
    )
