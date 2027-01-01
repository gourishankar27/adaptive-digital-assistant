"""Negotiated follow-ups use the original claim fence and expose no topic before yes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

from test_features import change, put, read
from test_modes import choose, present
from test_own_promises import act, fetch, say, start
from test_retrieval import chat

from ada.models import now_ms

MIN = 60000
VERSION = "ada-follow-up-v2"


def init(h, mode="home", speech=False):
    c, s, f = start(h)
    h["settings"].features += ",followups,quiet_notices"
    h["settings"].outreach_enabled = h["settings"].outreach_notifications = True
    for name in ("quiet_notices", "followups", "own_promises"):
        put(h, change(h, s, name))
    out = h["app"].state.outreach
    out.history = f.history
    t = [now_ms()]
    out.clock = lambda: t[0]
    path = f"/v1/scopes/{s}/outreach"
    hour = datetime.fromtimestamp(t[0] / 1000, UTC).hour
    begin = ((hour + 12) % 24) * 60
    h["client"].put(
        path + "/mode",
        headers=h["a"],
        json=choose(
            selected=mode, speech=speech, notices=True, quiet_start=begin, quiet_end=begin + 1
        ),
    ).raise_for_status()

    def words(text):
        rid = say(h, c, s, f, "I'll check in with you later.", words=text)
        t[0] = max(t[0], now_ms())
        return rid

    return c, s, path, t, words


def path(s):
    return f"/v1/scopes/{s}/follow-ups/v2"


def list_items(h, s):
    r = h["client"].get(path(s), headers=h["a"])
    assert r.status_code == 200, r.text
    return r.json()


def req(h, s, action, code=200, who="a", **kw):
    st = read(h, s)
    data = dict(
        protocol=VERSION,
        action=action,
        operation_id=str(uuid4()),
        epoch=st["epoch"],
        expected_revision=st["revision"],
        mode_revision=1,
    )
    if action in ("claim", "deliver", "yes", "active"):
        data.update(
            channel="notice",
            signals=dict(
                age=1000,
                foreground=True,
                unlocked=True,
                free=True,
                approval=False,
                presentation=False,
                music=False,
                call=False,
                voice=False,
                reply=False,
                distress=False,
            ),
        )
    r = h["client"].post(path(s), headers=h.get(who, {}), json=data | kw)
    assert r.status_code == code, r.text
    return r.json()


def claim(h, s, **kw):
    op = str(uuid4())
    r = req(h, s, "claim", operation_id=op, **kw)
    assert r["state"] == "claimed", r
    return dict(operation_id=op, item_id=r["item_id"], lease_id=r["lease_id"])


def test_dated_language_and_confusables():
    from ada.followups import parse

    at = int(datetime(2026, 10, 1, 10, tzinfo=UTC).timestamp() * 1000)
    for name in (
        "interview",
        "technical meeting",
        "doctor visit",
        "exam",
        "class",
        "work review",
        "lab demo",
        "presentation",
    ):
        for when in (
            "tomorrow",
            "today at 4 pm",
            "on 2026-10-08 at 10:00",
            "in 20 minutes",
            "tomorrow at 9:30 am",
        ):
            phrase = f"My {name} is {when}"
            assert parse(phrase + ".", at, "UTC").earliest > at
            assert parse(f"Please follow up on my {name} {when}.", at, "UTC").earliest > at
            assert parse(f"My {name} moved to {when}", at, "UTC").moved
            assert parse(f"My {name} was cancelled.", at, "UTC").close
            assert parse(f"My {name} went well.", at, "UTC").close
            for why in ("She said ", "Example: ", "If ", "I read that ", "> "):
                assert not parse(why + phrase, at, "UTC")
            assert not parse(f'"{phrase}"', at, "UTC")
            assert not parse(phrase + "?", at, "UTC")
    assert not parse("My interview is on 2026-11-01 at 01:30", at, "America/New_York")
    assert not parse("My exam is tomorrow at 27:32", at, "UTC")


def test_claim_recheck_privacy_stale_and_ordinary_answer(harness):
    h = harness
    c, s, p, t, words = init(h)
    req(h, s, "claim", 401, who=None)
    req(h, s, "claim", 404, who="b")
    req(h, s, "claim", 422, protocol="old")
    words("Please ask me about my interview in 1 minute.")
    assert "interview" not in str(list_items(h, s)).lower()
    assert req(h, s, "claim")["state"] == "held"
    t[0] += 2 * MIN
    assert req(h, s, "claim")["state"] == "held"
    present(h, p)
    assert not h["client"].get(p + "/inbox", headers=h["a"]).json()["items"]
    data = claim(h, s)
    present(h, p, focus=True)
    assert req(h, s, "deliver", **data)["state"] == "held"
    t[0] += 6000
    present(h, p)
    data = claim(h, s)
    r = req(h, s, "deliver", **data)
    assert r["state"] == "invited" and "interview" not in str(r).lower()
    assert r["until"] == t[0] + 90000
    req(h, s, "deliver", 410, **data)
    ident = data["item_id"]
    assert req(h, s, "active", item_id=ident)["state"] == "invited"
    opened = req(h, s, "yes", item_id=ident)
    assert "interview" in opened["question"] and "?" in opened["question"]
    words("My interview went well.")
    assert req(h, s, "active", item_id=ident)["state"] == "held"
    assert list_items(h, s)["items"][0]["status"] == "answered"


def test_no_backlog_silence_reschedule_and_cancel(harness):
    h = harness
    c, s, p, t, words = init(h)
    words("Ask me about my interview in 1 minute")
    t[0] += 2 * MIN
    present(h, p)
    data = claim(h, s)
    req(h, s, "deliver", **data)
    req(h, s, "later", item_id=data["item_id"])
    assert list_items(h, s)["items"][0]["earliest"] == t[0] + 3 * 3600000
    words("My interview moved to tomorrow at 11 am.")
    t[0] += 4 * 3600000
    present(h, p)
    assert req(h, s, "claim")["state"] == "held"
    words("My interview is cancelled")
    assert list_items(h, s)["items"][0]["status"] == "cancelled"
    words("Ask me about the exam in 2 minutes")
    words("Ask me about the demo in 3 minutes")
    present(h, p)
    data = claim(h, s)
    before = list_items(h, s)["items"][0]["weight"]
    req(h, s, "deliver", **data)
    t[0] += 91000
    present(h, p)
    assert req(h, s, "active", item_id=data["item_id"])["state"] == "held"
    assert req(h, s, "claim")["state"] == "held"
    assert list_items(h, s)["items"][0]["weight"] == before
    t[0] += 3 * 3600000
    present(h, p)
    assert req(h, s, "claim")["state"] == "held"


def test_work_public_signal_vetoes_goodbye_and_cross_client(harness):
    h = harness
    c, s, p, t, words = init(h, "work")
    words("Ask me about the game in 1 minute")
    t[0] += 2 * MIN
    present(h, p)
    assert req(h, s, "claim")["state"] == "held"
    words("Ask me about my work meeting in 1 minute")
    baseline = dict(
        age=1000,
        foreground=True,
        unlocked=True,
        free=True,
        approval=False,
        presentation=False,
        music=False,
        call=False,
        voice=False,
        reply=False,
        distress=False,
    )
    for name, value in baseline.items():
        assert (
            req(h, s, "claim", signals=baseline | {name: 600001 if name == "age" else not value})[
                "state"
            ]
            == "held"
        )
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(lambda _: req(h, s, "claim"), [1, 2])
    assert sorted([a["state"], b["state"]]) == ["claimed", "held"]
    t[0] += 6000
    present(h, p)
    data = claim(h, s)
    chat(h, c, "My work meeting went well.").raise_for_status()
    assert req(h, s, "deliver", **data)["state"] == "held"
    words("Ask me about my work review in 1 minute.")
    words("Goodbye")
    assert req(h, s, "claim")["state"] == "held"
    t[0] += 4 * 3600000 + 1
    present(h, p)
    assert req(h, s, "claim")["state"] == "claimed"


def test_stopped_and_public_and_spoken_consent(harness):
    h = harness
    c, s, p, t, words = init(h, "public", True)
    words("Ask me about the interview in 1 minute")
    t[0] += 2 * MIN
    present(h, p)
    for channel in ("speech", "notice"):
        assert req(h, s, "claim", channel=channel)["state"] == "held"
    req(h, s, "stop")
    assert list_items(h, s)["stopped"]
    req(h, s, "resume")
    assert not list_items(h, s)["stopped"]


def test_proof_only_after_yes_and_competing_device(harness):
    h = harness
    c, s, p, t, words = init(h, "home", True)
    words("Ask me about my interview in 1 minute.")
    (item,) = list_items(h, s)["items"]
    (promise,) = fetch(h, s)["items"]
    assert promise["capability"] == "followup" and promise["can_accept"]
    act(h, s, promise, "accept", target=item["id"])
    t[0] += 2 * MIN
    present(h, p)
    assert req(h, s, "claim", channel="speech")["state"] == "held"
    req(h, s, "speech", enabled=True)
    data = claim(h, s, channel="speech")
    assert req(h, s, "deliver", channel="speech", **data)["state"] == "invited"
    assert not fetch(h, s)["items"][0]["proof"]
    req(h, s, "yes", item_id=item["id"])
    assert fetch(h, s)["items"][0]["state"] == "completed"


def test_dated_plan_relink_and_wrong_revision(harness):
    from test_work import body, save

    h = harness
    _, s, p, t, _ = init(h)
    k = str(uuid4())

    def link(rev):
        v = body(expected_revision=rev)
        when = t[0] + (rev + 1) * 3600000
        v["fields"].update(
            timezone="UTC",
            due_local=datetime.fromtimestamp(when / 1000, UTC).strftime("%Y-%m-%dT%H:%M"),
        )
        save(h, s, k, v).raise_for_status()
        req(h, s, "plan", 409, item_id=k, work_revision=rev)
        if rev:
            assert not list_items(h, s)["items"]
        req(h, s, "plan", item_id=k, work_revision=rev + 1)
        return list_items(h, s)["items"][0]

    a = link(0)
    b = link(1)
    assert a["id"] == b["id"] and a["stamp"] != b["stamp"]
    req(h, s, "retire", 409, item_id=a["id"], stamp=a["stamp"])
    t[0] += 75 * MIN
    present(h, p)
    assert req(h, s, "claim")["state"] == "held"
    t[0] += 60 * MIN
    present(h, p)
    data = claim(h, s)
    req(h, s, "retire", item_id=b["id"], stamp=b["stamp"])
    assert req(h, s, "deliver", **data)["state"] == "held"


def test_category_rest_ignores_backlog_and_authority_revocation(harness):
    h = harness
    _, s, p, t, words = init(h)
    for i, tag in enumerate(["test", "exam", "class"]):
        words(f"Ask me about my {tag} in {1 + 160 * i} minutes.")
    for i in range(2):
        t[0] += (2 if not i else 161) * MIN
        present(h, p)
        data = claim(h, s)
        req(h, s, "deliver", **data)
        op = str(uuid4())
        for _ in range(2):
            req(h, s, "not_this", item_id=data["item_id"], operation_id=op)
        page = list_items(h, s)
        assert page["items"][0]["weight"] == 0.5 ** (1 + i)
    assert page["items"][0]["rest"] == t[0] + 14 * 86400000
    t[0] += 161 * MIN
    present(h, p)
    assert req(h, s, "claim")["state"] == "held"
    put(h, change(h, s, "followups", False))
    req(h, s, "claim", 404)
