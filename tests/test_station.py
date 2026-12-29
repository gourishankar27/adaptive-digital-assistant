"""Windows request authority never comes from a filename, tool or model."""

from uuid import uuid4

from test_history import TestVault
from test_password_sessions import login, setup
from test_work import setup as conversation

from ada.history import History

NOW = 1780000000000


def start(h):
    _, scope = conversation(h)
    setup(h)
    server = h["app"].state.station
    server.history = History(TestVault())
    server.clock = lambda: NOW

    def session():
        return {"Authorization": "Bearer " + login(h).json()["access_token"]}

    desk, phone = session(), session()
    path = f"/v1/scopes/{scope}/station"
    h["settings"].station_enabled = True
    return path, server, desk, phone


def grant(h, url, desk, **kw):
    params = (
        dict(
            operation_id=str(uuid4()),
            helper_id=str(uuid4()),
            expected_epoch=0,
            private_display=False,
            review="confirm",
            actions=["find", "search", "summary"],
        )
        | kw
    )
    return h["client"].put(url + "/grant", headers=desk, json=params), params


def request(g, **kw):
    return (
        dict(
            operation_id=str(uuid4()),
            grant_id=g["grant_id"],
            expected_epoch=0,
            action="summary",
            path="notes/Example.txt",
        )
        | kw
    )


def test_risk_matrix_and_ambiguous_names():
    from ada.station import classify, valid_path

    assert classify("find", False) == "read"
    assert classify("view", False) == "review"
    assert classify("calculator", True) == "visible"
    assert classify("workspace", True) == "review"
    for name in [
        "shell",
        "install",
        "arbitrary",
        "pay",
        "credentials",
        "close",
        "delete",
        "upload",
        "send",
        "open_url",
        "run",
        "write",
        "restart",
        "screenshot",
        "sudo",
    ]:
        assert classify(name, True) == "deny"
    assert valid_path("demo/notes.txt")
    for v in [
        "D:/a.txt",
        "../a.txt",
        "\\\\host\\public\\a.txt",
        "CON.txt",
        "notes.txt:foo",
        "LPT1.txt",
        "a./b.txt",
        "a.txt.exe",
        "settings.txt",
        "private_key.txt",
        "browser/profile.txt",
        "passwords.txt",
        ".hidden.txt",
        "a\nb.txt",
        "a.txt ",
        "test.lnk",
        "a.bat",
        "b.docm",
        "outer//n.txt",
        "~1/notes.txt",
        "x" * 300 + ".md",
    ]:
        assert not valid_path(v)


def test_owner_requests_bound_to_active_desktop_and_grant(harness):
    h = harness
    path, s, desk, phone = start(h)
    c = h["client"]
    assert c.get(path + "/grant").status_code == 401
    assert c.get(path + "/grant", headers=h["b"]).status_code == 404
    assert grant(h, path, h["a"])[0].status_code == 409
    assert grant(h, path, desk, expected_epoch=2)[0].status_code == 410
    assert grant(h, path, desk, actions=["shell"])[0].status_code == 422
    ok, enroll = grant(h, path, desk)
    assert ok.status_code == 200
    g = ok.json()
    assert "helper_id" not in g
    assert c.get(path + "/grant", headers=phone).json() == g

    def ask(b):
        return c.post(path + "/request", headers=phone, json=b)

    a = request(g)
    for patch in [
        dict(query="add"),
        dict(path="secret.txt"),
        dict(path="/tmp/notes.md"),
        dict(path=""),
        dict(run="test"),
        dict(action="shell"),
    ]:
        assert ask(a | patch).status_code == 422
    assert ask(request(g, action="view")).status_code == 409
    assert ask(a).json()["state"] == "requested"
    assert ask(a).status_code == 409
    assert ask(a | {"path": "other.txt"}).status_code == 409
    assert ask(a | {"expected_epoch": 2, "operation_id": str(uuid4())}).status_code == 410
    s.clock = lambda: NOW + 15000
    assert ask(request(g)).status_code == 409
    revoke = dict(grant_id=g["grant_id"], operation_id=str(uuid4()))
    assert c.post(path + "/revoke", headers=phone, json=revoke).status_code == 200
    assert not c.get(path + "/grant", headers=phone).json()["online"]
    assert ask(request(g)).status_code == 409
    assert c.put(path + "/grant", headers=desk, json=enroll).status_code == 409
    h["settings"].station_enabled = False
    assert c.get(path + "/grant", headers=desk).status_code == 409
