from uuid import uuid4

from test_modes import NOON, choose, present
from test_outreach import claim, post, send, session, state


def focus(rev=1, minutes=25, **kw):
    return (
        dict(operation_id=str(uuid4()), expected_epoch=0, expected_revision=rev, minutes=minutes)
        | kw
    )


def test_focus_expires_across_restart_and_revokes_prior_claim(harness):
    h = harness
    path, s, offer = session(h)
    offer()
    c = h["client"]
    q = path + "/focus"
    b = focus()
    assert post(h, q, b).status_code == 409
    h["settings"].outreach_focus = True
    assert c.post(q, json=b).status_code == 401
    assert c.post(q, json=b, headers=h["b"]).status_code == 404
    assert post(h, q, b | dict(expected_epoch=9)).status_code == 410
    assert post(h, q, b | dict(minutes=181)).status_code == 422
    assert present(h, path).json()["speech_allowed"]
    req = claim()
    lease = post(h, path + "/claim", req).json()
    out = post(h, q, b).json()
    assert (
        out["focus_until"] == NOON + 25 * 60000
        and out["revision"] == 2
        and not out["speech_allowed"]
    )
    assert post(h, q, b).json() == out
    assert post(h, q, b | dict(minutes=0)).status_code == 409
    assert send(h, path, req, lease).status_code == 409
    assert not present(h, path, expected_revision=2).json()["speech_allowed"]
    assert len(c.get(path + "/inbox", headers=h["a"]).json()["items"]) == 1
    h["settings"].outreach_focus = False
    assert state(post(h, path + "/claim", claim(expected_revision=2))) == "held"
    h["settings"].outreach_focus = True
    assert (
        c.put(path + "/mode", headers=h["a"], json=choose(expected_revision=2)).json()[
            "focus_until"
        ]
        == out["focus_until"]
    )
    fresh = type(s)(s.scheduler, s.settings)
    fresh.history = s.history
    fresh.clock = s.clock
    p = h["app"].state.security.authenticate(h["a"]["Authorization"].split()[1])
    assert fresh.mode(h["a_id"], path.split("/")[3], p).focus_until == out["focus_until"]
    s.clock = lambda: NOON + 25 * 60000
    assert c.get(path + "/mode", headers=h["a"]).json()["focus_until"] == 0
    assert not c.get(path + "/inbox", headers=h["a"]).json()["items"]


def test_focus_holds_even_high_priority_until_release(harness):
    h = harness
    path, s, offer = session(h, notices=True)
    h["settings"].outreach_focus = True
    h["settings"].outreach_notifications = True
    offer(priority=3)
    assert post(h, path + "/focus", focus(allow_due=True)).json()["focus_due"]
    assert state(post(h, path + "/claim", claim("notice", expected_revision=2))) == "held"
    assert post(h, path + "/focus", focus(2, 0)).json()["focus_until"] == 0
    assert state(post(h, path + "/claim", claim("notice", expected_revision=3))) == "claimed"


def test_desktop_category_requires_continuous_opt_in(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "apps/desktop-voice"))
    import focus_local

    f = focus_local.Suggestion()
    visits = []

    def code():
        visits.append(1)
        return "development"

    assert not f.sample(1, False, code) and not visits
    for at in range(1, 600, 5):
        assert not f.sample(at, True, code)
    assert f.sample(601, True, code)
    assert not f.sample(606, True, code)
    assert not f.sample(2000, True, code)
    assert not f.sample(2005, True, lambda: None)
    assert not f.sample(2010, False, code)


def test_only_selected_scheduled_notices_bypass(harness):
    from test_modes import ready
    from test_schedules import BASE, setup_schedule

    h = harness
    _, s = ready(h)
    sched, scope, _, _, _ = setup_schedule(h)
    path = f"/v1/scopes/{scope}/outreach"
    s.clock = lambda: sched.clock()
    h["client"].put(
        path + "/mode", headers=h["a"], json=choose(selected="public", notices=True)
    ).raise_for_status()
    sched.clock = lambda: BASE + 61000
    assert sched.run_once()
    h["settings"].outreach_focus = True
    h["settings"].outreach_notifications = True
    assert post(h, path + "/focus", focus()).status_code == 200
    assert state(post(h, path + "/claim", claim("notice", expected_revision=2))) == "held"
    assert post(h, path + "/focus", focus(2, allow_due=True)).status_code == 200
    assert state(post(h, path + "/claim", claim("notice", expected_revision=3))) == "claimed"


def test_desktop_focus_controls_and_summary(harness):
    from test_desktop_voice import create
    from test_history import TestVault
    from test_work import setup

    from ada.history import History

    h = harness
    cid, scope = setup(h)
    h["settings"].outreach_enabled = True
    h["settings"].outreach_focus = True
    h["app"].state.outreach.history = History(TestVault())
    _, client, _, _ = create(h)
    client.select(cid)
    original = client.mode()
    held = client.focus(original, 25)
    assert held["focus_until"] > 0 and held["scope_id"] == scope
    assert not held["focus_suggestion"] and not held["speech_allowed"]
    stopped = client.focus(held, 0)
    assert not stopped["focus_until"] and not client.inbox(stopped)["items"]
