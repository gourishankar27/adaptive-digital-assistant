"""A separately granted, single conditional change. No real Google traffic."""

import json
from uuid import uuid4

import httpx
from test_connected import CLOCK
from test_event_creation import permit, post, setup, tap
from test_temporary import CANARY, check_dump
from test_workspace import enroll


class Calendar:
    def __init__(self, f):
        self.f = f
        self.row = f.result["structuredContent"] | dict(
            etag='"v1"', reminders={"useDefault": False}
        )
        self.row.pop("useDefaultReminders")
        self.writes = []
        self.outcome = 200
        self.conflict = False
        self.role = "owner"

    def handle(self, r):
        if r.url.host != "www.googleapis.com":
            return self.f.handle(r)
        assert r.url.path.startswith("/calendar/v3/calendars/primary/events")
        if r.method == "GET":
            items = [self.row]
            if r.url.params["timeMin"].startswith("2026-03-09"):
                items = [dict(id="busy")] if self.conflict else []
            return httpx.Response(200, json=dict(accessRole=self.role, items=items))
        assert r.url.path.endswith("/fixture")
        assert r.headers["If-Match"] == '"v1"'
        assert r.url.params["sendUpdates"] == "none"
        self.writes.append(r.method)
        if self.outcome == 0:
            raise httpx.ReadTimeout("synthetic")
        if self.outcome != 200:
            return httpx.Response(self.outcome)
        body = json.loads(r.content)
        assert set(body) == {"start", "end"}
        self.row.update(body, etag='"v2"')
        return httpx.Response(200, json=self.row)


def prepared(h, tmp, *, created=True):
    p, s, f, g, b = setup(h, tmp)
    assert permit(h, p, g).status_code == 200
    if created:
        result = post(h, p + "/preview", b)
        assert post(h, p + "/confirm", tap(result.json())).json()["state"] == "created"
    h["settings"].calendar_changes_enabled = True
    cal = Calendar(f)
    s.accounts.transport = httpx.MockTransport(cal.handle)
    k = enroll(s.accounts, h["a_id"], "calendar_change")
    g = g | dict(account_id=str(k), operation_id=str(uuid4()))
    draft = b | dict(
        operation_id=str(uuid4()),
        account_id=str(k),
        action="move",
        new_start_local="2026-03-09T12:00",
    )
    return p, s, g, draft, cal


def allow(h, p, g):
    return h["client"].put(p + "/change-access", headers=h["a"], json=g)


def test_change_requires_creation_proof(harness, tmp_path):
    h = harness
    p, s, g, b, cal = prepared(h, tmp_path, created=False)
    assert allow(h, p, g).status_code == 409
    assert not cal.writes


def test_conditional_move(harness, tmp_path):
    h = harness
    p, s, g, b, cal = prepared(h, tmp_path)
    assert allow(h, p, g | dict(voice=True)).status_code == 409
    assert allow(h, p, g).status_code == 200
    preview = p + "/change-preview"
    confirm = p + "/change-confirm"
    assert post(h, preview, b, "b").status_code == 404
    assert h["client"].post(preview, json=b).status_code == 401
    assert post(h, preview, b | dict(expected_epoch=1)).status_code == 410
    assert post(h, preview, b | dict(new_start_local="2026-03-08T02:30")).status_code == 422
    v = post(h, preview, b)
    assert v.status_code == 200
    card = v.json()
    assert card["new_end_local"] == "2026-03-09T13:00"
    assert card["title"] == CANARY and "primary" in card["effects"]
    for extra in [
        dict(unlocked=False),
        dict(method="spoken"),
        dict(preview_id=str(uuid4())),
        dict(minutes=90),
    ]:
        assert post(h, confirm, tap(card, **extra)).status_code in (409, 422)
    assert post(h, confirm, tap(card), "b").status_code in (404, 410)
    assert not cal.writes
    result = post(h, confirm, tap(card))
    assert result.status_code == 200 and result.json()["state"] == "moved"
    assert post(h, confirm, tap(card)).status_code == 410
    assert post(h, preview, b).status_code == 409
    assert cal.writes == ["PATCH"]
    if h["backend"] == "sqlite":
        check_dump(h)


def test_recheck_ownership_version_notice_conflict_and_revocation(harness, tmp_path):
    h = harness
    p, s, g, b, cal = prepared(h, tmp_path)
    assert allow(h, p, g).status_code == 200

    def review():
        return post(h, p + "/change-preview", b | dict(operation_id=str(uuid4())))

    for change in [
        dict(attendees=[{}]),
        dict(etag=None),
        dict(recurrence=["rule"]),
        dict(reminders={"useDefault": True}),
        dict(organizer={"self": False}),
        dict(attachments=[{}]),
    ]:
        old = cal.row
        cal.row = old | change
        assert review().status_code == 409
        cal.row = old
    for k, val in [("conflict", True), ("role", "writer")]:
        card = review().json()
        before = getattr(cal, k)
        setattr(cal, k, val)
        assert post(h, p + "/change-confirm", tap(card)).status_code == 409
        setattr(cal, k, before)
    card = review().json()
    cal.row["etag"] = '"v3"'
    assert post(h, p + "/change-confirm", tap(card)).status_code == 409
    card = review().json()
    assert (
        allow(
            h, p, g | dict(operation_id=str(uuid4()), enabled=False, expected_revision=1)
        ).status_code
        == 200
    )
    assert post(h, p + "/change-confirm", tap(card)).status_code == 409
    assert not cal.writes


def test_conditional_race_timeout_restart_interlock(harness, tmp_path):
    h = harness
    p, s, g, b, cal = prepared(h, tmp_path)
    assert allow(h, p, g).status_code == 200

    def review():
        return post(h, p + "/change-preview", b | dict(operation_id=str(uuid4())))

    card = review().json()
    cal.outcome = 412
    assert post(h, p + "/change-confirm", tap(card)).json()["state"] == "stale"
    card = review().json()
    cal.outcome = 0
    assert post(h, p + "/change-confirm", tap(card)).json()["state"] == "unknown"
    h["app"].state.temporary.clear()
    assert review().status_code == 409
    assert (
        h["client"].get(p + "/interlock", headers=h["a"]).json()["operation_id"]
        == card["operation_id"]
    )
    ack = tap(card)
    ack.pop("preview_id")
    ack["checked"] = True
    assert post(h, p + "/reconcile", ack).status_code == 409
    s.clock = lambda: CLOCK + 180000
    assert post(h, p + "/reconcile", ack).status_code == 200
    assert review().status_code == 200
    assert cal.writes == ["PATCH", "PATCH"]


def test_concurrent_double_tap_real_http(harness, tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from test_coach_http import loopback

    h = harness
    p, s, g, b, cal = prepared(h, tmp_path)
    assert allow(h, p, g).status_code == 200
    with (
        loopback(h["app"]) as url,
        httpx.Client(base_url=url, headers=h["a"], trust_env=False) as http,
    ):
        review = http.post(p + "/change-preview", json=b)
        assert review.status_code == 200
        assert review.headers["cache-control"] == "no-store"
        decision = tap(review.json())
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(
                workers.map(lambda _: http.post(p + "/change-confirm", json=decision), range(2))
            )
        assert sorted(r.status_code for r in responses) in [[200, 409], [200, 410]]
        assert cal.writes == ["PATCH"]
        assert all(CANARY not in r.text for r in responses)
