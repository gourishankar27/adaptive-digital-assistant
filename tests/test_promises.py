from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from conftest import send
from test_modes import choose, ready
from test_work import body, setup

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
