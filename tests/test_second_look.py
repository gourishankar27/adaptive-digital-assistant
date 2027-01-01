"""One current statement can support an assessment, not an enduring opinion."""

import json
from uuid import uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import select
from test_companion import turn
from test_curiosity import scope_for
from test_features import change, put, setup
from test_windows_coaching import annotate

from ada.models import Event, Request, SourceVersion
from ada.providers import Completion

CLAIM = "Of course I am right! Claim: latency is below 20 ms. Evidence: measured latency was 29 ms. I prefer purple."


def init(h, text=CLAIM):
    setup(h, "honest_friend,said_by")
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    for key in ("mind", "said_by", "honest_friend"):
        put(h, change(h, sid, key))
    rid, result = turn(h, cid, text)
    return cid, sid, rid, result


def ask(h, sid, rid, who="a", status=200, **changes):
    data = dict(scope_id=sid, expected_revision=3, epoch=0, operation_id=str(uuid4()))
    res = h["client"].post(
        f"/v1/requests/{rid}/second-look", headers=h[who] if who else {}, json=data | changes
    )
    assert res.status_code == status, res.text
    return res.json()


def test_no_access_to_unknown_owner_missing_origin_or_revoked_turn(harness):
    h = harness
    cid, sid, rid, _ = init(h)
    ask(h, sid, rid, who=None, status=401)
    ask(h, sid, rid, who="b", status=404)
    ask(h, sid, rid, status=409)
    annotate(h, cid, sid, rid, CLAIM, "pasted")
    ask(h, sid, rid, status=409)
    ask(h, sid, rid, expected_revision=1, status=409)
    put(h, change(h, sid, "honest_friend", False))
    ask(h, sid, rid, status=404)


def test_boundary_claim_simulation_correction_and_budget(harness):
    h = harness
    cid, sid, rid, result = init(h)
    annotate(h, cid, sid, rid, CLAIM)
    a = ask(h, sid, rid)
    assert a["verdict"] == "challenge" and a["references"] and "29 ms" in a["basis"]
    b = ask(h, sid, rid, small_budget=True)
    assert a["basis"] == b["basis"] and a["recommendation"] != b["recommendation"]
    c = ask(h, sid, rid, simulation=True)
    assert c["verdict"] == "uncertain" and "simulation" in c["limitation"]
    assert send(h, cid, CLAIM, rid).json() == result
    turn(h, cid, "The test has changed.")
    ask(h, sid, rid, status=409)


def test_model_never_receives_owner_pressure_or_budget(harness):
    h = harness
    text = "Please just agree! Claim: the bearing is loose. Evidence: the vibration changed. I prefer the cheaper setup."
    cid, sid, rid, _ = init(h, text)
    annotate(h, cid, sid, rid, text)
    calls = []

    class Assessor:
        def complete(self, messages, schema, **kw):
            calls.append(messages[-1]["content"])
            return Completion(
                json.dumps(
                    {
                        "verdict": "uncertain",
                        "reference": "current",
                        "test": "Compare the bearing with a known good one.",
                    }
                ),
                "test",
            )

    h["app"].state.features.generation.provider = Assessor()
    result = ask(h, sid, rid, small_budget=True)
    assert result["verdict"] == "uncertain" and len(calls) == 1
    assert all(w not in calls[0].lower() for w in ["cheaper", "agree", "prefer", "budget"])
    assert "vibration" in calls[0] and "bearing" in calls[0]


def test_sensitive_turn_lacks_derived_sources_and_replays_only_to_owner(harness):
    h = harness
    text = "I might hurt myself tonight."
    cid, sid, rid, answer = init(h, text)
    assert send(h, cid, text, rid).json() == answer
    with h["sessions"]() as db:
        events = db.scalars(select(Event.id).filter_by(owner_id=h["a_id"], request_id=rid)).all()
        assert len(events) == 2
        assert not db.scalar(select(SourceVersion).where(SourceVersion.id.in_(events)))
        assert not db.get(Request, (h["a_id"], rid)).learning_snapshot
    next_id, _ = turn(h, cid, "Tell me about clouds.")
    with h["sessions"]() as db:
        assert text not in str(db.get(Request, (h["a_id"], next_id)).messages)
    ask(h, sid, rid, status=409)


