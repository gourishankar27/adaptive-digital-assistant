"""Cross-feature journeys with synthetic sources and a new owner in each database."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import test_initiative as turn
import test_lexicon as words
import test_meanings as language
import test_night_memory as nights
from sqlalchemy import select
from test_features import change, put, read
from test_forget import visible
from test_memory import add, correct, note
from test_memory_changes import page
from test_sureness import check

from ada.evidence import content_hash
from ada.initiative import PRIORITY
from ada.models import Event, Request


def test_mixed_voice_repair_evidence_rollback_and_old_answer(harness):
    h = harness
    cid, sid, f = nights.begin(h)
    h["settings"].features += ",corrections,dictionary,sureness"
    for key in ("corrections", "dictionary", "sureness"):
        put(h, change(h, sid, key))
    original = "I met Catherine today. I use silver. I like quartz. "
    pasted = "I prefer steel."
    text = original + pasted
    rid, _ = nights.turn(h, cid, text)
    with h["sessions"]() as db:
        key = db.scalar(select(Event.id).filter_by(owner_id=h["a_id"], role="user", request_id=rid))
        msg = db.get(Request, (h["a_id"], rid))
        frozen = msg.response, msg.messages
    data = dict(
        scope_id=sid,
        conversation_id=cid,
        attempt=1,
        expected_revision=read(h, sid)["revision"],
        epoch=0,
        operation_id=str(uuid4()),
        content_hash=content_hash(text),
        offsets="unicode_scalar",
        spans=[
            dict(start=0, end=len(original), origin="reviewed_voice"),
            dict(start=len(original), end=len(text), origin="pasted"),
        ],
    )
    client = h["client"]
    auth = h["a"]
    client.put(f"/v1/requests/{rid}/said-by", headers=auth, json=data).raise_for_status()
    url = f"/v1/scopes/{sid}/words"
    a = client.get(url, headers=auth).json()
    fix = dict(
        operation_id=str(uuid4()),
        epoch=0,
        expected_revision=data["expected_revision"],
        collection=a["collection"],
        action="accept",
        source_id=key,
        start=6,
        heard="Katherine",
        intended="Catherine",
        context="met",
    )
    client.put(url, headers=auth, json=fix).raise_for_status()
    assert client.get(url, headers=auth).json()["items"][0]["active"]
    f.generation.provider = language.Extract()
    named = nights.sentence(h, cid, sid, language.FIX)
    (rule,) = language.post(h, sid, request_id=named)["items"]
    language.post(h, sid, "approve", id=rule["id"])
    words.commit(h, sid, words.terms("LDR", "Light dependent resistor"))
    with h["sessions"]() as db:
        unchanged = db.get(Request, (h["a_id"], rid))
        assert (unchanged.response, unchanged.messages) == frozen
    f.generation.provider = nights.Reader()
    nights.enroll(h, cid, sid)
    unrelated = add(h, sid, note(h, sid)).json()["id"]
    nights.quiet(f)
    result = nights.action(h, sid, "run")
    assert sorted(x["value"] for x in result["saved"]) == ["quartz", "silver"]
    saved = next(x for x in result["saved"] if x["value"] == "silver")
    assert saved["value"] == "silver"
    assert "silver" in check(h, sid, saved["claim"])["quote"]
    assert page(h, sid)["total"] >= 2
    edit = correct(h, {"id": saved["claim"]}, note(h, sid, "I use copper."), value="copper").json()[
        "id"
    ]
    op = nights.packet(h, sid, "undo", night=saved["night"])
    preview = nights.action(h, sid, body=op)
    assert preview["protected"] == 1 and preview["affected"] == 1
    confirmed = op | {"token": preview["token"], "expires": preview["expires"]}
    nights.action(h, sid, body=confirmed)
    nights.action(h, sid, body=confirmed)
    assert visible(h, sid) == {unrelated, edit}


def test_two_windows_all_rivals_one_winner_lock_can_reduce_to_none(harness):
    h = harness
    sid, rid, _ = turn.start(h)
    f = h["app"].state.features
    assert not any(turn.offer(h, sid, rid, p, locked=True) for p in PRIORITY)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda p: turn.offer(h, sid, rid, p), PRIORITY))
    [(winner, claim)] = [(p, c) for p, c in zip(PRIORITY, claims, strict=True) if c]
    with ThreadPoolExecutor(max_workers=2) as pool:
        auth = list(pool.map(lambda _: turn.show(h, sid, rid, claim, winner), range(2)))
    assert sum(bool(x) for x in auth) == 1
    with h["sessions"]() as db:
        r = db.get(Request, (h["a_id"], rid))
        assert r.response == "An ordinary answer."
        assert (
            db.scalars(select(Event.role).filter_by(owner_id=h["a_id"], request_id=rid))
            .all()
            .count("assistant")
            == 1
        )
    f.initiative.clock = lambda: 2**48
    assert not turn.offer(h, sid, rid, "goal")


def test_possessive_in_method_proposal_cannot_invent_a_personal_fact():
    from ada.feature_generation import Input
    from ada.ideas import Question, Suggestion, validate

    packet = Input(
        "test", {"avoid": [], "current": "I keep getting wheel drift."}, {"current"}, "one"
    )

    def valid(text):
        return validate(Suggestion(proposal=Question(text=text, source="current")), packet)

    assert valid("What if we cast a shadow beside each wheel and compare their paths?")
    assert not valid("What if we compare their salary and their personal notes?")
    assert not valid("What if we compare their paths with the speeds i measured?")


def test_pinned_fact_withdrawn_during_a_practice_lease(harness):
    import pytest
    import test_recall as pins
    import test_recall_trial as trial
    from test_forget import act

    from ada.errors import ServiceError

    h = harness
    _, sid, key, f = trial.prepare(h)
    h["settings"].features += ",said_by,recall,recall_link"
    for grant in ("said_by", "recall", "recall_link"):
        put(h, change(h, sid, grant))
    assert pins.do(h, sid, key, "pin")[0]["pinned"]
    q = trial.approve(h, sid, key)
    f.chat.provider.hook = lambda: act(h, sid, key)
    with pytest.raises(ServiceError):
        f.trials.run(None, sid, q, owner=h["a_id"])
    assert not visible(h, sid)
    assert not trial.get(h, sid)["items"]
    pins.detail(h, sid, key, status=404)
    assert h["client"].get(f"/v1/claims/{key}", headers=h["a"]).status_code == 404


def test_kept_method_revised_drawn_and_retracted_from_week(harness):
    import test_drawings as drawings
    import test_ideas as ideas
    import test_shelf as shelf
    import test_weekly as weeks
    from test_diary import Script
    from test_own_promises import say, start

    from ada.models import now_ms
    from ada.records import DAY

    h = harness
    cid, sid, f = start(h)
    h["settings"].features += ",ideas,shelf,weekly"
    for grant in ("ideas", "shelf", "weekly"):
        put(h, change(h, sid, grant))
    drawings.allow(h, sid)
    rid = say(h, cid, sid, f, "The rover is on the track.", words=ideas.OPEN)
    f.generation.provider = ideas.Writer()

    def apply(action="think", offer=None):
        data = nights.packet(h, sid, action, offer_id=offer, scope_id=sid)
        reply = h["client"].post(f"/v1/requests/{rid}/idea", headers=h["a"], json=data)
        reply.raise_for_status()
        return reply.json()

    selected = apply()["offer_id"]
    value = apply("show", selected)
    apply("keep", selected)
    (seed,) = shelf.shelf(h, sid)["items"]
    assert seed["editions"][0]["body"] == value["text"]
    f.generation.provider = writer = shelf.Author()
    writer.value = shelf.OTHER
    row = shelf.act(h, sid, "revise", seed, audience="younger learners")["items"][0]
    eid = row["editions"][-1]["id"]
    first = drawings.send(h, sid, eid)
    kept = drawings.send(
        h, sid, eid, action="keep", stamp=first["stamp"], function="delay", level=290
    )
    assert kept["saved"] and kept["level"] == 290
    end = now_ms() + 7 * DAY
    f.weekly.clock = lambda: end
    f.generation.provider = Script()
    report = weeks.act(h, sid, weeks.board(h, sid))
    line = next(v for v in report["lines"] if v["kind"] == "Shelf")
    why = weeks.act(h, sid, report, "cause", source=line["source"])
    assert "younger learners" in why["detail"]
    item = shelf.shelf(h, sid)["items"][0]
    review = shelf.act(h, sid, "review_remove", item)
    shelf.act(h, sid, "remove", item, preview=review["preview"])
    assert not weeks.board(h, sid)["lines"]
    drawings.send(h, sid, eid, code=404)
