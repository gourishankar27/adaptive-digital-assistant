import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

from test_speech_http import device
from test_work import setup

PIXELS = bytes([15, 40, 200]) * 1200


def prepare(h):
    cid, scope = setup(h)
    p = f"/v1/scopes/{scope}/vision/"
    s = h["app"].state.frames
    headers = device(h)
    opening = dict(
        device_id=str(uuid4()),
        expected_epoch=0,
        source="camera",
        media_type="application/vnd.ada.rgb8",
        width=40,
        height=30,
        sha256=hashlib.sha256(PIXELS).hexdigest(),
        foreground=True,
        unlocked=True,
        reviewed=True,
    )

    def send(route, body, auth=headers):
        return h["client"].post(p + route, headers=auth, json=body)

    return send, opening, s


def data(b, r):
    return dict(
        capture_id=r.json()["capture_id"],
        device_id=b["device_id"],
        foreground=True,
        unlocked=True,
        question="Synthetic question 78",
        rgb=base64.b64encode(PIXELS).decode(),
    )


def test_frame_is_consumed_once_and_not_stored(harness, caplog):
    h = harness
    send, b, s = prepare(h)
    assert send("open", b).status_code == 409
    h["settings"].one_shot = True
    assert send("open", b, {}).status_code == 401
    assert send("open", b, h["a"]).status_code == 403
    assert send("open", b, device(h, "b")).status_code == 404
    assert send("open", b | dict(expected_epoch=2)).status_code == 410
    for extra in [
        dict(width=321),
        dict(width=300, height=300),
        dict(reviewed=False),
        dict(unlocked=False),
        dict(path="hidden"),
    ]:
        assert send("open", b | extra).status_code == 422
    d = data(b, send("open", b))
    assert send("open", b).status_code == 409
    assert send("frame", d, device(h)).status_code == 404
    assert send("frame", d | dict(device_id=str(uuid4()))).status_code == 404
    r = send("frame", d)
    assert r.status_code == 200 and r.json()["basis"] == "pixels" and r.json()["uncertain"]
    assert "blue" in r.json()["answer"]
    assert send("frame", d).status_code in (404, 410) and s.current is None
    assert d["question"] not in caplog.text and d["rgb"][:70] not in caplog.text
    if h["backend"] == "sqlite":
        with h["sessions"].begin() as db:
            for line in db.connection().connection.driver_connection.iterdump():
                assert d["question"] not in line and d["rgb"][:70] not in line


def test_invalid_digest_expiration_and_provider_failure(harness):
    h = harness
    send, b, s = prepare(h)
    h["settings"].one_shot = True
    for extra in [
        dict(rgb="garbage"),
        dict(rgb=base64.b64encode(bytes(len(PIXELS))).decode()),
        dict(foreground=False),
    ]:
        d = data(b, send("open", b))
        assert send("frame", d | extra).status_code == 422
        assert s.current is None
    t = [10.0]
    s.monotonic = lambda: t[0]
    d = data(b, send("open", b))
    t[0] += 31
    assert send("frame", d).status_code in (404, 410)

    def crash(*args):
        raise RuntimeError("private")

    s.inspect = crash
    d = data(b, send("open", b))
    assert send("frame", d).status_code == 503 and s.current is None


def test_cancel_during_processing_and_exclude_actions(harness):
    h = harness
    send, b, s = prepare(h)
    h["settings"].one_shot = True
    d = data(b, send("open", b))
    ready = Event()
    held = []

    def slow(pixels, meta, q, stop):
        held.append(pixels)
        ready.set()
        stop.wait(5)
        return "untrusted"

    s.inspect = slow
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(send, "frame", d)
        assert ready.wait(4)
        assert send("frame", d).status_code == 409
        assert send("cancel", {k: d[k] for k in ("capture_id", "device_id")}).status_code == 200
        assert pending.result().status_code == 410 and not any(held[0])
    s.inspect = lambda *args: {"tool_calls": [{"name": "send"}]}
    assert send("frame", data(b, send("open", b))).status_code == 503 and not s.current
