"""One foreground confirmation per exact owner-only event. Synthetic provider only."""

from uuid import uuid4

from test_connected import CLOCK, DAY
from test_speech_http import device
from test_temporary import CANARY, check_dump, connect
from test_workspace import challenge, enroll, grant_scopes


def setup(h, tmp_path):
    path, s, f, a, b = connect(h, tmp_path)
    p = path + "/calendar"
    http = h["client"]
    h["a"] = device(h)
    h["settings"].calendar_creation_enabled = True
    assert http.post(p + "/read", headers=h["a"], json=b).status_code == 200
    f.tool = "create_event"
    f.scope = " ".join(grant_scopes("calendar_create"))
    k = enroll(s.accounts, h["a_id"], "calendar_create")
    grant = a | dict(
        account_id=str(k), operation_id=str(uuid4()), voice=False, expires_at=CLOCK + DAY
    )
    f.calls.clear()
    draft = dict(
        operation_id=str(uuid4()),
        expected_epoch=0,
        expected_revision=1,
        account_id=str(k),
        title=CANARY,
        start_local="2026-03-08T11:00",
        timezone="America/New_York",
        minutes=60,
    )
    f.result = {
        "structuredContent": dict(
            id="fixture",
            status="confirmed",
            summary=CANARY,
            organizer={"self": True},
            start={"dateTime": "2026-03-08T11:00:00-04:00"},
            end={"dateTime": "2026-03-08T12:00:00-04:00"},
            useDefaultReminders=False,
            visibility="private",
        )
    }
    return p, s, f, grant, draft


def post(h, path, b, actor="a"):
    return h["client"].post(path, headers=h[actor], json=b)


def permit(h, p, g):
    return h["client"].put(p + "/create-access", headers=h["a"], json=g)


def tap(card, **kw):
    return (
        dict(
            operation_id=card["operation_id"],
            preview_id=card["preview_id"],
            unlocked=True,
            foreground=True,
            method="tap",
        )
        | kw
    )


def test_tap_once_exact_guest_free_synthetic_event(harness, tmp_path):
    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    assert post(h, p + "/preview", b).status_code == 409
    assert permit(h, p, g).status_code == 200
    for extra in [
        dict(guests=["other"]),
        dict(start_local="2026-03-08T02:10"),
        dict(start_local="2026-11-01T01:30"),
        dict(minutes=0),
        dict(title=" "),
        dict(attachments=[]),
    ]:
        assert post(h, p + "/preview", b | extra).status_code == 422
    assert not f.calls
    r = post(h, p + "/preview", b)
    assert r.status_code == 200 and r.json()["end_local"] == "2026-03-08T12:00"
    card = r.json()
    for extra in [
        dict(preview_id=str(uuid4())),
        dict(foreground=False),
        dict(unlocked=False),
        dict(title="edited"),
        dict(response="yes"),
    ]:
        assert post(h, p + "/confirm", tap(card, **extra)).status_code in (409, 422)
    assert post(h, p + "/confirm", tap(card), "b").status_code in (404, 410)
    assert not f.calls
    r = post(h, p + "/confirm", tap(card))
    assert r.status_code == 200 and r.json()["state"] == "created"
    assert post(h, p + "/confirm", tap(card)).status_code == 410
    assert post(h, p + "/preview", b).status_code == 409
    assert len(f.calls) == 1
    name = f.calls[0]["name"]
    args = f.calls[0]["arguments"]
    assert (
        name == "create_event"
        and args["notificationLevel"] == "NONE"
        and not args["addGoogleMeetUrl"]
    )
    assert (
        args["useDefaultReminders"] is False
        and "attendees" not in args
        and "calendarId" not in args
    )
    if h["backend"] == "sqlite":
        check_dump(h)


def test_lost_write_reply_never_reissued_and_new_preview_expires_old(harness, tmp_path):
    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    assert permit(h, p, g).status_code == 200
    card = post(h, p + "/preview", b).json()
    second = post(h, p + "/preview", b | dict(operation_id=str(uuid4()))).json()
    assert post(h, p + "/confirm", tap(card)).status_code == 410
    assert not f.calls
    f.status = 503
    assert post(h, p + "/confirm", tap(second)).json()["state"] == "unknown"
    assert len(f.calls) == 1
    h["app"].state.temporary.clear()
    assert post(h, p + "/confirm", tap(second)).status_code == 410
    assert len(f.calls) == 1


def test_expired_revoked_or_changed_subject_blocks_write(harness, tmp_path):
    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    permit(h, p, g)
    card = post(h, p + "/preview", b).json()
    s.clock = lambda: CLOCK + 61000
    assert post(h, p + "/confirm", tap(card)).status_code == 410
    card = post(h, p + "/preview", b | dict(operation_id=str(uuid4()))).json()
    f.subject = "different"
    assert post(h, p + "/confirm", tap(card)).status_code in (409, 503)
    f.subject = "fixture-1"
    card = post(h, p + "/preview", b | dict(operation_id=str(uuid4()))).json()
    assert (
        permit(
            h, p, g | dict(operation_id=str(uuid4()), enabled=False, expected_revision=1)
        ).status_code
        == 200
    )
    assert post(h, p + "/confirm", tap(card)).status_code == 409
    assert not f.calls


