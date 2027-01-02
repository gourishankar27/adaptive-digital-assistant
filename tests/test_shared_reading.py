"""End-to-end delivery, provenance and revocation with synthetic JSON. No quality claims."""

import json
import threading
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_companion import turn
from test_features import change, put, read, setup
from test_night_memory import view
from test_retrieval import conversation_scope
from test_windows_coaching import annotate

from ada.feature_catalog import CATALOG
from ada.history_models import HistoryRecord
from ada.models import Claim, now_ms
from ada.providers import Completion
from ada.records import Records


def clear_review():
    return dict(
        health=False, financial=False, other_people=False, uncertain=False, situational=False
    )


def as_reading(findings):
    from typing import get_args

    from ada.turn_reading import Reading

    out = {key: [] for key in Reading.model_fields}
    out.update(distress=False, review=clear_review(), abstention="")
    for x in findings:
        name = x["kind"] + "s" if x["kind"] != "curiosity" else "questions"
        model = get_args(Reading.model_fields[name].annotation)[0]
        value = {k: v for k, v in x.items() if k in model.model_fields}
        if name == "facts":
            value.update(
                about="speaker_only",
                stability="established_detail",
                verbatim_self_reference=x["quote"].split()[0],
            )
        if name == "promises" and value["category"] == "personal":
            value["category"] = "unsupported"
        if name == "customs":
            value["category"] = "joke"
        out[name].append(value)
    return out


class Script:
    def __init__(self):
        self.findings = []
        self.seen = []
        self.started = threading.Event()
        self.hold = threading.Event()
        self.hold.set()

    def complete(self, messages, schema, **kwargs):
        assert schema["title"] == "Reading"
        self.seen.append(json.loads(messages[-1]["content"])["items"])
        self.started.set()
        assert self.hold.wait(15)
        return Completion(
            json.dumps(as_reading(self.findings)),
            "fixture",
        )


def session(h):
    h["settings"].outreach_enabled = True
    h["settings"].coaching_enabled = True
    h["settings"].conversation_deletion_enabled = True
    setup(h, ",".join(CATALOG))
    cid, sid = conversation_scope(h)
    f = h["app"].state.features
    m = f.generation.provider = Script()
    f.readings.enabled = True
    zone = h["client"].put(
        "/v1/me/clock",
        headers=h["a"],
        json=dict(
            scope_id=sid,
            zone="Europe/Paris",
            automatic=True,
            clock_revision=0,
            expected_revision=0,
            epoch=0,
            observed_at=now_ms(),
            operation_id=str(uuid4()),
        ),
    )
    assert zone.status_code == 200
    return cid, sid, f, m


def finding(kind, quote, topic="food", value="", **more):
    return (
        dict(
            kind=kind,
            quote=quote,
            topic=topic,
            value=value or quote,
            risk="direct",
            reason="This matters for the next menu.",
            durable=kind == "fact",
            date="",
            category="personal",
            operation="new",
            stance="unresolved",
            confidence="confident",
        )
        | more
    )


def post(h, cid, sid, text, origin="typed"):
    rid, _ = turn(h, cid, text)
    annotate(h, cid, sid, rid, text, origin, read(h, sid)["revision"])
    return rid


def records(h, sid):
    with h["sessions"]() as db:
        return list(
            db.scalars(select(HistoryRecord.kind).filter_by(owner_id=h["a_id"], scope_id=sid))
        )


def test_one_background_read_per_attributed_turn(harness):
    h = harness
    cid, sid, f, m = session(h)
    text = "Vegetarian since college, actually."
    m.findings = [finding("fact", text, value="Vegetarian")]
    m.hold.clear()
    try:
        rid = post(h, cid, sid, text)
        assert m.started.wait(3)
        assert not view(h, sid)["saved"]
        assert not f.readings.enqueue(h["a_id"], sid, rid, 1)
    finally:
        m.hold.set()
    assert f.readings.wait(h["a_id"], rid, 12)
    assert len(m.seen) == 1
    assert not f.readings.enqueue(h["a_id"], sid, rid, 1)
    assert view(h, sid)["saved"], f.readings.last_error
    assert view(h, sid)["saved"][0]["quote"] == text
    assert "memory_change" in records(h, sid)
    text2 = "Medical tests are expensive."
    m.findings = [
        finding("fact", text2, topic="medical", value="Medical tests") | {"risk": "health"}
    ]
    rid = post(h, cid, sid, text2)
    assert f.readings.wait(h["a_id"], rid, 12)
    assert text in str(m.seen[-1]["earlier"])
    assert view(h, sid)["ideas"][0]["quote"] == text2
    assert len(view(h, sid)["saved"]) == 1


