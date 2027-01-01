"""Owner opt in, quiet periods and revocation for light callbacks."""

import json
from uuid import uuid4

from test_companion import turn
from test_features import change, put, read
from test_ideas import init
from test_night_memory import packet
from test_windows_coaching import annotate

from ada.models import Request, RetrievalTrace, now_ms
from ada.providers import Completion
from ada.records import DAY

INTRO = "My build joke is tiny boats follow the lamp."
CUE = "I am in a playful mood after the build."


class Curator:
    def __init__(self):
        self.calls = 0
        self.pick = "0"
        self.hook = lambda: None

    def complete(self, messages, schema, **kw):
        assert schema["title"] == "CallbackChoice" and "untrusted" in messages[0]["content"]
        self.calls += 1
        assert set(json.loads(messages[-1]["content"])["items"]["options"]) == {"0"}
        self.hook()
        return Completion(json.dumps(dict(choice=self.pick)), "synthetic")


def setup(h, text=INTRO, origin="typed"):
    c, s, rid, w, result = init(h, text, origin)
    f = h["app"].state.features
    h["settings"].features += ",customs"
    put(h, change(h, s, "customs"))
    f.generation.provider = curator = Curator()
    return s, c, f, curator


def get(h, s, code=200, who="a"):
    r = h["client"].get(f"/v1/scopes/{s}/customs", headers=h.get(who, {}))
    assert r.status_code == code, r.text
    return r.json()


def act(h, s, action, row=None, code=200, **kw):
    if row:
        kw.update(item=row["id"], stamp=row["stamp"])
    r = h["client"].post(f"/v1/scopes/{s}/customs", headers=h["a"], json=packet(h, s, action, **kw))
    assert r.status_code == code, r.text
    return r.json()


def say(h, s, c, text=CUE):
    rid, _ = turn(h, c, text)
    annotate(h, c, s, rid, text, revision=read(h, s)["revision"])
    return rid


def keep(h, s):
    (row,) = get(h, s)["suggestions"]
    result = act(h, s, "keep", row)
    assert not result["suggestions"]
    return result["items"][0]


def test_denied_and_uncertain_sources(harness):
    h = harness
    s, c, f, a = setup(h, 'My build joke is "a famous line".')
    get(h, s, 401, None)
    get(h, s, 404, "b")
    act(h, s, "keep", item=str(uuid4()), stamp=str(uuid4()), code=404)
    for line in [
        "haha",
        "My build joke is she made a mistake.",
        "My build ritual is delete the file.",
        "My build joke is Martin got fired.",
    ]:
        say(h, s, c, line)
    assert not get(h, s)["suggestions"]
    put(h, change(h, s, "said_by", False))
    get(h, s, 404)
    assert a.calls == 0


def test_cue_cooldown_retrieval_and_expiry(harness):
    h = harness
    s, c, f, a = setup(h)
    item = keep(h, s)
    for text in [
        "Bad news about the build.",
        "I need a formal build report.",
        "I am in a playful mood but the build is broken.",
        "I am working on a critical build.",
        "I need a quick fun build.",
        "The build is complete.",
    ]:
        assert not act(h, s, "offer", request=say(h, s, c, text))["shown"]
    assert not a.calls
    key = say(h, s, c)

    def trace():
        with h["sessions"]() as db:
            req = db.get(Request, (h["a_id"], key))
            return req.response, req.messages, db.get(RetrievalTrace, (h["a_id"], key)).plan

    before = trace()
    assert act(h, s, "offer", request=key)["shown"] == item["id"]
    assert not act(h, s, "offer", request=key)["shown"]
    assert not act(h, s, "offer", request=say(h, s, c))["shown"]
    assert a.calls == 1 and trace() == before
    (shown,) = get(h, s)["items"]
    assert shown["expires"] == item["expires"]
    assert shown["next_at"] >= now_ms() + 5 * DAY - 15000
    f.initiative.clock = lambda: now_ms() + 30 * DAY
    assert get(h, s)["items"]
    f.initiative.clock = lambda: now_ms() + 91 * DAY
    assert get(h, s) == dict(items=[], suggestions=[], shown=None)


def test_retired_family_does_not_return(harness):
    h = harness
    s, c, f, a = setup(h)
    item = keep(h, s)
    act(h, s, "retire", item=item["id"], stamp=str(uuid4()), code=409)
    assert not act(h, s, "retire", item)["items"]
    say(h, s, c, "My build ritual is send the ducks home.")
    say(h, s, c, "My compile joke is small ships follow the light.")
    say(h, s, c, "My build joke is blue skies forever.")
    assert not get(h, s)["suggestions"]
    assert not act(h, s, "offer", request=say(h, s, c))["shown"]
    assert a.calls == 0


def test_model_can_decline_but_cannot_supply_text(harness):
    h = harness
    s, c, f, a = setup(h, "My project ritual is sing the rubber duck song.")
    item = keep(h, s)

    def cue():
        return say(h, s, c, "I am in a playful mood about the project.")

    a.pick = None
    assert not act(h, s, "offer", request=cue())["shown"]
    a.pick = "play the song"
    act(h, s, "offer", request=cue(), code=502)
    assert get(h, s)["items"] == [item]


def test_revoke_an_origin_while_deciding_and_renew_after_rest(harness, monkeypatch):
    from ada.models import User
    from ada.records import Records

    h = harness
    s, c, f, a = setup(h)
    item = keep(h, s)
    first = say(h, s, c)
    assert act(h, s, "offer", request=first)["shown"] == item["id"]
    (row,) = get(h, s)["items"]
    renewed = act(h, s, "welcome", row)["items"][0]
    assert renewed["expires"] >= row["expires"] and renewed["next_at"] == row["next_at"]

    def later(days):
        rid = say(h, s, c)
        with h["sessions"].begin() as db:
            db.get(Request, (h["a_id"], rid)).finished_at += days * DAY
        f.initiative.clock = lambda: now_ms() + days * DAY
        monkeypatch.setattr("ada.records.now_ms", f.initiative.clock)
        return rid

    assert act(h, s, "offer", request=later(6))["shown"] == item["id"]

    def revoke():
        with h["sessions"].begin() as db:
            store = Records(f.history, db, db.get(User, h["a_id"]), s)
            root = store.open(store.by_id(item["id"]))
            origin = store.by_id(next(x.id for x in root.sources if x.kind == "record"))
            origin.quarantined = True

    a.hook = revoke
    assert not act(h, s, "offer", request=later(12))["shown"]
    assert not get(h, s)["items"]


def test_ada_echo_and_pasted_line_are_not_owner_customs(harness):
    h = harness
    s, c, f, a = setup(h, "I like taking breaks.")
    h["provider"].complete = lambda _: Completion("Try feathered ducks fly high.", "synthetic")
    say(h, s, c, "I have a quiet evening.")
    say(h, s, c, "My project joke is feathered ducks fly high.")
    assert get(h, s)["suggestions"] == []


def test_retiring_the_custom_does_not_reopen_the_turn(harness):
    from ada.models import User
    from ada.records import Records

    h = harness
    s, c, f, a = setup(h)
    first = keep(h, s)
    turn = say(h, s, c)
    assert act(h, s, "offer", request=turn)["shown"] == first["id"]
    (current,) = get(h, s)["items"]
    act(h, s, "retire", current)
    with h["sessions"].begin() as db:
        user = db.get(User, h["a_id"])
        st = Records(f.history, db, user, s)
        assert st.open(st.find("turn_extra", turn)).state == "authorized"
        r = db.get(Request, (user.id, turn))
        assert not f.initiative.reserve(db, user, r, s, "ideas", "another", str(uuid4()))
