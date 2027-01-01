from test_features import change, put
from test_workshop_cases import body, prepare


def invoke(h, s, packet, status=200, who="a"):
    url = f"/v1/scopes/{s}/workshop/months"
    r = h["client"].post(url, json=packet, headers=h.get(who, {}))
    assert r.status_code == status, r.text
    return r.json()


def test_denied_real_target_or_external_resources(harness):
    h = harness
    _, s, f = prepare(h)
    op = body(h, s, "simulate", seed=19, scenario="life-v1")
    invoke(h, s, op, 401, None)
    invoke(h, s, op, 404, "b")
    invoke(h, s, op, 404)
    put(h, change(h, s, "workshop"))
    for extra in ("dsn", "provider", "path", "target", "operation", "devices", "owner"):
        invoke(h, s, op | {extra: "real"}, 422)
    invoke(h, s, op | {"scenario": "existing"}, 422)


def test_fault_detection():
    from ada.live_months import FAULTS, check_faults

    assert len(FAULTS) == 6
    assert check_faults(81) == FAULTS


def test_simulate_and_replay_migrated(harness):
    import time

    from sqlalchemy.orm import sessionmaker

    from ada.live_months import truth, walk

    # Independent sessionmaker prevents the simulated history listener from replacing
    # the test application's own listeners on the shared, disposable engine.
    sessions = sessionmaker(harness["sessions"].kw["bind"], expire_on_commit=False)
    result = walk(sessions, truth(81), 81, time.monotonic(), lambda: None)
    assert result["passed"] and result["counts"]["jobs"] == 120 and not result["counts"]["queued"]
    assert result["counts"]["creative"] == 24 and result["elapsed_ms"] < 300000


def test_script_rejects_external_targets():
    import pytest

    from ada.live_months import run

    for key in ("dsn", "path", "profile", "provider"):
        with pytest.raises(TypeError):
            run(15, **{key: "real"})


def test_request_replay_no_data_in_real_profile(harness):
    from sqlalchemy import select

    from ada.models import Claim

    h = harness
    _, s, f = prepare(h)
    put(h, change(h, s, "workshop"))
    op = body(h, s, "simulate", seed=9, scenario="life-v1")
    result = invoke(h, s, op)
    assert result["passed"] and invoke(h, s, op) == result
    invoke(h, s, op | dict(seed=8), 409)
    with h["sessions"]() as db:
        assert not db.scalar(select(Claim))