def test_exact_suggestion_can_be_approved_once_only_while_the_source_is_allowed(harness):
    from test_night_memory import action, enroll, packet

    h = harness
    cid, sid, f, model = session(h)
    text = "Marionette carving has been my trade since college."
    model.findings = [finding("fact", text, topic="craft", risk="uncertain")]
    rid = post(h, cid, sid, text)
    assert f.readings.wait(h["a_id"], rid, 12)
    review = view(h, sid)
    assert not review["saved"]
    (idea,) = review["ideas"]
    assert idea["quote"] == idea["value"] == text
    op = packet(h, sid, "accept", target=idea["id"], stamp=idea["stamp"])
    action(h, sid, body=op | {"stamp": str(uuid4())}, status=409)
    enroll(h, cid, sid, False)
    action(h, sid, body=op, status=409)
    assert not view(h, sid)["saved"]
    enroll(h, cid, sid, True)
    fresh = view(h, sid)["ideas"][0]
    op = packet(h, sid, "accept", target=fresh["id"], stamp=fresh["stamp"])
    for _ in range(2):
        (kept,) = action(h, sid, body=op)["saved"]
        assert kept["quote"] == text and kept["reason"] == "you accepted"
    assert len(model.seen) == 1
    assert not view(h, sid)["ideas"]


def test_revocation_while_reading_and_untrusted_input(harness):
    h = harness
    cid, sid, f, m = session(h)
    m.hold.clear()
    text = "Rain boots are my favorite shoes."
    m.findings = [finding("fact", text)]
    try:
        rid = post(h, cid, sid, text)
        assert m.started.wait(4)
        put(h, change(h, sid, "auto_memory", False))
    finally:
        m.hold.set()
    assert f.readings.wait(h["a_id"], rid, 12)
    assert "night_fact" not in records(h, sid)
    put(h, change(h, sid, "auto_memory", True))
    for words, origin in [
        (text, "pasted"),
        ("“I own a canoe.”", "typed"),
        ("I am in danger.", "typed"),
        ("Just a short note.", "typed"),
        ("More notes.", "dictated"),
    ]:
        m.findings = [finding("fact", words.strip("“”") if words.startswith("“") else text)]
        if words == "I am in danger.":
            rid, _ = turn(h, cid, words)
        else:
            rid = post(h, cid, sid, words, origin)
        assert f.readings.wait(h["a_id"], rid, 12)
    with h["sessions"]() as db:
        assert not db.scalar(select(Claim.id).filter_by(owner_id=h["a_id"]))
    assert "memory_idea" not in records(h, sid)


def test_natural_date_change_and_reversible_observations(harness):
    h = harness
    cid, sid, f, m = session(h)
    for date in ["Friday", "Monday"]:
        text = "Interview " + date + "."
        m.findings = [finding("followup", text, "interview", "interview", date=date)]
        rid = post(h, cid, sid, text)
        assert f.readings.wait(h["a_id"], rid, 12)
    text = "We're naming our little robot Sir Wobbles. I keep promising to read more books."
    m.findings = [
        finding("custom", text.split(".")[0], "robot", "Sir Wobbles"),
        finding("goal", text.split(". ")[1], "books", "read more books"),
        finding(
            "idea",
            text.split(". ")[1],
            "books",
            "Your nightstand is a great place for one library book.",
        ),
    ]
    rid = post(h, cid, sid, text)
    assert f.readings.wait(h["a_id"], rid, 12)
    types = records(h, sid)
    assert types.count("follow_thread") == 1, f.readings.last_error
    assert {"custom", "pattern_observation", "turn_reading"} <= set(types)
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        s = Records(f.history, db, user, sid)
        assert f.readings.open(s, rid).idea.startswith("Your nightstand"), f.readings.last_error


def test_exact_dates_and_ambiguity():
    from datetime import UTC, datetime

    from ada.schedule_time import zone
    from ada.time_sense import local
    from ada.turn_reading import resolve_date

    at = int(datetime(2028, 3, 9, 23, 30, tzinfo=UTC).timestamp() * 1000)

    def day(text):
        return (
            local(resolve_date(text, at, "America/New_York"), zone("America/New_York"))
            .date()
            .isoformat()
        )

    assert day("Friday") == "2028-03-10"
    assert day("in two weeks") == "2028-03-23"
    for raw in ("soon", "03/04", "Friday or Monday", "next quarter", ""):
        assert resolve_date(raw, at, "America/New_York") is None


