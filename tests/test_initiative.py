"""Shared optional contributions never mutate or repeat the direct answer."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import func, select
from test_curiosity import create, enabled, scope_for
from test_features import change, put, setup

from ada.history_models import HistoryRecord
from ada.models import Request
from ada.providers import Completion


def start(h, text="I have a little time to think."):
    setup(h)
    cid, _ = make_conversation(h)
    scope = scope_for(h, cid)
    put(h, change(h, scope))
    enabled(h, frequency="every_reply")
    h["provider"].complete = lambda _: Completion("An ordinary answer.", "synthetic")
    rid = str(uuid4())
    response = send(h, cid, text, rid)
    assert response.status_code == 200
    return scope, rid, response.json()


def offer(h, scope, rid, who="ideas", **kwargs):
    service = h["app"].state.features
    with service.locked(None, scope, owner=h["a_id"]) as (db, user):
        request = db.get(Request, (user.id, rid))
        return service.initiative.reserve(
            db, user, request, scope, who, "study", str(uuid4()), **kwargs
        )


def show(h, scope, rid, claim, who="ideas"):
    service = h["app"].state.features
    with service.locked(None, scope, owner=h["a_id"]) as (db, user):
        return service.initiative.authorize(
            db, user, db.get(Request, (user.id, rid)), scope, who, claim, str(uuid4())
        )


def test_one_claim_and_one_authorization_across_legacy_and_new(harness):
    h = harness
    scope, rid, response = start(h)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(offer, h, scope, rid) for _ in range(2)]
        values = [result for f in futures if (result := f.result())]
    assert len(values) == 1
    call, _ = create(h, scope, channel="chat", topic="interests", request_id=rid)
    assert call.status_code == 200 and call.json()["state"] == "not_offered"
    assert show(h, scope, rid, values[0])
    assert not show(h, scope, rid, values[0])
    assert not offer(h, scope, rid, "goal")
    with h["sessions"]() as db:
        assert db.get(Request, (h["a_id"], rid)).response == "An ordinary answer."
    url = f"/v1/scopes/{scope}/decisions"
    assert h["client"].get(url).status_code == 401
    assert h["client"].get(url, headers=h["b"]).status_code == 404
    first = h["client"].get(url, headers=h["a"])
    assert first.status_code == 200
    assert first.json() == h["client"].get(url, headers=h["a"]).json()
    assert sum(e["can_stop"] for e in first.json()["items"]) == 1
    assert {e["outcome"] for e in first.json()["items"]} == {"eligible", "authorized"}
    assert "ordinary answer" not in first.text and "little time" not in first.text
    assert (
        send(h, response["conversation_id"], "I have a little time to think.", rid).json()
        == response
    )


def test_prior_legacy_winner_and_stop_before_presentation(harness):
    h = harness
    scope, rid, response = start(h)
    result, _ = create(h, scope, channel="chat", topic="interests", request_id=rid)
    assert result.status_code == 200 and result.json()["state"] == "created"
    assert not offer(h, scope, rid)
    another = str(uuid4())
    assert (
        send(h, response["conversation_id"], "I have a free afternoon.", another).status_code == 200
    )
    claim = offer(h, scope, another)
    assert claim
    put(h, change(h, name="pause_choices"))
    assert not show(h, scope, another, claim)
    put(h, change(h, name="pause_choices", value=False))
    assert not show(h, scope, another, claim)


def test_exclusions_create_no_personal_observer_rows(harness):
    h = harness
    scope, rid, _ = start(h, "Just answer. I need to vent.")
    assert not offer(h, scope, rid)
    with h["sessions"]() as db:
        assert not db.scalar(
            select(func.count())
            .select_from(HistoryRecord)
            .where(HistoryRecord.kind.in_(["turn_extra", "decision"]))
        )


def test_suppression_crosses_producer_boundary_and_requires_fresh_version(harness):
    h = harness
    scope, rid, response = start(h)
    token = offer(h, scope, rid)
    assert show(h, scope, rid, token)
    path = f"/v1/scopes/{scope}/decisions"
    first = h["client"].get(path + "?limit=1", headers=h["a"]).json()
    assert first["cursor"] and len(first["items"]) == 1
    target = path + "/" + first["items"][0]["id"]
    op = dict(
        action="stop_topic",
        expected_revision=first["revision"],
        epoch=first["epoch"],
        operation_id=str(uuid4()),
    )
    answer = h["client"].post(target, headers=h["a"], json=op)
    assert answer.status_code == 200
    assert h["client"].post(target, headers=h["a"], json=op).json() == answer.json()
    assert (
        h["client"].post(target, headers=h["a"], json=op | {"action": "resume_topic"}).status_code
        == 409
    )
    another = str(uuid4())
    assert send(h, response["conversation_id"], "I can try again.", another).status_code == 200
    assert not offer(h, scope, another, "goal")
    op.update(
        action="resume_topic",
        expected_revision=answer.json()["revision"],
        operation_id=str(uuid4()),
    )
    assert h["client"].post(target, headers=h["a"], json=op).status_code == 200
    assert offer(h, scope, another, "goal")


@pytest.mark.parametrize("interruption", ["interrupted", "approval_pending", "focus", "locked"])
def test_client_can_only_decline(harness, interruption):
    h = harness
    scope, rid, _ = start(h)
    assert not offer(h, scope, rid, **{interruption: True})


def test_old_client_cannot_revive_claim_by_disabling(harness):
    h = harness
    scope, rid, _ = start(h)
    claim = offer(h, scope, rid)
    put(h, change(h, scope, value=False))
    assert not show(h, scope, rid, claim)
    put(h, change(h, scope))
    assert not show(h, scope, rid, claim)


def test_coordinator_orders_candidates_without_requiring_delivery():
    from ada.initiative import Candidate, choose

    possibilities = [
        Candidate("goal", "study"),
        Candidate("requested_return", "study", False),
        Candidate("correction", "study"),
        Candidate("curiosity", "interests"),
    ]
    assert choose(possibilities) == possibilities[2]
    assert choose([possibilities[1]]) is None


def test_only_a_final_question_suppresses_the_text_extra(harness):
    h = harness
    scope, rid, _ = start(h)
    f = h["app"].state.features
    with f.locked(None, scope, owner=h["a_id"]) as (db, user):
        row = db.get(Request, (user.id, rid))
        row.response = "The line was ‘What now?’ and the answer was north."
        assert f.initiative._eligible(db, user, row, scope, f.initiative.clock())
        row.response = "And now?   "
        assert not f.initiative._eligible(db, user, row, scope, f.initiative.clock())


def test_spoken_input_may_have_one_visual_extra_but_no_new_memory(harness):
    from ada.models import Event, RetrievalTrace, SourceVersion

    h = harness
    scope, rid, _ = start(h)
    f = h["app"].state.features
    with f.locked(None, scope, owner=h["a_id"]) as (db, user):
        row = db.get(Request, (user.id, rid))
        event = db.scalar(select(Event).filter_by(owner_id=user.id, request_id=rid, role="user"))
        trace = db.get(RetrievalTrace, (user.id, rid))
        row.spoken_input = {"transcript_id": rid}
        event.trust_class = db.get(SourceVersion, event.id).trust_class = "spoken_unreviewed"
        trace.plan = trace.plan | {"input_trust": "spoken_unreviewed"}
        db.flush()
        assert f.initiative._eligible(db, user, row, scope, f.initiative.clock())
        from ada.said_by import statements

        assert not statements(f, db, user, event.id)
