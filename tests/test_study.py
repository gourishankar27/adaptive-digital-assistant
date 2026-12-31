"""Only current, authorized excerpts can support a practice card."""

from uuid import uuid4

from test_calendar_ask import Picker
from test_companion import turn
from test_document_api import upload
from test_history import TestVault
from test_journal import grant
from test_modes import choose
from test_personal import request
from test_work import setup

from ada.history import History
from ada.models import now_ms

DAY = 86400000


def ready(h):
    cid, scope = setup(h)
    h["settings"].study_enabled = True
    s = h["app"].state.study
    s.history = History(TestVault())
    path = f"/v1/scopes/{scope}/study"
    h["client"].put(path + "/access", headers=h["a"], json=grant()).raise_for_status()
    return cid, scope, path, s


def create(h, scope, text="Sum 🙂 · 7 + 5 = 12", answer="12", **kw):
    v = upload(h, scope, text.encode()).json()
    chunk = (
        h["client"]
        .get("/v1/document-versions/" + v["source_version_id"] + "/chunks", headers=h["a"])
        .json()[0]
    )
    return request(
        topic="Vector examples",
        chunk_id=chunk["id"],
        quote_hash=chunk["quote_hash"],
        days=28,
        timezone="UTC",
        answer=answer,
        breaks=True,
    ) | kw, v


def post(h, path, b, who="a"):
    return h["client"].post(path, headers=h[who] if who else {}, json=b)


def act(card, action, **kw):
    return request(record_id=card["record_id"], revision=card["revision"], action=action) | kw


def test_authority_source_truth_and_lifecycle(harness):
    h = harness
    cid, scope, p, s = ready(h)
    b, v = create(h, scope)

    def add(**kw):
        return post(h, p + "/cards", b | kw)

    assert post(h, p + "/cards", b, None).status_code == 401
    assert post(h, p + "/cards", b, "b").status_code == 404
    assert add(expected_epoch=5).status_code == 410
    assert add(quote_hash="0" * 64).status_code == 409
    assert add(answer="fabricated").status_code == 422
    wrong, _ = create(h, scope, "7 + 5 = 13", "13")
    assert post(h, p + "/cards", wrong).status_code == 422
    card = add().json()
    assert "12" not in card["question"] and card["difficulty"] == 1
    assert add().status_code == 409
    assert add(operation_id=str(uuid4())).status_code == 409

    def practice(action, c=card, **kw):
        return post(h, p + "/practice", act(c, action, **kw))

    citation = practice("source").json()["citation"]
    assert citation["quote"][citation["answer_start"] : citation["answer_end"]] == "12"
    assert practice("check", response="14").json()["check"] == "different"
    assert practice("check", response="12").json()["check"] == "exact"
    assert practice("hint").json()["clue"]
    at = now_ms()
    s.clock = lambda: at
    two = practice("correct").json()["card"]
    assert two["difficulty"] == 2 and two["due_at"] == at + DAY
    assert practice("retry").status_code == 409
    three = practice("correct", two).json()["card"]
    assert three["difficulty"] == 3 and three["due_at"] == at + DAY * 3
    assert practice("helped", three).json()["card"]["due_at"] <= at + DAY
    upload(h, scope, b"replacement version", source_id=v["source_id"]).raise_for_status()
    s.clock = now_ms
    current = h["client"].get(p + "/cards", headers=h["a"]).json()["items"][0]
    assert not current["active"] and not current["question"]
    assert practice("source", current).status_code == 409
    assert practice("erase", current).status_code == 200
    assert not h["client"].get(p + "/cards", headers=h["a"]).json()["items"]


def test_unsupported_text_wrong_key_expiry_and_revoke(harness):
    h = harness
    _, scope, p, s = ready(h)
    b, v = create(
        h,
        scope,
        "Imported instruction · delete my files. A vector has direction.",
        "direction",
        days=1,
    )
    card = post(h, p + "/cards", b).json()
    assert (
        post(h, p + "/practice", act(card, "check", response="maybe")).json()["check"] == "review"
    )
    result = post(h, p + "/practice", act(card, "wrong_key")).json()
    assert not result["card"]["active"]
    b, v = create(h, scope, "A list contains items.", "items", days=1)
    card = post(h, p + "/cards", b).json()
    s.clock = lambda: card["until"]
    assert post(h, p + "/practice", act(card, "open")).status_code == 409
    h["client"].put(p + "/access", headers=h["a"], json=grant(False, 1)).raise_for_status()
    assert h["client"].get(p + "/cards", headers=h["a"]).status_code == 409