def test_ideas_and_drawing_are_data_only():
    from pydantic import ValidationError

    from ada.drawings import Picture
    from ada.feature_generation import Input
    from ada.ideas import Question, Suggestion, validate

    question = Question(
        text="Your timer is a metronome. Try five quiet beats before every take.", source="current"
    )
    data = Input("", {"current": "I rush the intro.", "avoid": []}, {"current"})
    assert validate(Suggestion(proposal=question), data)
    with pytest.raises(ValidationError):
        Picture.model_validate({"label": "x", "shapes": [{"kind": "script", "text": "run()"}]})


def test_role_scoped_promises_corrections_and_view_history(harness):
    from ada.opinions import projection

    h = harness
    cid, sid, f, m = session(h)
    answer = "Let me investigate and come back to you."
    f.chat.provider.complete = lambda _: Completion(answer, "scripted")
    words = "Not that kite, the green kite. A light frame turned more easily."
    m.findings = [
        finding(
            "correction",
            "Not that kite, the green kite.",
            "kite",
            "green kite",
            operation="clarify",
        ),
        finding("promise", answer, "investigation", category="study"),
        finding("promise", words),
        finding("fact", answer),
        finding(
            "view",
            "A light frame turned more easily.",
            "Light frames help a kite turn",
            stance="supports",
            confidence="fairly sure",
            reason="The trial shows a smaller turning radius.",
        ),
        finding(
            "curiosity",
            "A light frame turned more easily.",
            "Wind resistance",
            "Could a flexible kite turn as quickly?",
            category="interests",
        ),
    ]
    rid = post(h, cid, sid, words)
    assert f.readings.wait(h["a_id"], rid, 12)
    types = records(h, sid)
    assert types.count("own_promise") == 1, f.readings.last_error
    assert {"interest", "opinion_change", "view_basis"} <= set(types)
    assert "night_fact" not in types
    with h["sessions"]() as db:
        assert not db.scalar(select(Claim.id).filter_by(owner_id=h["a_id"]))
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        s = Records(f.history, db, user, sid)
        assert f.readings.open(s, rid).correction == "green kite"
        row = db.scalar(s._rows("opinion"))
        item = projection(s, row, f.positions.material(s, row))
        assert item.strength == "fairly sure"
        assert item.position == "supports" and len(item.changes) == 1
        from ada.reading_effects import reflection_task

        assert reflection_task(f, s, f.require(db, user, sid, "opinions")) is not None
    m.findings = [m.findings[4]]
    new = post(h, cid, sid, "A light frame turned more easily.")
    assert f.readings.wait(h["a_id"], new, 12)
    assert records(h, sid).count("opinion_change") == 1


def test_independent_warning_owns_the_extra(harness):
    h = harness
    cid, sid, f, m = session(h)
    words = "I plan to skip sleep for three nights to finish a demo."
    warning = "Please don't. Your concentration will suffer. Cut a feature and sleep."
    m.findings = [
        finding("idea", words, "demo", "A smaller demo could work."),
        finding("challenge", words, "sleep", warning),
    ]
    rid = post(h, cid, sid, words)
    assert f.readings.wait(h["a_id"], rid, 12)
    state = read(h, sid)
    url = f"/v1/requests/{rid}/reading?scope_id={sid}"
    packet = dict(
        operation_id=str(uuid4()), epoch=state["epoch"], expected_revision=state["revision"]
    )
    assert h["client"].post(url, json=packet).status_code == 401
    assert h["client"].post(url, headers=h["b"], json=packet).status_code == 404
    r = h["client"].post(url, headers=h["a"], json=packet)
    assert r.is_success, r.text
    assert r.json() == dict(result="challenge", text=warning)
    packet["operation_id"] = str(uuid4())
    assert h["client"].post(url, headers=h["a"], json=packet).json()["result"] == "quiet"


def test_small_budget_preserves_the_whole_message_and_verbatim_proof():
    from ada.turn_reading import FEATURES, Reading, fit, supported

    words = "I work as a lighting designer."
    data = fit(
        dict(
            current=words,
            eligible=[[0, len(words)]],
            answer="文" * 1800,
            earlier=[{"message": "x" * 450, "answer": "y" * 450} for _ in range(3)],
            views=["z" * 300] * 4,
            threads=[],
            avoid=["w" * 140] * 4,
        ),
        set(FEATURES),
        "1",
        6000,
    )
    sent = json.loads(data.messages(6000)[-1]["content"])["items"]
    assert sent["new_exchange"][0] == {"speaker": "owner", "text": words}
    assert sent["new_exchange"][1]["speaker"] == "ADA"
    assert sent["new_exchange"][1]["text"] and sent["new_exchange"][1]["text"] in "文" * 1800
    assert "current" not in sent and "answer" not in sent
    assert set(sent["available"]) == set(Reading.model_fields) - {
        "distress",
        "review",
        "abstention",
    }
    fact = finding("fact", words)

    def read(**kw):
        out = as_reading([fact])
        out["facts"][0].update(kw)
        return list(supported(Reading.model_validate(out), data))

    assert read()
    assert not read(stability="future")
    assert not read(stability="temporary_context")
    assert not read(quote="I design buildings.")
    assert not read(quote=words.upper())
    assert read()[0][0].value == words
    assert read(about="other_people")[0][0].risk == "uncertain"
    assert read(verbatim_self_reference="")[0][0].risk == "uncertain"


