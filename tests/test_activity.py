from dataclasses import replace
from uuid import uuid4

from test_features import change, put
from test_idle_work import running
from test_initiative import offer, show, start


def get(h, sid, url, who="a", status=200):
    r = h["client"].get(url, params={"scope_id": sid}, headers=h[who] if who else {})
    assert r.status_code == status, r.text
    return r.json()


def test_why_is_a_read_with_current_consent_and_an_existing_source(harness):
    h = harness
    sid, rid, _ = start(h)
    path = f"/v1/requests/{rid}/why-now"
    get(h, sid, path, None, 401)
    get(h, sid, path, "b", 404)
    get(h, sid, path, status=404)
    h["settings"].features = "status"
    put(h, change(h, sid, "status"))
    get(h, sid, path, status=404)
    assert show(h, sid, rid, offer(h, sid, rid))
    result = get(h, sid, path)
    assert result["checks"] and result["state"] == "authorized" and not result["assessment"]
    assert "little time" not in str(result)
    decision = f"/v1/me/offers/{result['id']}/why"
    assert get(h, sid, decision) == result
    get(h, sid, decision, "b", 404)
    get(h, sid, f"/v1/me/offers/{uuid4()}/why", status=404)
    put(h, change(h, sid, "mind", False))
    get(h, sid, decision, status=404)


def test_live_lease_must_match_owner_scope_expiry_and_cancel(harness):
    h = harness
    runner, owner, sid, unit, window = running(h)
    path = "/v1/me/activity"
    h["settings"].features = "status"
    assert not get(h, sid, path)["remaining_ms"]
    put(h, change(h, sid, "status", False))
    get(h, sid, path, status=404)
    receipt = put(h, change(h, sid, "status"))
    get(h, sid, path, "b", 404)
    assert not get(h, sid, path)["remaining_ms"]
    current = runner.clock()
    lease = runner.claim(owner, sid, replace(unit, revision=receipt["revision"]), window)
    assert 0 < get(h, sid, path)["remaining_ms"] <= 60000
    runner.clock = lambda: current + 60000
    assert not get(h, sid, path)["remaining_ms"]
    runner.clock = lambda: current
    lease.cancel.set()
    assert not get(h, sid, path)["remaining_ms"]
    assert runner.status(owner, sid) == [("memory", "running")]
