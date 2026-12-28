from uuid import uuid4

import pytest
from sqlalchemy import select
from test_companion import post, setup_coach, turn

from ada.history_models import HistoryRecord
from ada.work_models import WorkItem


def offer(h, cid, text="I have ten minutes free."):
    rid, _ = turn(h, cid, text)
    response = post(h, cid, rid)
    assert response.status_code == 200
    key = response.json()["reservation_id"]
    if key:
        return post(h, cid, rid, key).json()["offer"]


def send_feedback(h, path, shown, rating, who="a", **values):
    data = {
        "operation_id": str(uuid4()),
        "scope_id": shown["scope_id"],
        "expected_epoch": 0,
        "expected_revision": shown["revision"],
        "expected_sequence": shown["sequence"],
        "expected_work_revision": shown["work_revision"],
        "offer_id": shown["id"],
        "feedback": rating,
        **values,
    }
    return h["client"].post(path + "/events", headers=h[who], json=data)


def test_feedback_requires_own_presented_offer_and_changes_tactic_only(harness):
    h = harness
    cid, _, item, path = setup_coach(h)
    first = offer(h, cid)
    assert first["tactic"] == "step"
    assert send_feedback(h, path, first, "helped", who="b").status_code == 404
    assert send_feedback(h, path, first, "helped", offer_id=str(uuid4())).status_code == 404
    assert send_feedback(h, path, first, "helped", expected_epoch=1).status_code == 410
    assert send_feedback(h, path, first, "helped", expected_revision=2).status_code == 409
    assert send_feedback(h, path, first, "helped", progress="yes").status_code == 422
    key = str(uuid4())
    rating = send_feedback(h, path, first, "unhelpful", operation_id=key)
    assert rating.status_code == 200
    assert send_feedback(h, path, first, "unhelpful", operation_id=key).json() == rating.json()
    assert send_feedback(h, path, first, "helped", operation_id=key).status_code == 409
    assert send_feedback(h, path, first, "helped").status_code == 409
    second = offer(h, cid, "I am stuck on geometry.")
    assert second["tactic"] == "question"
    new = send_feedback(h, path, second, "helped", progress=True).json()
    assert new["counts"]["reported_progress"] == 1 and new["counts"]["rated"] == 2
    with h["sessions"]() as db:
        goal = db.get(WorkItem, (h["a_id"], item))
        assert goal.revision == 1 and goal.status == "planned" and not goal.schedule_id


def test_corrections_remove_prior_contribution_and_bad_timing_holds_only_that_context(harness):
    h = harness
    cid, _, _, path = setup_coach(h)
    first = offer(h, cid)
    bad = send_feedback(h, path, first, "bad_timing").json()
    assert not offer(h, cid)
    assert bad["counts"]["bad_timing"] == 1
    corrected = send_feedback(h, path, first, "helped", corrects=bad["feedback_id"]).json()
    assert corrected["counts"]["helped"] == 1 and corrected["counts"].get("bad_timing", 0) == 0
    assert corrected["feedback_offer_id"] == first["id"]
    assert send_feedback(h, path, first, "dismiss", corrects=bad["feedback_id"]).status_code == 409
    other = offer(h, cid, "Help me with my goal.")
    assert other
    assert (
        send_feedback(h, path, other, "wrong", corrects=corrected["feedback_id"]).status_code == 409
    )
    wrong = send_feedback(h, path, other, "wrong").json()
    assert wrong["reason"] == "correction_pending" and not offer(h, cid, "I am stuck on geometry.")
    assert send_feedback(h, path, other, "helped", corrects=wrong["feedback_id"]).status_code == 200
    with h["sessions"]() as db:
        assert (
            len(
                list(
                    db.scalars(select(HistoryRecord).where(HistoryRecord.kind == "coach_feedback"))
                )
            )
            == 4
        )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Not today.", "held"),
        ("Stop asking about this.", "off"),
        ("I'm ill.", "held"),
        ("That didn't help.", "active"),
    ],
)
def test_clear_owner_followup_and_no_repeated_pressure(harness, text, expected):
    h = harness
    cid, _, _, path = setup_coach(h)
    assert offer(h, cid)
    assert not offer(h, cid, text)
    detail = h["client"].get(path, headers=h["a"]).json()
    assert detail["state"] == expected
    if expected == "active":
        assert detail["feedback"] == "unhelpful"
        assert offer(h, cid, "Help me with my goal.")["tactic"] == "question"
    else:
        assert not offer(h, cid, "I am stuck on geometry.")
    assert text not in str(detail)


def test_silence_is_unknown_and_one_unsuccessful_tactic_does_not_escalate(harness):
    h = harness
    cid, _, _, path = setup_coach(h, tactics=["step"])
    assert offer(h, cid)
    assert not offer(h, cid)
    ask = offer(h, cid, "Help me with my goal.")
    detail = send_feedback(h, path, ask, "unhelpful").json()
    assert detail["counts"]["rated"] == 1
    assert not offer(h, cid, "I am stuck on geometry.")


def test_bad_timing_threshold_is_strict_and_needs_five_ratings():
    from ada.coach_feedback import timing_hold

    assert not timing_hold(1, 5)
    assert not timing_hold(4, 4)
    assert timing_hold(2, 5)


@pytest.mark.parametrize("after_offer", [True, False])
def test_owner_hold_precedes_suppression_by_reply_question(harness, after_offer):
    from ada.models import Request

    h = harness
    cid, _, _, path = setup_coach(h)
    if after_offer:
        assert offer(h, cid)
    rid, _ = turn(h, cid, "Not today." if after_offer else "I'm struggling.")
    with h["sessions"].begin() as db:
        db.get(Request, (h["a_id"], rid)).response = "How can I help?"
    for _ in range(2):
        assert not post(h, cid, rid).json()["reservation_id"]
        state = h["client"].get(path, headers=h["a"]).json()
        assert state["state"] == "held" and state["revision"] == 2
    assert not offer(h, cid, "I am stuck on geometry.")


def test_can_correct_wrong_after_pause_without_reactivating(harness):
    from test_coaching import command

    h = harness
    cid, scope, _, path = setup_coach(h)
    first = offer(h, cid)
    report = send_feedback(h, path, first, "wrong").json()
    pause = command(scope, expected_revision=1, action="pause", settings=None)
    assert h["client"].put(path, headers=h["a"], json=pause).status_code == 200
    result = send_feedback(
        h, path, first, "dismiss", expected_revision=2, corrects=report["feedback_id"]
    )
    assert result.status_code == 200 and result.json()["state"] == "paused"
    assert not result.json()["counts"].get("wrong")
