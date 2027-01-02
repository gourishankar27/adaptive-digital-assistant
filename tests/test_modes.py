"""One choice per owner. A mode is never proof of privacy."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_history import TestVault
from test_work import setup

from ada.history import History

NOON = 1772366400000


def ready(h):
    _, scope = setup(h)
    svc = h["app"].state.outreach
    svc.clock = lambda: NOON
    svc.history = History(TestVault())
    h["settings"].outreach_enabled = True
    return f"/v1/scopes/{scope}/outreach", svc


def choose(**kw):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_revision=0,
            selected="home",
            zone="UTC",
            quiet_start=1320,
            quiet_end=480,
            enabled=True,
            paused=False,
            speech=True,
            notices=False,
        )
        | kw
    )


def present(h, path, **kw):
    return h["client"].post(
        path + "/presence",
        headers=h["a"],
        json=dict(
            expected_revision=1,
            expected_epoch=0,
            foreground=True,
            unlocked=True,
            safe_route=True,
            private_space=True,
            guests=False,
            shared=False,
            call=False,
            focus=False,
        )
        | kw,
    )


def test_manual_cas_and_owner_wide_replay(harness):
    h = harness
    path, s = ready(h)
    c = h["client"]
    url = path + "/mode"
    assert c.get(url).status_code == 401
    assert c.get(url, headers=h["b"]).status_code == 404
    assert (
        c.get(path.replace(path.split("/")[3], str(uuid4())) + "/mode", headers=h["a"]).status_code
        == 404
    )

    def put(b):
        return c.put(url, headers=h["a"], json=b)

    assert c.get(url, headers=h["a"]).json()["effective"] == "public"
    assert put(choose(zone="uncertain")).status_code == 422
    assert put(choose(expected_epoch=1)).status_code == 410
    a = choose()
    assert not put(a).json()["speech_allowed"]
    assert put(a).json()["revision"] == 1
    assert put(a | dict(selected="public")).status_code == 409
    assert put(choose()).status_code == 409
    _, other = setup(h)
    assert c.get(f"/v1/scopes/{other}/outreach/mode", headers=h["a"]).json()["effective"] == "home"
    with ThreadPoolExecutor(2) as pool:
        assert sorted(
            pool.map(
                lambda mode: put(choose(selected=mode, expected_revision=1)).status_code,
                ["public", "work"],
            )
        ) == [200, 409]
    assert present(h, path).status_code == 409
    assert put(choose(expected_revision=2, selected="auto")).json()["effective"] == "public"
    h["settings"].outreach_enabled = False
    assert c.get(url, headers=h["a"]).status_code == 409


def test_private_space_never_overrides_veto_or_stale_presence(harness):
    h = harness
    path, s = ready(h)
    c = h["client"]

    def mode():
        return c.get(path + "/mode", headers=h["a"]).json()

    assert c.put(path + "/mode", headers=h["a"], json=choose()).status_code == 200
    assert present(h, path).json()["speech_allowed"]
    for key in [
        "foreground",
        "unlocked",
        "safe_route",
        "private_space",
        "guests",
        "shared",
        "call",
        "focus",
    ]:
        assert not present(h, path, **{key: key in ["guests", "shared", "call", "focus"]}).json()[
            "speech_allowed"
        ]
    assert present(h, path).json()["speech_allowed"]
    s.clock = lambda: NOON + 15000
    assert not mode()["speech_allowed"]
    s.clock = lambda: NOON + 12 * 3600000
    assert not present(h, path).json()["speech_allowed"]
    s.clock = lambda: NOON
    assert present(h, path).json()["speech_allowed"]
    s.settings.outreach_enabled = False
    assert present(h, path).status_code == 409
    s.settings.outreach_enabled = True
    assert not mode()["speech_allowed"]
    p = h["app"].state.security.authenticate(h["a"]["Authorization"].split()[1])
    from dataclasses import replace

    from ada.errors import ServiceError

    with pytest.raises(ServiceError):
        s.mode(h["a_id"], path.split("/")[3], replace(p, epoch=4))


def test_temporary_quiet_window_ends_without_overwriting_manual_settings(harness):
    from ada.modes import quiet

    h = harness
    path, service = ready(h)
    owner = h["a"]
    assert h["client"].put(path + "/mode", headers=owner, json=choose()).is_success
    url = path + "/quiet"
    body = dict(operation_id=str(uuid4()), expected_epoch=0, expected_revision=1, minutes=60)
    assert h["client"].post(url, json=body).status_code == 401
    assert h["client"].post(url, headers=h["b"], json=body).status_code == 404
    r = h["client"].post(url, headers=owner, json=body)
    assert r.is_success, r.text
    assert r.json()["until"] == NOON + 3600000
    assert h["client"].post(url, headers=owner, json=body).json() == r.json()
    assert (
        h["client"].post(url, headers=owner, json=body | {"operation_id": str(uuid4())}).status_code
        == 409
    )
    with h["sessions"]() as db:
        from sqlalchemy import select

        from ada.history_models import HistoryRecord
        from ada.models import User

        u = db.get(User, h["a_id"])
        r = db.scalar(select(HistoryRecord).filter_by(owner_id=u.id, kind="mode_control"))
        cfg = service.history.read(db, u, r.scope_id, r)
        assert quiet(cfg, NOON + 3599999) and not quiet(cfg, NOON + 3600000)
        assert cfg["selected"] == "home" and not cfg["paused"] and not cfg["focus_until"]
