"""A synthetic subprocess and two authenticated clients, no actual sound device."""

import base64
import hashlib
import os
from uuid import uuid4

import pytest
from test_features import change, put, read, setup
from test_laptop_voice import heard, make, ready, refused, wait  # noqa: F401

GOOD = dict(
    ac_power=True,
    memory_available_bytes=8 * 2**30,
    gpu_memory_used_mib=1000,
    gpu_memory_total_mib=8000,
)


def test_yield_after_both_clients_and_recover(make):  # noqa: F811
    voice = ready(make(retry=0))
    clock = [100.0]
    p = voice.pressure
    p.clock = lambda: clock[0]
    p.measured = 2600
    p.enabled = True
    voice.observe(GOOD)
    talk = voice.speak("owner", "hello", client="phone")
    for n in range(2):
        clock[0] += 15
        voice.observe(GOOD | {"memory_available_bytes": 500 * 2**20})
        assert voice.state() == "ready"
        if n == 0:
            assert not p.held()
    assert p.held()
    assert (
        refused(lambda: voice.speak("owner", "next", client="desktop")) == "laptop_voice_not_ready"
    )
    assert len(heard(voice, talk)) == 3 * 960
    wait(lambda: voice.state() == "off")
    assert voice.prepare() == "off"
    for n in range(22):
        clock[0] += 15
        voice.observe(GOOD | {"gpu_memory_used_mib": 5000})
    assert voice.prepare() == "off"
    for n in range(3):
        clock[0] += 15
        voice.observe(GOOD)
    ready(voice)
    assert heard(voice, voice.speak("owner", "desktop", client="desktop"))
    for _ in range(2):
        clock[0] += 15
        voice.observe(GOOD | {"gpu_memory_used_mib": 7600})
    assert p.until - clock[0] == 600
    assert voice.state() == "off"


def test_absent_sensor_expired_hint_battery_and_off(make):  # noqa: F811
    voice = ready(make(retry=0))
    p = voice.pressure
    now = [20.0]
    p.clock = lambda: now[0]
    p.enabled = True
    p.last_use = now[0]
    for _ in range(3):
        now[0] += 15
        voice.observe({})
    assert voice.state() == "ready"
    p.hint_until = now[0] + 10
    now[0] += 16
    voice.observe(GOOD)
    assert not p.held()
    voice.observe(GOOD | {"ac_power": False})
    assert voice.state() == "ready"
    assert voice.state() == "ready"
    now[0] += 1801
    voice.observe(GOOD | {"ac_power": False})
    assert voice.state() == "off"
    voice.close()
    assert voice.prepare() == "off"


def test_first_reading_and_full_screen(make):  # noqa: F811
    voice = make()
    p = voice.pressure
    p.enabled = True
    assert voice.prepare() == "off"
    voice.observe(GOOD)
    ready(voice)
    p.hint_until = p.clock() + 40
    voice.observe(GOOD)
    assert voice.state() == "off"


@pytest.mark.skipif(os.name != "nt", reason="Windows user-bound proof")
def test_device_and_owner_bound_busy(harness):
    from ada.host_security import _crypt
    from ada.voice_pressure import PURPOSE

    h = harness
    s = setup(h, "step_aside")
    client = h["client"]
    prefix = "/v1/laptop-voice/"

    def lease(status=200, who="a"):
        r = client.post(prefix + "local-proof", headers=h.get(who, {}), json={"scope_id": s})
        assert r.status_code == status, r.text
        return r.json()

    put(h, change(h, s, "step_aside", False))
    lease(404)
    lease(401, None)
    lease(404, "b")
    put(h, change(h, s, "step_aside"))
    st = read(h, s)

    def packet():
        link = lease()
        secret = _crypt(base64.b64decode(link["box"]), decrypt=True, purpose=PURPOSE)
        return dict(
            scope_id=s,
            epoch=st["epoch"],
            expected_revision=st["revision"],
            operation_id=str(uuid4()),
            challenge=link["challenge"],
            proof=hashlib.sha256(secret).hexdigest(),
            action="hour",
            policy_revision=0,
        )

    def write(op, code=200, who="a"):
        r = client.put(prefix + "resources", headers=h.get(who, {}), json=op)
        assert r.status_code == code, r.text
        return r.json()

    write(packet() | {"proof": "0" * 64}, 403)
    assert (
        client.post(prefix + "resources/sample", headers=h["a"], json=packet()).status_code == 422
    )
    sample = packet() | {"action": "check", "full_screen": True, "other_gpu": 55}
    assert (
        client.post(prefix + "resources/sample", headers=h["a"], json=sample).json()["reason"]
        == "full_screen"
    )
    write(packet() | {"trigger": "phone"}, 422)
    write(packet() | {"expected_revision": 0}, 409)
    write(packet(), 404, "b")
    a = packet()
    data = write(a)
    assert data["manual"] == "hour" and data["expires"] and data["policy_revision"] == 1
    write(a, 403)
    retry = packet() | {"operation_id": a["operation_id"]}
    assert write(retry)["policy_revision"] == 1
    write(packet(), 409)
    assert write(packet() | {"action": "release", "policy_revision": 1})["manual"] == "none"
    pending = packet()
    ref = h["app"].state.laptop_voice.pressure
    assert not ref.manual
    put(h, change(h, s, "step_aside", False))
    write(pending, 404)


def test_lapse_without_unload_and_counter_separation():
    from ada.voice_pressure import Pressure

    p = Pressure()
    p.enabled = True
    tick = [0.0]
    p.clock = lambda: tick[0]
    p.hint_until = 40
    p.observe(GOOD)
    assert p.held()
    tick[0] = 41
    p.observe(GOOD)
    assert p.can_load()
    tick[0] += 15
    low = GOOD | {"memory_available_bytes": 10}
    p.observe(low)
    p.observe(low, False)
    p.observe(low)
    assert not p.held() and not p.can_load()
    for i in range(5):
        tick[0] += 15
        p.observe(low if i % 2 else GOOD)
        assert not p.held()
    for _ in range(10):
        p.released()
    assert p.until == tick[0] + 7200
    tick[0] += 86401
    p.released()
    assert p.until == tick[0] + 300
