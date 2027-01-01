"""The phone's voice from the laptop, with a small stand-in for Breeze's container."""

import contextlib
import socket
import sys
import threading
import time

import httpx
import pytest
import uvicorn

from ada.errors import ServiceError
from ada.laptop_voice import NEEDED, PROTOCOL, LaptopVoice

# Speaks the same frames as ops/speech-runtime/breeze_voice.py. The words choose what happens.
STAND_IN = """
import json, queue, struct, sys, threading, time
orders, stop = queue.Queue(), threading.Event()
def send(kind, data=b""):
    sys.stdout.buffer.write(struct.pack("<cI", kind, len(data)) + data); sys.stdout.buffer.flush()
def read():
    for line in sys.stdin:
        order = json.loads(line)
        if order.get("stop"): stop.set()
        else: orders.put(order["say"])
    orders.put(None)
threading.Thread(target=read, daemon=True).start()
if "slow" in sys.argv: time.sleep(60)
send(b"R", b"24000")
while (text := orders.get()) is not None:
    if text == "break": send(b"X"); continue
    if text == "die": sys.exit(1)
    if text == "hang": time.sleep(60)
    for n in range(500 if text == "long" else 3):
        if stop.is_set(): break
        send(b"A", bytes([n % 256]) * 960)
        if text == "long": time.sleep(0.02)
    send(b"E"); stop.clear()
"""


@pytest.fixture
def make(tmp_path):
    for part in NEEDED:
        (tmp_path / part).parent.mkdir(exist_ok=True)
        (tmp_path / part).touch()
    script, made = tmp_path / "stand_in.py", []
    script.write_text(STAND_IN)

    def build(*words, **limits):
        voice = LaptopVoice(tmp_path, command=[sys.executable, str(script), *words], **limits)
        made.append(voice)
        return voice

    yield build
    for voice in made:
        voice.close()


def wait(check, seconds=10):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "nothing happened"
        time.sleep(0.02)


def ready(voice):
    voice.prepare()
    wait(lambda: voice.state() == "ready")
    return voice


def heard(voice, talk):
    return b"".join(iter(lambda: voice.next(talk), None))


def refused(action):
    with pytest.raises(ServiceError) as error:
        action()
    return error.value.code


def test_it_speaks_in_order_and_stays_ready(make):
    voice = ready(make())
    for _ in range(2):
        assert heard(voice, voice.speak("a", "hello")) == b"\0" * 960 + b"\1" * 960 + b"\2" * 960
    assert voice.state() == "ready"


def test_the_first_request_starts_it_and_does_not_wait(make):
    voice = make()
    assert voice.state() == "off"
    assert refused(lambda: voice.speak("a", "hello")) == "laptop_voice_not_ready"
    wait(lambda: voice.state() == "ready")


def test_an_owners_new_words_replace_the_old_ones(make):
    voice = ready(make())
    old = voice.speak("a", "long")
    voice.next(old)
    new = voice.speak("a", "hello")
    assert refused(lambda: heard(voice, old)) == "laptop_voice_stopped"
    assert len(heard(voice, new)) == 3 * 960


def test_another_owner_cannot_interrupt_or_hear_it(make):
    voice = ready(make())
    talk = voice.speak("a", "long")
    assert refused(lambda: voice.speak("b", "hello")) == "laptop_voice_busy"
    voice.stop(talk)
    assert len(heard(voice, voice.speak("b", "hello"))) == 3 * 960


@pytest.mark.parametrize("words", ["break", "die", "hang"])
def test_a_failure_is_told_and_the_next_words_work(make, words):
    voice = ready(make(hang=1, retry=0))
    assert refused(lambda: heard(voice, voice.speak("a", words))) == "laptop_voice_stopped"
    assert len(heard(ready(voice), voice.speak("a", "hello"))) == 3 * 960


