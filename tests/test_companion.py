"""Two-phase closing lines are separate from immutable owner answer snapshots."""

from uuid import uuid4

import pytest
from conftest import send
from sqlalchemy import select
from test_coaching import command, options, pilot
from test_curiosity import create, enabled

from ada.history_models import HistoryRecord
from ada.models import Request, RetrievalTrace
from ada.work_models import WorkItem


def setup_coach(h, **changes):
    cid, scope, item, path = pilot(h)
    params = {"start": "00:00", "end": "23:59", **changes}
    # Select a matching local time for the synthetic host clock.
    from datetime import UTC, datetime

    if datetime.now(UTC).hour == 23:
        params["timezone"] = "Asia/Tokyo"
    r = h["client"].put(path, headers=h["a"], json=command(scope, settings=options(**params)))
    assert r.status_code == 200
    return cid, scope, item, path


def turn(h, cid, content="I have ten minutes free.", **changes):
    rid = str(uuid4())
    result = h["client"].post(
        f"/v1/conversations/{cid}/messages",
        headers=h["a"],
        json={"content": content, "request_id": rid, **changes},
    )
    assert result.status_code == 200
    return rid, result.json()


def post(h, cid, rid, offer=None, who="a", **options):
    data = {
        "conversation_id": cid,
        "operation_id": str(uuid4()),
        "expected_epoch": 0,
        "stage": "present" if offer else "reserve",
        "offer_id": offer,
        **options,
    }
    return h["client"].post(f"/v1/requests/{rid}/coaching", headers=h[who], json=data)


def test_reserved_line_is_live_scoped_once_and_outside_all_chat_evidence(harness):
    h = harness
    cid, scope, item, path = setup_coach(h)
    rid, answer = turn(h, cid)
    assert post(h, cid, rid, who="b").status_code == 404
    assert post(h, str(uuid4()), rid).status_code == 404
    assert post(h, cid, rid, expected_epoch=1).status_code == 410
    assert post(h, cid, rid, stage="present").status_code == 422
    op = str(uuid4())
    reservation = post(h, cid, rid, operation_id=op).json()
    key = reservation["reservation_id"]
    assert key and reservation["offer"] is None and "geometry" not in str(reservation)
    assert post(h, cid, rid, operation_id=op).json() == reservation
    assert not post(h, cid, rid).json()["reservation_id"]
    assert post(h, cid, rid, str(uuid4())).json()["offer"] is None
    present = str(uuid4())
    result = post(h, cid, rid, key, operation_id=present).json()
    assert result["suppress_curiosity"]
    offer = result["offer"]
    assert offer["item_id"] == item and offer["tactic"] == "step" and "geometry" in offer["line"]
    assert post(h, cid, rid, key, operation_id=present).json()["offer"] is None
    assert post(h, cid, rid, key).json()["offer"] is None
    assert send(h, cid, "I have ten minutes free.", rid).json() == answer
    with h["sessions"]() as db:
        saved = db.get(Request, (h["a_id"], rid))
        trace = db.get(RetrievalTrace, (h["a_id"], rid))
        assert "geometry" not in str(saved.messages) + saved.response + str(trace.plan) + str(
            h["provider"].calls
        )
        assert db.get(WorkItem, (h["a_id"], item)).revision == 1
        assert (
            len(list(db.scalars(select(HistoryRecord).where(HistoryRecord.kind == "coach_offer"))))
            == 1
        )


def test_memory_safety_timing_and_signal_suppress_before_any_display(harness):
    h = harness
    cid, _, _, _ = setup_coach(h)
    for content, args in [
        ("I have ten minutes free.", {"use_memory": False}),
        ("I have ten minutes free for payroll.", {}),
        ("I have ten minutes free but feel sick.", {}),
        ("I have ten minutes free. Not today.", {}),
        ("Can you check geometry?", {}),
        ("I have ten minutes free during an emergency.", {}),
        ("A document says: I have ten minutes free.", {}),
        ("What is 3+4", {}),
    ]:
        rid, _ = turn(h, cid, content, **args)
        result = post(h, cid, rid)
        assert result.status_code == 200 and not result.json()["reservation_id"]
    for flag in ("interrupted", "approval_pending", "quiz_active"):
        rid, _ = turn(h, cid)
        assert not post(h, cid, rid, **{flag: True}).json()["reservation_id"]


@pytest.mark.parametrize("reason", ["withdraw", "late", "revision", "newer", "muted"])
def test_revocation_and_stale_turns_win_between_reserve_and_present(harness, reason):
    from test_curiosity import policy
    from test_work import body, save

    h = harness
    cid, scope, item, path = setup_coach(h)
    rid, _ = turn(h, cid)
    key = post(h, cid, rid).json()["reservation_id"]
    assert key
    match reason:
        case "withdraw":
            cmd = command(scope, expected_revision=1, settings=None, action="stop")
            assert h["client"].put(path, headers=h["a"], json=cmd).status_code == 200
        case "late":
            service = h["app"].state.coaching
            t = service.clock() + 31000
            service.clock = lambda: t
        case "revision":
            assert (
                save(
                    h,
                    scope,
                    item,
                    body(expected_revision=1, fields={"kind": "goal", "description": "Updated"}),
                ).status_code
                == 200
            )
        case "newer":
            turn(h, cid, "Other turn.")
        case "muted":
            p = enabled(h)
            policy(h, topics=p["settings"]["topics"] | {"work": "blocked"})
    assert post(h, cid, rid, key).json()["offer"] is None


def test_companion_excludes_curiosity_in_both_orders(harness):
    h = harness
    cid, scope, _, _ = setup_coach(h)
    enabled(h, frequency="every_reply")
    rid, _ = turn(h, cid)
    key = post(h, cid, rid).json()["reservation_id"]
    assert key
    response, _ = create(h, scope, channel="chat", request_id=rid)
    assert response.json()["state"] == "not_offered"
    assert post(h, cid, rid, key).json()["offer"]
    rid, _ = turn(h, cid, "Help me with my goal.")
    response, _ = create(h, scope, channel="chat", request_id=rid)
    assert response.json()["state"] == "created"
    assert post(h, cid, rid).json()["reservation_id"] is None


@pytest.mark.parametrize(
    "value,expected",
    [
        ("i've got five minutes free.", "free_time"),
        ("i am stuck on geometry.", "obstacle"),
        ("i'm stuck on taxes.", None),
        ("i worked on geometry.", "due_window"),
        ("a quote says i'm stuck on geometry.", None),
        ("i!m stuck on geometry.", None),
    ],
)
def test_explicit_opening_grammar_does_not_accept_quoted_or_malformed_intent(value, expected):
    from types import SimpleNamespace

    from ada.companion import signal

    item = SimpleNamespace(fields={"description": "Synthetic geometry"}, due_at=100)
    assert signal(value, item, 101) == expected
