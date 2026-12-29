from uuid import uuid4

from test_calendar_changes import allow, prepared
from test_event_creation import post, tap
from test_temporary import check_dump


def fixture(h, tmp_path):
    p, s, g, b, cal = prepared(h, tmp_path)
    assert allow(h, p, g).status_code == 200
    g = g | dict(operation_id=str(uuid4()))

    def deletion(grant=g):
        return h["client"].put(p + "/delete-access", headers=h["a"], json=grant)

    assert deletion().status_code == 409
    h["settings"].calendar_deletion_enabled = True
    assert deletion().status_code == 409
    before = cal.row.copy()
    v = post(h, p + "/change-preview", b)
    assert post(h, p + "/change-confirm", tap(v.json())).json()["state"] == "moved"
    cal.row = before
    cal.writes.clear()
    cal.outcome = 204
    assert deletion(g | dict(voice=True)).status_code == 409
    assert deletion().status_code == 200
    b = b | dict(operation_id=str(uuid4()), action="delete")
    del b["new_start_local"]
    return p, cal, b, g, deletion


def test_delete_last_exact_tap_and_one_use(harness, tmp_path):
    h = harness
    p, cal, b, g, deletion = fixture(h, tmp_path)
    path = p + "/change-preview"
    assert post(h, path, b | dict(new_start_local="2026-04-10T10:00")).status_code == 422
    v = post(h, path, b).json()
    assert "recover" in v["effects"] and v["new_start_local"] is None
    q = p + "/change-confirm"
    assert post(h, q, tap(v, method="spoken")).status_code == 422
    assert post(h, q, tap(v, foreground=False)).status_code == 409
    assert post(h, q, tap(v), "b").status_code == 410
    assert not cal.writes
    assert post(h, q, tap(v)).json()["state"] == "deleted"
    assert post(h, q, tap(v)).status_code == 410
    assert cal.writes == ["DELETE"]
    if h["backend"] == "sqlite":
        check_dump(h)


def test_changed_revoked_stale_and_uncertain(harness, tmp_path):
    h = harness
    p, cal, b, g, deletion = fixture(h, tmp_path)

    def attempt():
        return post(h, p + "/change-preview", b | dict(operation_id=str(uuid4())))

    q = p + "/change-confirm"
    for key, value in [
        ("description", "hidden"),
        ("attendees", [{}]),
        ("recurringEventId", "series"),
        ("extraData", "unknown"),
    ]:
        cal.row[key] = value
        assert attempt().status_code == 409
        del cal.row[key]
    v = attempt().json()
    cal.row["status"] = "cancelled"
    assert post(h, q, tap(v)).status_code == 409
    cal.row["status"] = "confirmed"
    v = attempt().json()
    cal.outcome = 412
    assert post(h, q, tap(v)).json()["state"] == "stale"
    cal.outcome = 0
    v = attempt().json()
    assert post(h, q, tap(v)).json()["state"] == "unknown"
    assert attempt().status_code == 409
    assert cal.writes == ["DELETE", "DELETE"]
    assert (
        deletion(
            g | dict(operation_id=str(uuid4()), expected_revision=1, enabled=False)
        ).status_code
        == 200
    )


def test_deletion_requires_live_grant_after_review(harness, tmp_path):
    h = harness
    p, cal, b, g, deletion = fixture(h, tmp_path)
    card = post(h, p + "/change-preview", b).json()
    assert (
        deletion(
            g | dict(operation_id=str(uuid4()), expected_revision=1, enabled=False)
        ).status_code
        == 200
    )
    assert post(h, p + "/change-confirm", tap(card)).status_code == 409
    assert not cal.writes


def test_no_calendar_event_or_window_in_provider_logs(caplog):
    import logging
    from types import SimpleNamespace

    import httpx

    from ada.calendar_changes import transport

    store = SimpleNamespace(
        transport=httpx.MockTransport(lambda _: httpx.Response(204)), check=lambda *_: None
    )
    session = SimpleNamespace(
        store=store,
        purpose="calendar_change",
        owner=None,
        key=None,
        expires=float("inf"),
        token="test",
    )
    with caplog.at_level(logging.DEBUG):
        transport(
            session, "DELETE", params={"sendUpdates": "none"}, row=dict(id="hidden123", etag='"v1"')
        )
    assert "hidden123" not in caplog.text and "sendUpdates" not in caplog.text
