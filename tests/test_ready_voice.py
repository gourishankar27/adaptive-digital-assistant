"""One isolated HTTP worker, no device I/O and no real speech model."""

import concurrent.futures
import statistics
import time

from test_features import change, put, setup
from test_laptop_voice import frames, heard, make, ready, speaking, wait  # noqa: F401


def test_preparation_is_single_flight_and_cannot_keep_running(make):  # noqa: F811
    v = make(idle=0.4, retry=0)
    with concurrent.futures.ThreadPoolExecutor(10) as pool:
        assert set(pool.map(lambda _: v.prepare(), range(10))) <= {"starting", "ready"}
    ready(v)
    assert v.generation == 1 and v.prepared_at is not None and v.last_speech is None
    for _ in range(40):
        time.sleep(0.025)
        if v.state() == "off":
            break
        v.prepare()
    assert v.state() == "off" and v.generation == 1
    ready(v)
    assert v.generation == 2 and v.last_speech is None
    assert heard(v, v.speak("alice", "short"))
    assert v.last_speech >= v.prepared_at
    time.sleep(0.18)
    assert v.state() == "ready"


def test_timing_no_speakers(make):  # noqa: F811
    cold, warm = [], []
    for _ in range(20):
        v = make()
        start = time.perf_counter()
        ready(v)
        for bucket in (cold, warm):
            if bucket is warm:
                start = time.perf_counter()
            talk = v.speak("alice", "short")
            assert v.next(talk)
            bucket.append(round(1000 * (time.perf_counter() - start), 2))
            assert heard(v, talk)
        v.close()
    for name, bucket in (("cold", cold), ("warm", warm)):
        print(
            f"SYNTHETIC {name} first frame n=20 p50={statistics.median(bucket):.2f} p95={sorted(bucket)[18]:.2f} ms"
        )


def authorize(h):
    sid = setup(h, "voice_ready")
    put(h, change(h, sid, "voice_ready"))
    return sid


def test_other_client_waits_only_while_authenticated(speaking, harness):  # noqa: F811
    c, v, _ = speaking
    sid = authorize(harness)
    other = v.speak("other", "hello", client="phone")
    path = "laptop-voice/speech"
    worker = v._process
    with concurrent.futures.ThreadPoolExecutor() as pool:
        pending = pool.submit(c.post, path, json={"text": "short"})
        wait(lambda: v.waiters == 1 or pending.done())
        assert not pending.done()
        assert heard(v, other)
        assert frames(pending.result(timeout=3).content)[-1] == (b"E", b"")
        assert v.waiters == 0 and v._process is worker
        other = v.speak("other", "hello", client="phone")
        pending = pool.submit(c.post, path, json={"text": "short"})
        wait(lambda: v.waiters == 1)
        put(harness, change(harness, sid, "voice_ready", False))
        assert heard(v, other)
        assert pending.result(timeout=3).status_code in (403, 404, 409, 503)
        assert v._current is None and v.waiters == 0


def test_deadline_keeps_active_audio(speaking, harness):  # noqa: F811
    c, v, _ = speaking
    authorize(harness)
    other = v.speak("other", "short", client="phone")
    start = time.monotonic()
    reply = c.post("laptop-voice/speech", json={"text": "short"})
    assert reply.status_code == 503 and reply.json()["detail"] == "laptop_voice_busy"
    assert 1.8 <= time.monotonic() - start < 3.4
    assert heard(v, other) and v.waiters == 0


def test_abandoned_queue_never_runs(speaking, harness):  # noqa: F811
    import httpx
    import pytest

    c, v, _ = speaking
    authorize(harness)
    phone = v.speak("other", "short", client="phone")
    with pytest.raises(httpx.ReadTimeout):
        c.post("laptop-voice/speech", json={"text": "die"}, timeout=0.5)
    wait(lambda: v.waiters == 0, 2)
    assert heard(v, phone)
    assert v._current is None and v.state() == "ready"
    assert frames(c.post("laptop-voice/speech", json={"text": "short"}).content)[-1] == (b"E", b"")