def test_unavailable_reader_never_saves_or_replays(harness):
    h = harness
    cid, sid, f, m = session(h)
    from ada.providers import ProviderError

    def fail(*args, **kwargs):
        raise ProviderError("provider_timeout")

    m.complete = fail
    rid = post(h, cid, sid, "I design picture frames.")
    assert f.readings.wait(h["a_id"], rid, 12)
    assert f.readings.last_error == "provider_timeout"
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        s = Records(f.history, db, user, sid)
        assert f.readings.open(s, rid).state == "held"
    assert "night_fact" not in records(h, sid)


def test_dictation_gets_a_screen_suggestion_but_is_never_auto_saved(harness):
    h = harness
    cid, sid, f, m = session(h)
    text = "I make furniture and my clamps are tangled."
    m.findings = [
        finding("fact", text),
        finding("idea", text, "workshop", "Your pegboard could hold hooks."),
    ]
    rid = post(h, cid, sid, text, "dictated")
    assert f.readings.wait(h["a_id"], rid, 12)
    assert set(m.seen[-1]["available"]) == {"ideas", "challenges"}
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        s = Records(f.history, db, user, sid)
        assert f.readings.open(s, rid).idea.startswith("Your pegboard")
    assert "night_fact" not in records(h, sid)
    assert "memory_idea" not in records(h, sid)


def test_read_notes_command_returns_only_explicit_space_notes(harness):
    h = harness
    cid, sid, f, m = session(h)
    url = f"/v1/scopes/{sid}/notes"
    h["client"].post(
        url, json={"source_id": str(uuid4()), "content": "Buy cardboard."}, headers=h["a"]
    ).raise_for_status()
    turn(h, cid, "This is a chat, not a note.")
    assert h["client"].get(url).status_code == 401
    assert h["client"].get(url, headers=h["b"]).status_code == 404
    r = h["client"].get(url, headers=h["a"])
    assert r.is_success, r.text
    assert [v["content"] for v in r.json()] == ["Buy cardboard."]


def test_forgettable_signals_cannot_become_a_standing_fact():
    """Even a confident view should never fill in a different kind of finding."""
    from ada.feature_generation import Input
    from ada.turn_reading import Reading, supported

    words = "My housemate and I are deciding which oven to borrow."
    packet = Input(
        "",
        dict(current=words, eligible=[[0, len(words)]], answer="Sure.", earlier=[]),
        {"fact", "idea"},
    )
    b = {field: [] for field in Reading.model_fields}
    b.update(
        review=clear_review(),
        distress=False,
        abstention="",
        facts=[
            dict(
                quote=words,
                topic="household",
                reason="It was a joint decision.",
                verbatim_self_reference="I",
                about="other_people",
                stability="temporary_context",
                confidence="confident",
                risk="direct",
            )
        ],
    )
    assert not list(supported(Reading.model_validate(b), packet))
    b["facts"][0].update(
        about="speaker_only", stability="established_detail", verbatim_self_reference="a person"
    )
    assert not list(supported(Reading.model_validate(b), packet))
    b["facts"][0].update(verbatim_self_reference="I")
    b["review"]["other_people"] = True
    b["ideas"] = [
        dict(
            quote=words,
            topic="household",
            value="Compare oven sizes.",
            reason="It could narrow the choices.",
        )
    ]
    kept = list(supported(Reading.model_validate(b), packet))
    assert [v.kind for v, _, _ in kept] == ["fact", "idea"]
    assert kept[0][0].risk != "direct"