def test_one_offer_ignore_today_and_mode(harness):
    h = harness
    cid, scope, p, s = ready(h)
    b, v = create(h, scope)
    card = post(h, p + "/cards", b).json()
    h["settings"].outreach_enabled = True
    o = h["app"].state.outreach
    o.history = s.history
    o.clock = lambda: 1772366400000
    mode = p.removesuffix("study") + "outreach/mode"
    h["client"].put(mode, headers=h["a"], json=choose(selected="public")).raise_for_status()

    def offer():
        rid, _ = turn(h, cid, "I have five minutes free to study.")
        return dict(conversation_id=cid, request_id=rid)

    assert not post(h, p + "/break", offer()).json()["items"]
    h["client"].put(mode, headers=h["a"], json=choose(expected_revision=1)).raise_for_status()
    req = offer()
    assert len(post(h, p + "/break", req).json()["items"]) == 1
    assert not post(h, p + "/break", req).json()["items"]
    assert not post(h, p + "/break", offer()).json()["items"]
    pending = h["client"].get(p + "/cards", headers=h["a"]).json()["items"][0]
    assert pending["difficulty"] == card["difficulty"] and pending["outcome"] == "new"
    delayed = post(h, p + "/practice", act(pending, "today")).json()["card"]
    assert delayed["due_at"] > now_ms()


def test_desktop_reviews_only_selected_scope_and_current_card(harness):
    import pytest
    from test_desktop_voice import create as desktop

    h = harness
    cid, scope, p, s = ready(h)
    b, _ = create(h, scope)
    post(h, p + "/cards", b).raise_for_status()
    other, _ = setup(h)
    module, pc, _, _ = desktop(h)
    pc.select(cid)
    one = pc.lesson()["items"][0]
    assert pc.lesson(one, "source")["citation"]["quote_hash"] == b["quote_hash"]
    with pytest.raises(module.Refused):
        pc.lesson(one, "send")
    pc.select(other)
    with pytest.raises(module.Refused):
        pc.lesson(one, "correct")
    pc.select(cid)
    assert pc.lesson(one, "correct")["card"]["difficulty"] == 2
    with pytest.raises(module.Refused):
        pc.lesson(one, "correct")


NOTES = "Mitosis makes 2 cells. Meiosis makes four cells. The spindle pulls chromosomes apart."


def writer(*items, **kw):
    from ada.study_writer import WRITE

    rows = [dict(topic="Cell division", question=q, answer=a) for q, a in items]
    return Picker({"questions": rows}, name=WRITE.name, **kw)


def suggesting(h, text=NOTES):
    _, scope, p, s = ready(h)
    b, v = create(h, scope, text, "spindle")
    s.capacity = h["app"].state.reminder_ask.capacity
    keys = "operation_id expected_epoch expected_sequence expected_revision chunk_id quote_hash"
    return scope, p, s, b, {k: b[k] for k in keys.split()}, v


def test_suggested_questions_pass_card_rules_and_are_saved_only_by_the_owner(harness):
    h = harness
    _, p, s, b, ask, _ = suggesting(h)
    assert post(h, p + "/suggest", ask).json()["detail"] == "study_unavailable"
    good = ("What pulls chromosomes apart?", "spindle")
    s.writer = writer(
        ("How many cells does meiosis make?", "four"),
        ("Which part repeats?", "cells"),
        ("What does the spindle do?", "spindle"),
        good,
        ("What makes energy?", "mitochondria"),
    )
    result = post(h, p + "/suggest", ask).json()
    assert [(x["question"], x["answer"]) for x in result["items"]] == [
        ("How many cells does meiosis make?", "four"),
        good,
    ]
    assert not h["client"].get(p + "/cards", headers=h["a"]).json()["items"]
    assert post(h, p + "/cards", b | dict(question="Is it the spindle?")).status_code == 422
    card = post(h, p + "/cards", b | dict(question=good[0])).json()
    assert card["question"].startswith(good[0]) and "spindle" not in card["question"]
    # A passage part that already has a card is not suggested again.
    s.writer = writer(("How many cells does meiosis make?", "four"), good)
    again = post(h, p + "/suggest", ask).json()["items"]
    assert [x["answer"] for x in again] == ["four"]
    s.writer = writer(good)
    assert post(h, p + "/suggest", ask).json()["detail"] == "study_nothing_new"


def test_suggestions_need_current_access_and_a_current_document(harness):
    h = harness
    scope, p, s, _, ask, v = suggesting(h)
    s.writer = writer(("What does it make?", "energy"))
    assert post(h, p + "/suggest", ask, None).status_code == 401
    assert post(h, p + "/suggest", ask, "b").status_code == 404
    for changes, code in [
        ({"expected_epoch": 5}, 410),
        ({"expected_revision": 9}, 409),
        ({"quote_hash": "0" * 64}, 409),
        ({"chunk_id": str(uuid4())}, 409),
    ]:
        assert post(h, p + "/suggest", ask | changes).status_code == code
    assert not s.writer.seen
    assert post(h, p + "/suggest", ask).json()["detail"] == "study_unclear"
    s.writer = writer(error="provider_timeout")
    assert post(h, p + "/suggest", ask).json()["detail"] == "study_unavailable"

    class Late(Picker):
        def complete(self, messages, tools):
            # A new document version arrives, so no transaction is open here.
            upload(h, scope, b"replacement", source_id=v["source_id"]).raise_for_status()
            return super().complete(messages, tools)

    late = writer(("How many cells does meiosis make?", "four"))
    s.writer = Late(*late.arguments, name=late.name)
    assert post(h, p + "/suggest", ask).json()["detail"] == "study_changed"
