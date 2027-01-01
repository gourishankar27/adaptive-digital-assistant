"""A desktop suggestion has no authority to create a reminder."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import make_conversation
from test_companion import turn
from test_curiosity import scope_for
from test_features import change, put, setup
from test_modes import choose
from test_schedule_time import definition
from test_schedules import BASE
from test_windows_coaching import annotate

from ada.models import now_ms
from ada.providers import Completion

ASK = "Remind me to call Lee tomorrow at 5 pm."


def arranged(h, text=ASK, origin="typed"):
    setup(h, "time_sense,said_by,scheduling")
    app = h["app"].state
    h["settings"].scheduler_enabled = True
    h["settings"].outreach_enabled = True
    app.outreach.history = app.features.history
    app.scheduling.clock = lambda: BASE
    c = h["client"]
    cid, _ = make_conversation(h)
    s = scope_for(h, cid)
    for key in ("mind", "said_by", "time_sense"):
        put(h, change(h, s, key))
    h["provider"].complete = lambda _: Completion("An ordinary reply.", "synthetic")
    rid, _ = turn(h, cid, text)
    annotate(h, cid, s, rid, text, origin)
    put(h, change(h, s, "scheduling"))
    clock = dict(
        operation_id=str(uuid4()),
        scope_id=s,
        expected_revision=4,
        clock_revision=0,
        epoch=0,
        zone="America/Phoenix",
        observed_at=now_ms(),
    )
    result = c.put("/v1/me/clock", headers=h["a"], json=clock)
    assert result.status_code == 200 and result.json()["revision"] == 5
    rev = c.get("/v1/scheduling/policy", headers=h["a"]).json()
    if not rev["enabled"]:
        assert (
            c.post(
                "/v1/scheduling/policy",
                headers=h["a"],
                json=dict(
                    operation_id=str(uuid4()), expected_revision=rev["revision"], enabled=True
                ),
            ).status_code
            == 200
        )
    return s, rid, clock | {"expected_revision": 5}


def review(h, s, rid, who="a"):
    return h["client"].post(
        f"/v1/requests/{rid}/reminder-review",
        headers=h[who] if who else {},
        json=dict(operation_id=str(uuid4()), expected_revision=5, epoch=0, scope_id=s),
    )


@pytest.mark.parametrize(
    "text,origin",
    [
        (ASK, "pasted"),
        ("I will call Lee tomorrow.", "pasted"),
        ('"I will call Lee tomorrow."', "typed"),
        ("Maybe I will call Lee tomorrow.", "typed"),
        ("I'll call Lee or Sam.", "typed"),
    ],
)
def test_no_implied_promise(harness, text, origin):
    h = harness
    s, rid, _ = arranged(h, text, origin)
    assert review(h, s, rid).json()["kind"] == "none"
    assert review(h, s, rid, None).status_code == 401
    assert review(h, s, rid, "b").status_code == 404


def test_one_incidental_offer_and_no_automatic_write(harness):
    h = harness
    s, rid, _ = arranged(h, "I will call Lee tomorrow.")
    c = h["client"]
    base = f"/v1/scopes/{s}"
    assert review(h, s, rid).json()["kind"] == "none"
    assert c.put(base + "/outreach/mode", headers=h["a"], json=choose()).status_code == 200
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: review(h, s, rid).json(), range(2)))
    assert sorted(x["kind"] for x in results) == ["none", "promise"]
    offer = next(x for x in results if x["kind"] == "promise")
    card = c.get(base + "/outreach/promises/" + offer["source_id"], headers=h["a"]).json()
    assert card["request_id"] == rid and card["person"] == "Lee" and offer["decision_id"]
    assert review(h, s, rid).json()["kind"] == "none"
    for path in ("/work", "/schedules"):
        assert c.get(base + path, headers=h["a"]).json() == []


def preview(h, s, rid):
    direct = review(h, s, rid).json()
    assert direct["kind"] == "direct" and direct["decision_id"] is None
    key = direct["schedule_id"]
    c = h["client"]
    policy = c.get("/v1/scheduling/policy", headers=h["a"]).json()
    fence = dict(
        schedule_id=key,
        expected_generation=0,
        request_id=rid,
        revision=5,
        epoch=0,
        clock_revision=1,
    )
    data = dict(operation_id=str(uuid4()), definition=definition(), desktop=fence)
    url = f"/v1/scopes/{s}/schedules/preview"
    assert c.post(url, json=data, headers=h["b"]).status_code == 404
    assert (
        c.post(
            url, json=data | {"desktop": fence | {"clock_revision": 2}}, headers=h["a"]
        ).status_code
        == 409
    )
    res = c.post(url, json=data, headers=h["a"])
    assert res.status_code == 200, res.text
    assert "desktop" not in res.json()
    return key, dict(
        operation_id=str(uuid4()),
        preview_id=data["operation_id"],
        expected_generation=0,
        consent_revision=policy["revision"],
    )


def test_same_statement_same_schedule_and_lost_confirmation(harness):
    h = harness
    s, rid, _ = arranged(h)
    key, first = preview(h, s, rid)
    key2, second = preview(h, s, rid)
    assert key2 == key
    c = h["client"]

    def confirm(body, ident=key):
        return c.post(f"/v1/schedules/{ident}/confirm", headers=h["a"], json=body)

    assert confirm(first, str(uuid4())).status_code == 409
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(confirm, [first, second]))
    assert sorted(r.status_code for r in responses) == [200, 409]
    winner = next(r.json() for r in responses if r.status_code == 200)
    receipt = c.get("/v1/scheduling/receipts/" + winner["operation_id"], headers=h["a"])
    assert receipt.json() == winner
    assert (
        confirm(first if winner["operation_id"] == first["operation_id"] else second).json()
        == winner
    )
    assert (
        confirm(second | dict(expected_generation=1, operation_id=str(uuid4()))).status_code == 409
    )
    assert len(c.get(f"/v1/scopes/{s}/schedules", headers=h["a"]).json()) == 1


def test_travel_invalidates_review_even_before_timeout(harness):
    h = harness
    s, rid, clock = arranged(h)
    key, body = preview(h, s, rid)
    c = h["client"]
    assert (
        c.put(
            "/v1/me/clock",
            headers=h["a"],
            json=clock
            | dict(operation_id=str(uuid4()), clock_revision=1, zone="UTC", observed_at=now_ms()),
        ).status_code
        == 200
    )
    assert c.post(f"/v1/schedules/{key}/confirm", headers=h["a"], json=body).status_code == 409
    assert c.get(f"/v1/scopes/{s}/schedules", headers=h["a"]).json() == []