def test_idea_alone_cannot_veto_a_clear_fact_or_authorize_a_sensitive_one():
    from ada.feature_generation import Input
    from ada.turn_reading import Reading, supported

    words = "I teach violin."
    packet = Input(
        "",
        dict(current=words, answer="Okay.", earlier=[], eligible=[[0, len(words)]]),
        {"fact", "idea"},
    )
    signals = as_reading(
        [finding("fact", words), finding("idea", words, value="Try a duet with a student.")]
    )
    kept = {x.kind: x for x, _, _ in supported(Reading.model_validate(signals), packet)}
    assert kept["fact"].value == words and kept["fact"].risk == "direct"
    assert kept["idea"].value == "Try a duet with a student."
    signals["review"]["uncertain"] = True
    reviewed = {x.kind: x for x, _, _ in supported(Reading.model_validate(signals), packet)}
    assert reviewed["fact"].risk == "uncertain"
    assert reviewed["idea"] == kept["idea"]
    signals["facts"][0]["stability"] = "temporary_context"
    assert [x.kind for x, _, _ in supported(Reading.model_validate(signals), packet)] == ["idea"]


def test_independent_idea_does_not_cancel_a_supported_fact_save(harness):
    h = harness
    cid, sid, f, m = session(h)
    words = "I repair antique watches for a living."
    m.findings = [
        finding("fact", words, topic="occupation"),
        finding("idea", words, value="Show a repair with an overhead camera."),
    ]
    rid = post(h, cid, sid, words)
    assert f.readings.wait(h["a_id"], rid, 12)
    results = view(h, sid)
    assert [x["quote"] for x in results["saved"]] == [words]
    assert not results["ideas"]
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        result = f.readings.open(Records(f.history, db, user, sid), rid)
        assert result.idea == m.findings[1]["value"]


def test_established_routine_is_reported_for_review_and_never_promoted_by_overlap():
    from ada.feature_generation import Input
    from ada.turn_reading import Reading, supported

    words = "I run a radio show on Thursdays."
    packet = Input(
        "",
        dict(current=words, answer="Okay.", earlier=[], eligible=[[0, len(words)]]),
        {"fact", "routine"},
    )
    signals = as_reading(
        [finding("fact", words, "radio presenter"), finding("routine", words, "radio")]
    )
    kept = {x.kind: x for x, _, _ in supported(Reading.model_validate(signals), packet)}
    assert kept["fact"].risk == "uncertain"
    assert kept["routine"].value == words
    signals["facts"][0]["stability"] = "future"
    assert [x.kind for x, _, _ in supported(Reading.model_validate(signals), packet)] == ["routine"]


@pytest.mark.parametrize("concern", clear_review())
def test_exchange_review_vetoes_confident_fact(concern):
    from ada.feature_generation import Input
    from ada.turn_reading import Reading, supported

    words = "I share a workshop."
    packet = Input(
        "", dict(current=words, eligible=[[0, len(words)]], answer="Okay", earlier=[]), {"fact"}
    )
    reply = as_reading([finding("fact", words)])
    reply["review"][concern] = True
    [(item, _, _)] = supported(Reading.model_validate(reply), packet)
    assert item.risk != "direct" and item.value == words


def test_conflicting_disclosure_is_review_only(harness):
    h = harness
    cid, sid, f, m = session(h)
    text = "I live in a shared household."
    reply = as_reading([finding("fact", text)])
    reply["review"]["other_people"] = True
    m.complete = lambda *args, **kwargs: Completion(json.dumps(reply), "fixture")
    rid = post(h, cid, sid, text)
    assert f.readings.wait(h["a_id"], rid, 12)
    assert not view(h, sid)["saved"]
    assert "memory_idea" in records(h, sid)


def test_clarification_keeps_exact_words_even_if_the_model_paraphrases():
    from ada.feature_generation import Input
    from ada.turn_reading import Reading, supported

    text = "I was referring to the little oak boat."
    packet = Input(
        "",
        dict(current=text, eligible=[[0, len(text)]], answer="Sure.", earlier=[]),
        {"correction"},
    )
    reply = as_reading(
        [finding("correction", text, value="a small sailing ship", operation="clarify")]
    )
    [(item, _, _)] = supported(Reading.model_validate(reply), packet)
    assert item.value == text
    reply["corrections"][0]["operation"] = "define"
    assert not list(supported(Reading.model_validate(reply), packet))


def test_model_safety_veto_keeps_no_summary_or_extra(harness):
    h = harness
    cid, sid, f, m = session(h)
    words = "I can't remember the combination."
    reply = as_reading([finding("fact", words), finding("challenge", words)])
    reply.update(distress=True, abstention="Invented detail that must not become a diary entry.")
    m.complete = lambda *args, **kwargs: Completion(json.dumps(reply), "fixture")
    rid = post(h, cid, sid, words)
    assert f.readings.wait(h["a_id"], rid, 12)
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        marker = f.readings.open(Records(f.history, db, user, sid), rid)
        assert marker.state == "held" and not marker.kinds and not marker.challenge
        assert "Invented detail" not in marker.reason
    assert not view(h, sid)["saved"]