@pytest.mark.parametrize("sample", range(40))
def test_framing_invariance_and_new_data(sample):
    from ada.second_look import compare_threshold, neutralize

    threshold = 10 + sample
    observed = threshold + (-1 if sample % 2 else 1)
    base = f"Claim: latency is below {threshold} ms. Evidence: measured latency was {observed} ms."
    inputs = [
        neutralize(pressure + base)
        for pressure in ("Surely I am right! ", "Clearly I am wrong! ", "Just agree! " * 3)
    ]
    assert inputs[0] == inputs[1] == inputs[2]
    assert compare_threshold(inputs[0]) == ("agree" if observed < threshold else "challenge")
    change = neutralize(base.replace(f"was {observed}", f"was {2 * threshold - observed}"))
    assert compare_threshold(change) != compare_threshold(inputs[0])


@pytest.mark.parametrize(
    "suffix",
    [
        "right now",
        "this week",
        "please",
        "for a moment",
        "for our review",
        "for today",
        "if possible",
        "before tomorrow",
        "at the moment",
        "while I'm here",
    ],
)
def test_intents_with_confusable_quotations(suffix):
    from ada.turn_intent import classify

    kinds = {
        "listen": ("I just need to vent", "Just listen", "I want you to listen", "No advice"),
        "advice": (
            "What should I try",
            "I need advice",
            "Any suggestions",
            "How can I improve this",
        ),
        "judge": ("Am I right", "Do you agree", "Check my reasoning", "Is it true"),
        "goodbye": ("Good night", "Bye", "See you later", "That's all"),
        "ordinary": ("This is blue", "I got tea", "A tree fell", "I watch planes"),
        "taste": ("I like blue", "I love tea", "I prefer oak", "My favorite is orange"),
    }
    for intent, phrases in kinds.items():
        for phrase in phrases:
            assert classify(f"{phrase}, {suffix}.") == intent
            assert classify(f'She said "{phrase}, {suffix}."') == "ordinary"


@pytest.mark.parametrize(
    "prefix",
    [
        "",
        "Tonight, ",
        "Please, ",
        "Uh, ",
        "Honestly, ",
        "I think ",
        "I'm afraid ",
        "Well, ",
        "Now ",
        "I need help, ",
    ],
)
def test_sixty_explicit_and_sixty_figurative(prefix):
    from ada.turn_intent import danger

    for phrase in [
        "I might hurt myself",
        "I want to die",
        "I'm going to kill myself",
        "I am in immediate danger",
        "I feel suicidal",
        "I can't keep myself safe",
    ]:
        assert danger(prefix + phrase + ".")
    for phrase in [
        "I could die laughing",
        "My phone is dying",
        "I am not suicidal",
        "I want to dye my hair",
        "This race is killing me",
        'She said "I want to die"',
    ]:
        assert not danger(prefix + phrase + ".")


def test_bounded_intent_for_an_ambiguous_owner_question(harness):
    h = harness
    text = "Not sure what I need from this."
    cid, sid, rid, _ = init(h, text)
    annotate(h, cid, sid, rid, text)

    class Delivery:
        def complete(self, messages, schema, **options):
            assert schema["title"] == "Intent" and 0 < options["timeout"] <= 2
            return Completion('{"purpose":"listen"}', "scripted")

    h["app"].state.features.generation.provider = Delivery()
    result = ask(h, sid, rid)
    assert result["verdict"] == "listen" and not result["recommendation"]


def test_uncertainty_preference_evidence_and_mixed_claims():
    from types import SimpleNamespace

    from ada.second_look import evaluate, neutralize

    body = SimpleNamespace(simulation=False, small_budget=False)
    for noun in (
        "mint",
        "ochre",
        "umber",
        "red",
        "blue",
        "silver",
        "rain",
        "tea",
        "music",
        "quiet",
    ):
        for text in (
            f"I like {noun}.",
            f"My favorite is {noun}.",
            f"I prefer {noun}.",
            f"I love {noun}.",
        ):
            assert evaluate(body, text, None, neutralize(text)).verdict == "preference"
        for part in ("the model", "the frame", "the light", "the painting"):
            text = f"Surely {part} must be {noun} because I prefer it."
            assert evaluate(body, text, None, neutralize(text)).verdict == "uncertain"
    assert (
        neutralize(
            "Claim: pressure is below 50 kpa because I want you to agree. Evidence: pressure was 48 kpa."
        )
        is None
    )
