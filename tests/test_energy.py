from concurrent.futures import ThreadPoolExecutor

from test_personal import enable, personal, request

DAY = 86400000


def checkins(h):
    p, a, s = personal(h)
    h["settings"].energy_checkins = True
    s.clock = lambda: 1798243200000
    return p, a, s


def tone(**kw):
    return request(
        action="add",
        signal=dict(
            route="builtin",
            rate=35,
            pause=24,
            pitch=180,
            energy=2000,
            clean=True,
            live=True,
            well=True,
            stable=True,
            alone=True,
            foreground=True,
            unlocked=True,
        )
        | kw,
    )


def test_tone_requires_separate_access_quality_and_a_baseline(harness):
    h = harness
    p, a, s = checkins(h)

    def send(body):
        return h["client"].post(p + "speech/personal/tone", json=body, headers=a)

    enable(h, p, a, "energy").raise_for_status()
    assert send(tone()).status_code == 409
    h["settings"].voice_mood = True
    assert send(tone()).status_code == 409
    enable(h, p, a, "tone").raise_for_status()
    for name in ("live", "alone", "well", "stable", "clean", "foreground", "unlocked"):
        assert send(tone(**{name: False})).status_code == 422
    for i in range(4):
        s.clock = lambda i=i: 1798243200000 + i * DAY
        res = send(tone()).json()
        assert not res["items"][0]["level"]
    s.clock = lambda: 1798243200000 + 5 * DAY
    assert not send(tone(route="wired", energy=500, rate=18)).json()["items"][0]["level"]
    s.clock = lambda: 1798243200000 + 6 * DAY
    data = send(tone(energy=600, pitch=100, rate=18, pause=48)).json()
    first = data["items"][0]
    assert first["level"] == "low" and first["confidence"] == "low" and data["low"] == 1
    assert "pitch" not in str(data)
    b = request(
        action="correct", record_id=first["record_id"], revision=1, level="high", style="direct"
    )
    updated = send(b).json()
    assert updated["high"] == 1 and updated["low"] == 0 and updated["reply"] != data["reply"]
    assert updated["items"][0]["origin"] == "correction"
    assert send(b).status_code == 409
    h["settings"].voice_mood = False
    assert send(tone()).status_code == 409
    h["settings"].voice_mood = True
    s.clock = lambda: 1798243200000 + 36 * DAY
    assert not h["client"].get(p + "personal/energy/tone", headers=a).json()["items"]


def test_energy_does_not_need_microphone_and_correction_is_atomic(harness):
    h = harness
    p, a, s = checkins(h)
    enable(h, p, a, "energy").raise_for_status()

    def send(body, headers=a):
        return h["client"].post(p + "personal/energy", json=body, headers=headers)

    b = request(action="add", level="steady", style="neutral")
    assert send(b, {}).status_code == 401
    assert send(b, h["b"]).status_code == 404
    assert send(tone()).status_code == 422
    data = send(b).json()
    assert send(b).status_code == 409
    rid = data["items"][0]["record_id"]

    def edit(level):
        return send(request(action="correct", level=level, record_id=rid, revision=1))

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(edit, ["low", "high"]))
    assert sorted(r.status_code for r in results) == [200, 409]
    v = next(r.json()["items"][0] for r in results if r.status_code == 200)
    assert v["record_id"] != rid
    assert not send(
        request(
            action="erase", record_id=v["record_id"], revision=v["revision"], expected_sequence=2
        )
    ).json()["items"]
