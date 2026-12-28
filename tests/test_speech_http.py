"""Real scope/security middleware plus an in-memory fake ingress and worker."""

import base64
import hashlib
import secrets
import threading
from uuid import uuid4

import httpx
import pytest
from test_coach_http import loopback
from test_journal import grant
from test_private_history import private
from test_speech_contract import vectors

from ada.speech_native import FAST
from ada.speech_worker import supervise


def device(h, who="a"):
    h["settings"].device_enrollment_enabled = True
    data, _ = h["app"].state.security.enroll(h[who + "_id"], str(uuid4()), "Fixture", 1)
    return {"Authorization": "Bearer " + data["token"]}


def audio(h, *, activate=True):
    path = private(h).removesuffix("history") + "speech/"
    svc = h["app"].state.speech
    svc.history = h["app"].state.private_history.history
    h["settings"].speech_ingress_key = secrets.token_hex(32)
    h["settings"].speech_python = "fixture"
    h["settings"].speech_models = "fixture"
    h["settings"].laptop_speech_enabled = True
    headers = device(h) | {"X-ADA-Speech-Ingress": h["settings"].speech_ingress_key}
    svc.decode = lambda audio, terms, stop: "Synthetic answer"
    if activate:
        assert h["client"].put(path + "access", headers=headers, json=grant()).status_code == 200
    return path, headers, svc


def call(h, path, headers, name, **kw):
    return h["client"].post(path + name, json=vectors[name] | kw, headers=headers)


def test_transport_grant_revocation_and_replay(harness):
    h = harness
    path, a, s = audio(h, activate=False)

    def start(headers=a, **kw):
        return call(h, path, headers, "start", **kw).status_code

    assert start({}) == 401
    assert start(device(h)) == 403
    assert start() == 409
    assert h["client"].put(path + "access", headers=a, json=grant()).status_code == 200
    assert start(epoch=2) == 410
    assert start(a | device(h, "b")) == 404
    assert start() == 200
    assert start(stream_id=str(uuid4())) == 409
    assert start() == 200
    for headers, changes in [(a | device(h), {}), (a, dict(device_id=str(uuid4())))]:
        assert call(h, path, headers, "chunk", **changes).status_code == 404
    assert call(h, path, a, "chunk").status_code == 200
    held = s.current.data
    assert any(held)
    assert h["client"].put(path + "access", headers=a, json=grant(False, 1)).status_code == 200
    assert not any(held)
    assert call(h, path, a, "finish").status_code == 409
    assert h["client"].put(path + "access", headers=a, json=grant(True, 2)).status_code == 200
    assert start() == 410
    h["settings"].laptop_speech_enabled = False
    assert start(stream_id=str(uuid4())) == 409


def test_duplicate_gap_idle_timeout_and_real_loopback(harness, caplog):
    h = harness
    path, a, s = audio(h)
    now = [100.0]
    s.monotonic = lambda: now[0]
    with loopback(h["app"]) as url, httpx.Client(base_url=url, trust_env=False) as client:
        h = h | {"client": client}
        for i in range(10):
            key = str(uuid4())
            assert call(h, path, a, "start", stream_id=key).status_code == 200
            assert call(h, path, a, "chunk", stream_id=key).status_code == 200
            held = s.current.data
            if i % 2:
                now[0] += 11
                s.sweep()
                assert call(h, path, a, "finish", stream_id=key).status_code == 410
            else:
                assert call(h, path, a, "cancel", stream_id=key).status_code == 200
            assert not any(held)
        assert call(h, path, a, "start").status_code == 200
        assert call(h, path, a, "chunk", sequence=1).status_code == 409
        assert call(h, path, a, "chunk", sha256="a" * 64).status_code == 422
        for _ in range(2):
            assert call(h, path, a, "chunk").json()["next_sequence"] == 1
        other = bytes(32)
        assert (
            call(
                h,
                path,
                a,
                "chunk",
                pcm=base64.b64encode(other).decode(),
                sha256=hashlib.sha256(other).hexdigest(),
            ).status_code
            == 409
        )
        assert call(h, path, a, "chunk", sequence=1).status_code == 409
        assert call(h, path, a, "finish", count=2).status_code == 409
        data = s.current.data
        result = call(h, path, a, "finish").json()
        assert result == vectors["result"] | dict(
            text="Synthetic answer",
            transcript_id=result["transcript_id"],
            artifact_sha256=FAST["model.bin"],
        )
        assert not any(data) and s.current is None
        assert call(h, path, a, "finish").status_code == 410
    assert vectors["chunk"]["pcm"] not in caplog.text and result["text"] not in caplog.text
    assert not h["provider"].calls


def test_cancel_inference_and_worker_death(harness):
    h = harness
    path, a, s = audio(h)
    inside = threading.Event()

    def decode(raw, terms, stop):
        inside.set()
        stop.wait(4)
        return "Never return"

    s.decode = decode
    for kill in (False, True):
        key = str(uuid4())

        def go(action):
            return call(h, path, a, action, stream_id=key)

        assert go("start").status_code == 200 and go("chunk").status_code == 200
        held = s.current.data
        if kill:
            s.decode = lambda *_: 1 / 0
            assert go("finish").status_code == 503
        else:
            result = []
            thread = threading.Thread(target=lambda: result.append(go("finish")))
            thread.start()
            assert inside.wait(3)
            assert go("cancel").status_code == 200
            thread.join(6)
            assert result[0].status_code == 410
        assert not any(held) and s.current is None


@pytest.mark.parametrize(
    "program",
    [
        "raise RuntimeError('hidden')",
        "import time; time.sleep(5)",
        "print('bad')",
        "print('x'*70000)",
    ],
)
def test_process_fails_closed(program):
    import sys

    with pytest.raises(RuntimeError):
        supervise(
            [sys.executable, "-I", "-c", program],
            bytearray(64),
            threading.Event(),
            timeout=0.5,
            limit=100,
        )


def test_shutdown_and_unrelated_device_cannot_continue(harness):
    h = harness
    path, a, s = audio(h)
    key = a["Authorization"].split()[1]
    principal = h["app"].state.security.authenticate(key)
    assert call(h, path, a, "start").status_code == 200
    assert call(h, path, a, "chunk").status_code == 200
    held = s.current.data
    h["app"].state.security.revoke(principal.owner, principal.credential_id)
    assert call(h, path, a, "finish").status_code == 401
    assert call(h, path, a | device(h), "finish").status_code == 404
    s.close()
    assert not any(held)
    assert call(h, path, a | device(h), "finish").status_code == 410


def test_clock_and_full_frames(harness):
    path, a, s = audio(harness)
    instant = [0]
    s.monotonic = lambda: instant[0]
    assert call(harness, path, a, "start").status_code == 200
    data = b"\x07" * 8000

    def add(i):
        return call(
            harness,
            path,
            a,
            "chunk",
            sequence=i,
            pcm=base64.b64encode(data).decode(),
            sha256=hashlib.sha256(data).hexdigest(),
        )

    assert add(0).status_code == 200 and add(1).status_code == 200
    held = s.current.data
    instant[0] = 370
    assert add(2).status_code == 410 and not any(held)
