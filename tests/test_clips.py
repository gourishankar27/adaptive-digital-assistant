import base64
import hashlib

from sqlalchemy import select
from test_history import TestVault
from test_modes import NOON, choose
from test_personal import enable, personal, request

from ada.history import History
from ada.history_models import HistoryRecord
from ada.models import User
from ada.operations import deletion_ledger


def prepare(h):
    p, a, s = personal(h)
    h["settings"].future_clips = True
    h["settings"].outreach_enabled = True
    o = h["app"].state.outreach
    o.history = s.history
    o.clock = s.clock = lambda: NOON
    enable(h, p, a, "clips").raise_for_status()
    h["client"].put(p + "outreach/mode", headers=a, json=choose()).raise_for_status()
    return p, a, s, o


def clip(**kw):
    raw = b"\x00\x12\x00\xf0" * 16000
    return (
        request(
            action="save",
            foreground=True,
            unlocked=True,
            alone=True,
            os_checked=True,
            safe_route=True,
            pcm=base64.b64encode(raw).decode(),
            digest=hashlib.sha256(raw).hexdigest(),
            due_at=NOON + 60000,
        )
        | kw
    )


def act(item, action, **kw):
    return (
        request(
            action=action,
            foreground=True,
            unlocked=True,
            alone=True,
            safe_route=True,
            os_checked=True,
            record_id=item["record_id"],
            revision=item["revision"],
        )
        | kw
    )


def test_play_only_once_after_tap_never_in_an_invitation(harness, caplog):
    h = harness
    p, a, s, o = prepare(h)

    def send(b, headers=a):
        return h["client"].post(p + "speech/personal/clips", headers=headers, json=b)

    def inbox():
        return h["client"].get(p + "outreach/inbox", headers=a).json()["items"]

    b = clip()
    assert send(b, {}).status_code == 401
    assert send(b, h["b"]).status_code == 403
    for extra in (
        dict(due_at=NOON),
        dict(digest="0" * 64),
        dict(pcm="abc"),
        dict(unlocked=False),
        dict(alone=False),
    ):
        assert send(b | extra).status_code == 422
    bad = b"\xff\x7f" * 32000
    assert (
        send(
            clip(pcm=base64.b64encode(bad).decode(), digest=hashlib.sha256(bad).hexdigest())
        ).status_code
        == 422
    )
    result = send(b).json()
    item = result["items"][0]
    assert not result.get("pcm") and send(b).status_code == 409
    assert not inbox()
    for key in ("os_checked", "alone", "safe_route", "foreground", "unlocked"):
        assert send(act(item, "play", **{key: False})).status_code == 422
    h["settings"].speaker_check = True
    assert send(act(item, "play")).status_code == 409
    h["settings"].speaker_check = False
    play = act(item, "play")
    assert send(play).json()["pcm"] == b["pcm"]
    assert send(play).status_code == 409
    s.clock = o.clock = lambda: NOON + 60000
    assert len(inbox()) == 1 and inbox()[0]["topic"] == "future"
    assert item["record_id"] not in str(inbox()) and b["pcm"][:80] not in caplog.text
    assert not send(act(item, "erase")).json()["items"]
    assert not inbox()


def test_clip_erasure_precedes_trigger_and_older_backup(harness):
    h = harness
    p, a, s, o = prepare(h)
    url = p + "speech/personal/clips"
    item = h["client"].post(url, headers=a, json=clip()).json()["items"][0]
    owner = h["a_id"]
    rid = item["record_id"]
    with h["sessions"].begin() as db:
        user = db.get(User, owner)
        row = db.get(HistoryRecord, (owner, rid))
        assert row.kind == "future_clip" and clip()["pcm"][:64].encode() not in row.sealed
        keys = s.history.export_keys(db.connection(), "temporary synthetic fixture")
        nested = db.begin_nested()
        s.remove(db, user, [row])
        floor = deletion_ledger(db.connection())
        nested.rollback()
    new = History(TestVault())
    with h["sessions"].begin() as db:
        new.recover(db.connection(), keys, "temporary synthetic fixture", floor)
    with h["sessions"].begin() as db:
        assert db.get(HistoryRecord, (owner, rid)) is None
        assert not db.scalar(select(HistoryRecord).filter_by(kind="future_clip"))
