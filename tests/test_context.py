"""An Auto hint expires, never grants privacy and cannot override an owner mode."""

from uuid import uuid4

from test_modes import NOON, choose, present, ready
from test_work import setup


def body(**kw):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_revision=1,
            observed_at=NOON,
            mode="home",
            evidence_count=2,
            sustained_ms=60000,
            interrupted=False,
        )
        | kw
    )


def auto(h):
    path, s = ready(h)
    h["client"].put(path + "/mode", headers=h["a"], json=choose(selected="auto")).raise_for_status()
    h["settings"].outreach_context = True
    return path, s


def test_clues_unavailable_stale_replayed_or_revoked(harness):
    h = harness
    path, s = auto(h)
    http = h["client"]

    def send(b):
        return http.post(path + "/context", json=b, headers=h["a"])

    assert http.post(path + "/context", json=body()).status_code == 401
    assert http.post(path + "/context", json=body(), headers=h["b"]).status_code == 404
    h["settings"].outreach_context = False
    assert send(body()).status_code == 409
    h["settings"].outreach_context = True
    assert send(body(latitude=1)).status_code == 422
    assert send(body(expected_epoch=7)).status_code == 410
    for kw in [
        dict(expected_revision=0),
        dict(observed_at=NOON + 6000),
        dict(observed_at=NOON - 10001),
    ]:
        assert send(body(**kw)).status_code == 409
    assert send(body(evidence_count=1)).json()["effective"] == "public"
    s.clock = lambda: NOON + 1
    assert send(body(observed_at=NOON + 1, sustained_ms=59999)).json()["effective"] == "public"
    b = body(observed_at=NOON + 2)
    s.clock = lambda: NOON + 2
    result = send(b).json()
    assert (
        result["effective"] == "home"
        and result["selected"] == "auto"
        and not result["speech_allowed"]
    )
    assert send(b | dict(mode="work")).status_code == 409
    assert present(h, path).json()["speech_allowed"]
    _, other = setup(h)
    assert (
        http.get(f"/v1/scopes/{other}/outreach/mode", headers=h["a"]).json()["effective"] == "home"
    )
    s.clock = lambda: NOON + 8000
    assert send(b).json()["effective"] == "home"
    s.clock = lambda: NOON + 30003
    assert http.get(path + "/mode", headers=h["a"]).json()["effective"] == "public"
    assert send(b).status_code == 409


def test_interruption_override_disable_and_clear(harness):
    h = harness
    path, s = auto(h)
    http = h["client"]

    def send(i, **kw):
        s.clock = lambda: NOON + i
        return http.post(path + "/context", headers=h["a"], json=body(observed_at=NOON + i, **kw))

    assert send(1, mode="work").json()["effective"] == "work"
    assert send(2, interrupted=True).json()["effective"] == "public"
    assert not present(h, path).json()["speech_allowed"]
    assert send(3).json()["effective"] == "home"
    assert send(4, mode="clear", evidence_count=0, sustained_ms=0).json()["effective"] == "public"
    assert send(5).json()["effective"] == "home"
    out = http.put(
        path + "/mode", headers=h["a"], json=choose(selected="public", expected_revision=1)
    )
    assert out.json()["effective"] == "public"
    assert send(6).status_code == 409
    assert send(7, expected_revision=2).json()["effective"] == "public"
    assert (
        http.put(
            path + "/mode", headers=h["a"], json=choose(selected="auto", expected_revision=2)
        ).json()["effective"]
        == "public"
    )
    assert send(8, expected_revision=3).json()["effective"] == "home"
    h["settings"].outreach_context = False
    assert http.get(path + "/mode", headers=h["a"]).json()["effective"] == "public"
    h["settings"].outreach_context = True
    assert http.get(path + "/mode", headers=h["a"]).json()["effective"] == "public"


def test_two_sessions_conflict_logout_and_reuse(harness):
    import httpx
    from test_coach_http import loopback
    from test_password_sessions import login
    from test_password_sessions import setup as credentials

    h = harness
    path, s = auto(h)
    credentials(h)
    other = {"Authorization": "Bearer " + login(h).json()["access_token"]}
    with loopback(h["app"]) as base, httpx.Client(base_url=base, trust_env=False) as c:
        one = body()
        assert c.post(path + "/context", json=one, headers=h["a"]).json()["effective"] == "home"
        assert (
            c.post(path + "/context", json=body(mode="work"), headers=other).json()["effective"]
            == "public"
        )
        assert c.post("/v1/auth/logout", headers=other).status_code == 200
        assert c.get(path + "/mode", headers=h["a"]).json()["effective"] == "home"
        s.clock = lambda: NOON + 1
        assert (
            c.post(
                path + "/context", json=body(mode="work", observed_at=NOON + 1), headers=h["a"]
            ).json()["effective"]
            == "work"
        )
        s.clock = lambda: NOON + 2
        assert (
            c.post(
                path + "/context", json=one | dict(observed_at=NOON + 2), headers=h["a"]
            ).status_code
            == 409
        )


def test_arrival_control_is_current_private_and_quiet(harness):
    h = harness
    path, s = auto(h)
    c = h["client"]

    def panel():
        return c.get(path + "/mode", headers=h["a"]).json()

    assert not panel()["place_inbox"]

    def arrive(at, rev=1, **kw):
        s.clock = lambda: NOON + at
        return c.post(
            path + "/context",
            headers=h["a"],
            json=body(
                mode="public",
                evidence_count=1,
                sustained_ms=0,
                observed_at=NOON + at,
                expected_revision=rev,
                **kw,
            ),
        ).json()

    assert arrive(1)["place_inbox"]
    assert not arrive(2, interrupted=True)["place_inbox"]
    assert arrive(3)["place_inbox"]
    s.clock = lambda: NOON + 31000
    assert not panel()["place_inbox"]
    assert (
        c.post(
            path + "/topic",
            headers=h["a"],
            json=dict(
                operation_id=str(uuid4()),
                expected_epoch=0,
                expected_revision=1,
                topic="place",
                action="stop",
            ),
        ).status_code
        == 200
    )
    assert not arrive(32000, 2)["place_inbox"]
    assert not c.get(path + "/inbox", headers=h["a"]).json()["items"]
