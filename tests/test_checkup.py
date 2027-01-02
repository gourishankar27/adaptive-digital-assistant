"""Allow only current, visible source labels and categorical reports."""

from uuid import uuid4

from sqlalchemy import select
from test_features import change, put, setup
from test_memory import add, note
from test_retrieval import chat, conversation_scope

from ada.history_models import HistoryRecord
from ada.providers import Completion


def setup_space(h):
    setup(h, "trace,status")
    cid, sid = conversation_scope(h)
    return cid, sid


def grant(h, sid):
    for key in ("status", "trace"):
        put(h, change(h, sid, key))


def get(h, url, sid, who="a", status=200, **params):
    r = h["client"].get(url, params={"scope_id": sid, **params}, headers=h[who] if who else {})
    assert r.status_code == status, r.text
    return r.json()


def test_trace_is_opt_in_cannot_expose_other_scope_or_text(harness):
    h = harness
    cid, sid = setup_space(h)
    rid = str(uuid4())
    url = f"/v1/requests/{rid}/why"
    probe = "/v1/me/checkup"
    assert get(h, probe, sid)["code"] == "ready"
    put(h, change(h, sid, "trace", False))
    put(h, change(h, sid, "status", False))
    chat(h, cid, "No trace yet", rid)
    for path in (probe, url):
        get(h, path, sid, None, 401)
        get(h, path, sid, status=404)
    grant(h, sid)
    for path in (probe, url):
        get(h, path, sid, "b", 404)
    assert get(h, url, sid)["legacy"]
    get(h, probe, sid, status=422, component="unknown_path")
    get(h, probe, sid, status=422, component="generate")
    get(h, f"/v1/requests/{uuid4()}/why", sid, status=404)
    put(h, change(h, sid, "trace", False))
    get(h, url, sid, status=404)


def test_trace_labels_are_current_visible_and_safe(harness):
    h = harness
    cid, sid = setup_space(h)
    grant(h, sid)
    old = add(h, sid, note(h, sid), valid_from="2025-01-01T00:00:00Z").json()
    h["provider"].complete = lambda _: Completion("Python [M1] [M99] private-canary", "fixture")
    rid = str(uuid4())
    reply = chat(h, cid, "What programming language do I prefer?", rid)
    assert reply.status_code == 200
    path = f"/v1/requests/{rid}/why"
    trace = get(h, path, sid)
    assert not trace["legacy"] and trace["offered"] == ["M1"] and trace["cited"] == ["M1"]
    assert trace["unknown"] == 1
    assert "private-canary" not in str(trace) and "Python" not in str(trace)
    assert trace["provider_ms"] >= 0 and trace["selection_ms"] >= 0
    with h["sessions"].begin() as db:
        assert db.scalar(select(HistoryRecord).filter_by(kind="answer_trace"))
    from test_memory import correct

    assert correct(
        h, old, note(h, sid, "I prefer Java."), effective_at="2025-06-01T00:00:00Z"
    ).is_success
    new = get(h, path, sid)
    assert not new["offered"] and not new["cited"] and new["hidden"] == 1
    assert chat(h, cid, "What programming language do I prefer?", rid).json() == reply.json()


def test_checkup_no_automatic_inference_or_detail(harness):
    h = harness
    _, sid = setup_space(h)
    grant(h, sid)
    f = h["app"].state.features
    url = "/v1/me/checkup"
    f.health.read = lambda: dict(
        memory_available_percent=5,
        gpu_utilization=None,
        disk_free_bytes=2**31,
        private="private-canary",
    )
    for key, expected in [
        ("disk", "ready"),
        ("memory", "limited"),
        ("gpu", "unknown"),
        ("server", "ready"),
        ("backup", "unknown"),
        ("authentication", "ready"),
    ]:
        result = get(h, url, sid, component=key)
        assert result["code"] == expected and "private-canary" not in str(result)
    assert not h["provider"].calls
    assert (
        h["client"]
        .post(
            url + "/model",
            headers=h["b"],
            json=dict(scope_id=sid, operation_id=str(uuid4()), epoch=0, expected_revision=2),
        )
        .status_code
        == 404
    )
    body = dict(scope_id=sid, epoch=0, operation_id=str(uuid4()), expected_revision=2)
    model = h["client"].post(url + "/model", headers=h["a"], json=body)
    assert model.status_code == 200 and model.json()["code"] == "unavailable"
