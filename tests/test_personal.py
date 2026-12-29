"""Invented voices, interactive devices and sealed records only."""

from uuid import uuid4

from test_event_creation import permit, post, tap
from test_event_creation import setup as creation
from test_journal import grant
from test_speech_http import audio, device


def personal(h):
    path, a, s = audio(h, activate=False)
    p = path.removesuffix("speech/")
    svc = h["app"].state.personal
    svc.history = s.history
    return p, a, svc


def enable(h, p, a, source, **kw):
    return h["client"].put(p + "personal/" + source + "/access", headers=a, json=grant(**kw))


def request(**kw):
    return (
        dict(
            operation_id=str(uuid4()),
            expected_epoch=0,
            expected_revision=1,
            expected_sequence=0,
            review="confirm",
        )
        | kw
    )


def voice(n=0, **kw):
    return (
        request(
            action="enroll",
            record_id=None,
            revision=0,
            model="bands-v1",
            sample=[200 + n, 140, 90, 70, 60, 60, 60, 50, 50, 50, 40, 40, 30, 25, 20, 15 - n],
            route="builtin",
            clean=True,
            os_checked=True,
            elapsed_ms=2000,
            foreground=True,
            unlocked=True,
            private=True,
            live=True,
        )
        | kw
    )


def test_speaker_requires_consent_device_review_and_reset(harness, caplog):
    h = harness
    p, a, s = personal(h)
    http = h["client"]
    url = p + "speech/personal/speaker"

    def send(b, who=a):
        return http.post(url, json=b, headers=who)

    assert enable(h, p, a, "speaker").status_code == 409
    h["settings"].speaker_check = True
    assert send(voice(), {}).status_code == 401
    assert send(voice(), device(h)).status_code == 403
    assert send(voice(), a | device(h, "b")).status_code == 404
    assert send(voice()).status_code == 409
    enable(h, p, a, "speaker").raise_for_status()
    for k in ("unlocked", "foreground", "os_checked", "clean", "private", "live"):
        assert send(voice(**{k: False})).status_code == 422
    assert send(voice(sample=[0] * 16)).status_code == 422
    assert send(voice(expected_epoch=2)).status_code == 410
    first = voice()
    r = send(first)
    assert r.status_code == 200 and not r.json()["private_audio"]
    ident = r.json()["record_id"]
    assert send(first).status_code == 409
    assert send(voice(record_id=ident, revision=1)).status_code == 409
    for n in [1, 2]:
        nxt = send(voice(n, record_id=ident, revision=n))
        assert nxt.json()["samples"] == n + 1
    assert send(voice(4, action="compare", record_id=ident, revision=3)).status_code == 409
    second = a | device(h)
    assert send(voice(3, record_id=ident, revision=3), second).json()["sessions"] == 2
    b = voice(4, action="compare", record_id=ident, revision=4)
    assert send(b | dict(route="wired")).status_code == 409
    assert send(b | dict(sample=list(reversed(b["sample"])))).json()["similar"] is False
    replay = send(b).json()
    assert replay["similar"] and replay["replay_risk"] and not replay["private_audio"]
    assert send(b | dict(sample=first["sample"])).json()["similar"] is False
    assert "bands-v1" not in caplog.text
    assert enable(h, p, a, "speaker", enabled=False, revision=1).status_code == 200
    assert send(b).status_code == 409
    assert enable(h, p, a, "speaker", revision=2).status_code == 200
    reset = request(
        action="erase",
        record_id=ident,
        revision=4,
        expected_revision=3,
        unlocked=True,
        foreground=True,
        os_checked=True,
    )
    assert send(reset).json()["samples"] == 0
    assert send(first).status_code == 409
    assert send(voice(expected_revision=3, expected_sequence=1)).status_code == 409
    # Deleting the template erases all five binding receipts as well.
    seq = http.get(p + "personal/speaker/access", headers=a).json()["sequence"]
    assert seq == 6
    assert send(voice(expected_revision=3, expected_sequence=seq)).status_code == 200


def test_replay_unsafe_profile_requires_calendar_tap(harness, tmp_path):
    h = harness
    path, s, f, g, b = creation(h, tmp_path)
    permit(h, path, g | dict(voice=True)).raise_for_status()
    h["settings"].speaker_check = True
    card = post(h, path + "/preview", b).json()
    assert post(h, path + "/confirm", tap(card, method="spoken", response="yes")).status_code == 409
    assert not f.calls
    assert post(h, path + "/confirm", tap(card)).json()["state"] == "created"