def test_it_ends_when_unused_too_slow_or_closed(make):
    voice = make(idle=0.5)
    voice.prepare()
    process = voice._process
    wait(lambda: voice.state() == "off" and process.poll() is not None)
    slow = make("slow", loading=0.5)
    slow.prepare()
    process = slow._process
    wait(lambda: slow.state() == "off" and process.poll() is not None)
    assert slow.prepare() == "off"  # It does not try again at once.
    closed = ready(make())
    process = closed._process
    closed.close()
    wait(lambda: process.poll() is not None)
    assert closed.prepare() == "off"


def test_the_container_has_no_network_and_cannot_change_the_models(tmp_path):
    command = LaptopVoice(tmp_path).command("name")
    assert {"--network=none", "--log-driver=none", "--pull=never", "--cap-drop=ALL"} < set(command)
    assert f"{tmp_path.resolve()}:/breeze:ro" in command


def test_it_is_private_and_off_by_default(harness):
    c, a = harness["client"], harness["a"]
    paths = [("/v1/laptop-voice/prepare", None), ("/v1/laptop-voice/speech", {"text": "hello"})]
    for path, body in paths:
        assert c.post(path, json=body).status_code == 401
        reply = c.post(path, json=body, headers=a)
        assert (reply.status_code, reply.json()) == (503, {"detail": "laptop_voice_unavailable"})
    assert c.get("/v1/capabilities", headers=a).json()["laptop_voice"] == "disabled"


@contextlib.contextmanager
def real_server(app):
    with socket.socket() as place:
        place.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", lifespan="off"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [place]}, daemon=True)
        thread.start()
        wait(lambda: server.started)
        try:
            yield f"http://127.0.0.1:{place.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(10)


def frames(body):
    result = []
    while body:
        end = 5 + int.from_bytes(body[1:5], "little")
        result.append((body[:1], body[5:end]))
        body = body[end:]
    return result


@pytest.fixture
def speaking(harness, make):
    """A real server, because the test client does not hang up like a phone does."""
    voice, stand_in = harness["app"].state.laptop_voice, make()
    voice.folder, voice._command = stand_in.folder, stand_in._command
    voice.hang, voice.retry = 1, 0
    ready(voice)
    with real_server(harness["app"]) as url:
        with httpx.Client(headers=harness["a"], base_url=url + "/v1/") as c:
            yield c, voice, harness["app"].state.security
    voice.close()


def test_the_phone_gets_whole_sound_and_only_for_proper_words(speaking):
    c, voice, _ = speaking
    assert c.get("capabilities").json()["laptop_voice"] == PROTOCOL
    assert c.post("laptop-voice/prepare").json() == {"version": PROTOCOL, "state": "ready"}
    for body in ({"text": " "}, {"text": "x" * 12001}, {"text": "a\0b"}, {}):
        assert c.post("laptop-voice/speech", json=body).status_code == 422
    reply = c.post("laptop-voice/speech", json={"text": "hello"})
    assert reply.headers["cache-control"] == "no-store"
    assert frames(reply.content) == [(b"A", bytes([n]) * 960) for n in range(3)] + [(b"E", b"")]
    assert frames(c.post("laptop-voice/speech", json={"text": "break"}).content) == []


def test_sound_arrives_while_it_is_made_and_hanging_up_stops_it(speaking):
    c, voice, _ = speaking
    begin = time.monotonic()
    with c.stream("POST", "laptop-voice/speech", json={"text": "long"}) as reply:
        next(reply.iter_raw())
        assert time.monotonic() - begin < 3  # All of it takes 10 seconds.
    wait(lambda: not voice._talks, 3)
    assert voice.state() == "ready"


def test_a_lost_sign_in_ends_the_sound(speaking, monkeypatch):
    c, voice, security = speaking
    with c.stream("POST", "laptop-voice/speech", json={"text": "long"}) as reply:
        monkeypatch.setattr(security, "current", lambda *a, **k: False)
        kinds = [kind for kind, _ in frames(reply.read())]
    assert kinds and b"E" not in kinds and len(kinds) < 400
