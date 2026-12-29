"""Deterministic virtual time, synthetic commands and numerical observations only."""

import json

from desk_axis import Axis, Frame


def orientation():
    a = Axis()
    a.tick(0)
    prior = a.starts
    key = a.arm(0)
    t0 = 40
    accepted = a.receive(Frame(key, 1, 0, 2200, 30), t0)
    if not accepted:
        raise RuntimeError("orientation refused")
    age = a.last_age
    trace = []
    for t in range(t0, 1201, 20):
        if t % 100 == 0:
            a.beat(key, t)
        a.tick(t)
        trace.append((t, a.angle, a.moving))
    settle = next(t for t, _, moving in trace if not moving)
    first = next(t for t, angle, _ in trace if angle != 0)
    high = max(angle for _, angle, _ in trace)
    moves = a.starts
    for i, angle in enumerate([31, 29, 30, 32, 28], 2):
        t = 1200 + (i - 2) * 100
        if not a.beat(key, t) or not a.receive(Frame(key, i, t, 2200, angle), t):
            raise RuntimeError("jitter probe rejected")
        a.tick(t)
    jitter = a.starts - moves
    for t in range(1700, 2301, 100):
        a.beat(key, t)
        a.tick(t)
    return dict(
        age_ms=age,
        latency_ms=first - t0,
        settle_ms=settle - t0,
        overshoot_deg=max(0, high - 30),
        jitter_starts=jitter,
        idle_drift_deg=abs(a.angle - 30),
        uncommanded_starts=prior + max(0, a.starts - 1 - jitter - prior),
        armed_after_expiry=a.armed,
        samples=[[t, round(v, 3)] for t, v, _ in trace if t in (40, 60, 200, 400, 600, 700)],
    )


def faults():
    rows = {}
    for case in (
        "stopped",
        "sequence",
        "heartbeat",
        "disconnect",
        "sensor",
        "restart",
        "ambiguous",
    ):
        a = Axis()
        key = a.arm(0)
        message = Frame(key, 1, 0, 2200, 30)
        if not a.receive(message, 0):
            raise RuntimeError("command refused")
        deadline = 300 if case == "heartbeat" else 200
        for t in range(20, deadline, 20):
            a.tick(t)
        before = a.angle
        if case == "sequence":
            a.receive(message, deadline)
        elif case == "heartbeat":
            a.beat(key, deadline)
        else:
            {
                "stopped": a.stop,
                "disconnect": a.disconnect,
                "sensor": a.sensor,
                "restart": a.restart,
                "ambiguous": a.ambiguous,
            }[case]()
        if a.reason != case or a.armed or a.moving:
            raise RuntimeError("interlock failure")
        a.tick(400)
        a.recover()
        a.beat(key, 420)
        a.receive(message, 440)
        a.tick(500)
        rows[case] = dict(
            stop_ms=deadline,
            angle_at_stop=round(before, 3),
            stop_drift_deg=abs(a.angle - before),
            rearmed=a.armed,
        )
    return rows


if __name__ == "__main__":
    print(json.dumps(dict(orientation=orientation(), faults=faults()), indent=2))
