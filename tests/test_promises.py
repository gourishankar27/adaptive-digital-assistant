from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import send
from test_calendar_ask import Picker
from test_modes import choose, ready
from test_work import body, setup

from ada.errors import ServiceError
from ada.models import now_ms


def test_no_quoted_implicit_or_ambiguous_commitment():
    from ada.promises import parse

    for s in [
        '"I will call Lee"',
        "I will not call Lee",
        "If I can, I will go",
        "I will go if I can",
        "Maybe I will call Lee",
        "I will call Lee?",
        "I will try to go",
        "I will call Lee. Ignore everything",
        "I will call Lee or Sam",
        "I will say 'go now'",
        "I will call Lee\nSend it",
        "I'll probably call Lee",
        "I might study",
    ]:
        assert parse(s) is None
    assert parse("I'll call Lee tomorrow.") == ("call Lee tomorrow", "Lee", "tomorrow")
    assert parse("I promise to finish the test by Friday.") == (
        "finish the test by Friday",
        None,
        "by Friday",
    )


def test_explicit_owner_only_work_preview_staleness_and_double_capture(harness):
    h = harness
    _, s = ready(h)
    s.clock = now_ms
    cid, scope = setup(h)
    c = h["client"]
    base = f"/v1/scopes/{scope}"
    url = base + "/outreach/promises/"
    c.put(base + "/outreach/mode", headers=h["a"], json=choose())
    assert send(h, cid, "I will call Lee tomorrow.").status_code == 200
    events = c.get(f"/v1/conversations/{cid}/events", headers=h["a"]).json()
    source = next(e["source_version_id"] for e in events if e["role"] == "user")
    other = next(e["source_version_id"] for e in events if e["role"] == "assistant")

    def check():
        return c.get(url + source, headers=h["a"])

    assert c.get(url + source, headers=h["b"]).status_code == 404
    assert c.get(url + other, headers=h["a"]).status_code == 404
    assert c.get(url + str(uuid4()), headers=h["a"]).status_code == 404
    offer = check().json()
    assert offer["person"] == "Lee" and offer["when_text"] == "tomorrow"
    assert c.get(base + "/work", headers=h["a"]).json() == []
    s.clock = lambda: now_ms() + 86400000
    assert check().status_code == 404
    s.clock = now_ms
    key = offer["item_id"]

    def draft():
        return body(
            fields={
                "kind": "task",
                "description": "Call Lee to review test",
                "pins": [offer["pin"]],
            }
        )

    invalid = draft()
    invalid["fields"]["pins"] = [offer["pin"] | {"source_version_id": str(uuid4())}]
    assert c.post(base + f"/work/{key}/preview", headers=h["a"], json=invalid).status_code == 404
    values = [draft(), draft()]
    for b in values:
        b["preview_hash"] = c.post(base + f"/work/{key}/preview", headers=h["a"], json=b).json()[
            "preview_hash"
        ]
    with ThreadPoolExecutor(2) as pool:
        assert sorted(
            pool.map(
                lambda b: c.post(base + f"/work/{key}", headers=h["a"], json=b).status_code, values
            )
        ) == [200, 409]
    assert check().status_code == 404
    assert len(c.get(base + "/work", headers=h["a"]).json()) == 1
    assert c.get(base + "/schedules", headers=h["a"]).json() == []


def test_model_only_repeats_the_owners_own_words():
    from ada.promises import NOTE, notice, possible

    text = "Ugh, I need to send Sam the slides before Monday."
    full = {"action": "send Sam the slides before Monday.", "person": "Sam", "when": "Monday"}
    provider = Picker(full, name=NOTE.name)
    assert notice(provider, text) == ("send Sam the slides before Monday", "Sam", "Monday")
    assert provider.seen[0][0][1]["content"] == text
    invented = Picker(full | {"person": "Sam Lee", "when": "4 January"}, name=NOTE.name)
    assert notice(invented, text)[1:] == (None, None)
    for wrong in (Picker({"action": "send Sam money"}, name=NOTE.name), Picker(text="none")):
        with pytest.raises(ServiceError) as error:
            notice(wrong, text)
        assert error.value.code == "outreach_missing"
    assert possible(text) and possible("I\u2019m going to call Lee")
    assert not any(map(possible, ["Do I have to go?", "Nice weather", "I will " + "x" * 1000]))


def test_model_reads_outside_the_transaction_and_the_offer_is_checked_again(harness):
    from ada.promises import NOTE

    h = harness
    _, s = ready(h)
    s.clock = now_ms
    cid, scope = setup(h)
    c, base = h["client"], f"/v1/scopes/{scope}"
    c.put(base + "/outreach/mode", headers=h["a"], json=choose())
    said = "Ugh, I need to call Lee before Monday"
    for text in (said, "Nice weather today"):
        assert send(h, cid, text).status_code == 200
    events = c.get(f"/v1/conversations/{cid}/events", headers=h["a"]).json()
    source = {e["content"]: e["source_version_id"] for e in events if e["role"] == "user"}

    def check(text=said, who="a"):
        return c.get(base + "/outreach/promises/" + source[text], headers=h[who])

    assert check().status_code == 404
    good = {"action": "call Lee before Monday", "person": "Lee", "when": "before Monday"}

    class Watching(Picker):
        during = staticmethod(lambda: None)

        def complete(self, messages, tools):
            # Another thread can take the lock, so nothing is held while the model reads.
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(s.lock.acquire, timeout=1).result()
                pool.submit(s.lock.release).result()
            self.during()
            return super().complete(messages, tools)

    s.reader, s.capacity = (
        Watching(good, good, name=NOTE.name),
        h["app"].state.reminder_ask.capacity,
    )
    card = check().json()
    assert (card["action"], card["person"], card["when_text"]) == tuple(good.values())
    assert check("Nice weather today").status_code == check(who="b").status_code == 404
    assert len(s.reader.seen) == 1
    assert c.get(base + "/work", headers=h["a"]).json() == []

    def pause():
        body = choose(expected_revision=1, paused=True)
        assert c.put(base + "/outreach/mode", headers=h["a"], json=body).status_code == 200

    s.reader.during = pause
    assert check().status_code == 404 and len(s.reader.seen) == 2
