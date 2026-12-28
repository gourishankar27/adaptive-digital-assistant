from uuid import uuid4

from sqlalchemy import select
from test_coach_feedback import offer, send_feedback
from test_coaching import command
from test_companion import setup_coach

from ada.history_models import HistoryErasure, HistoryRecord
from ada.models import User
from ada.work_models import WorkItem


def bound(scope, **changes):
    return (
        dict(
            operation_id=str(uuid4()),
            scope_id=scope,
            expected_epoch=0,
            expected_sequence=0,
            expected_revision=1,
            expected_work_revision=1,
        )
        | changes
    )


def review(h, path, body, who="a"):
    return h["client"].post(path + "/purge-preview", headers=h[who], json=body)


def confirm(h, path, preview, who="a", **extra):
    return h["client"].post(
        path + "/purge", headers=h[who], json={"preview": preview, "review": "confirm", **extra}
    )


def test_exact_purge_covers_only_coaching_and_fences_stale_writes(harness):
    h = harness
    cid, scope, item, path = setup_coach(h)
    assert (
        h["client"].get("/v1/capabilities", headers=h["a"]).json()["goal_coaching"]
        == "goal_coaching_v1"
    )
    first = offer(h, cid)
    assert send_feedback(h, path, first, "unhelpful").status_code == 200
    assert review(h, path, bound(scope), "b").status_code == 404
    assert review(h, path, bound(str(uuid4()))).status_code == 404
    assert review(h, path, bound(scope, expected_revision=2)).status_code == 409
    assert review(h, path, bound(scope, expected_work_revision=2)).status_code == 409
    assert review(h, path, bound(scope, expected_epoch=1)).status_code == 410
    op = bound(scope)
    preview = review(h, path, op).json()
    assert (
        preview["affected"] == 5 and preview["operation"] == op and "geometry" not in str(preview)
    )
    assert confirm(h, path, preview, review="no").status_code == 422
    assert confirm(h, path, preview, "b").status_code == 404
    assert confirm(h, path, preview | {"affected": 1}).status_code == 409
    assert confirm(h, path, preview | {"preview_hash": "0" * 64}).status_code == 409
    with h["sessions"].begin() as db:
        user = db.get(User, h["a_id"])
        extra = str(uuid4())
        h["app"].state.coaching.history.add(db, user, scope, extra, "unrelated", {"ok": True})
    after = confirm(h, path, preview)
    assert after.status_code == 200
    assert after.json() == h["client"].get(path, headers=h["a"]).json()
    assert after.json()["revision"] == 0 and after.json()["sequence"] == 6
    assert confirm(h, path, preview).status_code == 409
    assert h["client"].put(path, headers=h["a"], json=command(scope)).status_code == 409
    assert send_feedback(h, path, first, "helped").status_code == 409
    with h["sessions"]() as db:
        assert (
            db.get(WorkItem, (h["a_id"], item)).revision == 1
            and db.get(User, h["a_id"]).data_epoch == 0
        )
        assert list(db.scalars(select(HistoryRecord.id))) == [extra]
        assert db.get(HistoryErasure, (h["a_id"], op["operation_id"]))
    assert (
        h["client"]
        .put(
            path,
            headers=h["a"],
            json=command(scope, expected_sequence=6, operation_id=op["operation_id"]),
        )
        .status_code
        == 410
    )


def test_changed_inventory_or_expired_preview_blocks_deletion(harness):
    h = harness
    cid, scope, _, path = setup_coach(h)
    op = bound(scope)
    preview = review(h, path, op).json()
    assert offer(h, cid)
    assert confirm(h, path, preview).json()["detail"] == "coaching_preview_changed"
    preview = review(h, path, op).json()
    h["app"].state.coaching.clock = lambda: preview["issued_at"] + 120001
    assert confirm(h, path, preview).status_code == 409
    assert h["client"].get(path, headers=h["a"]).json()["revision"] == 1
    h["settings"].coaching_enabled = False
    assert review(h, path, op).status_code == 409
    assert h["client"].get("/v1/capabilities", headers=h["a"]).json()["goal_coaching"] == "disabled"