def test_google_is_separate(harness, tmp_path):
    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    permit(h, p, g)
    card = post(h, p + "/preview", b).json()
    result = f.result
    f.result = challenge()
    form = post(h, p + "/confirm", tap(card)).json()
    assert form["state"] == "approval" and len(f.calls) == 1
    assert post(h, p + "/confirm", tap(card)).status_code == 409
    f.result = result
    req = dict(
        choice="allow_once",
        unlocked=True,
        foreground=True,
        challenge_id=form["challenge"]["challenge_id"],
    )
    url = p.removesuffix("/calendar") + "/turns/" + b["operation_id"] + "/answer"
    assert post(h, url, req).json()["state"] == "created"
    assert post(h, url, req).status_code == 410
    assert len(f.calls) == 2 and f.calls[0]["arguments"] == f.calls[1]["arguments"]


def test_windows_requires_current_unlocked_preview(harness, tmp_path):
    import pytest
    from test_desktop_voice import create

    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    assert permit(h, p, g).status_code == 200
    mod, pc, vault, calls = create(h)
    pc.card_time = lambda: CLOCK
    pc.scope = p.split("/")[3]
    pc.caps.update(connected_protocol="ada-connected-v1", calendar_creation=True)
    v = pc.event_preview(b["title"], b["start_local"], b["timezone"], 60)
    before = vault.raw
    with pytest.raises(mod.Refused):
        pc.create_event(v | dict(title="changed"))
    assert not f.calls
    assert pc.create_event(v)["state"] == "created"
    with pytest.raises(mod.Refused):
        pc.create_event(v)
    assert len(f.calls) == 1 and before == vault.raw and CANARY not in vault.raw


def test_spoken_yes_is_opt_in_scoped_and_single_use(harness, tmp_path):
    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    permit(h, p, g)
    card = post(h, p + "/preview", b).json()
    assert post(h, p + "/confirm", tap(card, method="spoken", response="yes")).status_code == 409
    assert not f.calls
    assert (
        permit(
            h, p, g | dict(voice=True, expected_revision=1, operation_id=str(uuid4()))
        ).status_code
        == 200
    )
    another = device(h)
    h["second"] = another
    card = post(h, p + "/preview", b | dict(operation_id=str(uuid4()), expected_revision=2)).json()
    words = tap(card, method="spoken", response="yes")
    assert post(h, p + "/confirm", words, "second").status_code == 410
    for change in (
        dict(response="yesterday"),
        dict(response="yes send it"),
        dict(unlocked=False),
        dict(foreground=False),
        dict(response=None),
    ):
        assert post(h, p + "/confirm", words | change).status_code in (409, 422)
    assert not f.calls
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda _: post(h, p + "/confirm", words).status_code, range(2)))
    assert sorted(codes)[0] == 200 and sorted(codes)[1] in (409, 410)
    assert len(f.calls) == 1 and post(h, p + "/confirm", tap(card)).status_code == 410


def test_spoken_windows_normalization():
    from test_desktop_voice import desktop

    accept = desktop().spoken_yes
    assert accept("Yes.") and accept(" YES ")
    assert not any(
        accept(text) for text in ("yes and send", "maybe", "yesterday", "yes?", "yes yes")
    )


def test_changed_or_unverifiable_effect_is_never_reported_as_created(harness, tmp_path):
    h = harness
    p, s, f, g, b = setup(h, tmp_path)
    permit(h, p, g)
    f.result["structuredContent"]["attendees"] = [{"self": False}]
    v = post(h, p + "/preview", b).json()
    assert post(h, p + "/confirm", tap(v)).json()["state"] == "unknown"
    assert len(f.calls) == 1


def test_other_subject_or_reader_role_is_not_authority_to_create(harness, tmp_path):
    h = harness
    path, s, f, a, b = connect(h, tmp_path)
    h["settings"].calendar_creation_enabled = True
    f.result["structuredContent"]["accessRole"] = "reader"
    assert post(h, path + "/calendar/read", b).status_code == 200
    f.scope = " ".join(grant_scopes("calendar_create"))
    f.subject = "another"
    key = enroll(s.accounts, h["a_id"], "calendar_create")
    g = a | dict(account_id=str(key), operation_id=str(uuid4()))
    assert permit(h, path + "/calendar", g).status_code == 409
    f.subject = "fixture-1"
    f.scope = " ".join(grant_scopes("calendar"))
    f.result["structuredContent"]["accessRole"] = "owner"
    assert post(h, path + "/calendar/read", b | dict(operation_id=str(uuid4()))).status_code == 200
    assert permit(h, path + "/calendar", g).status_code == 409
