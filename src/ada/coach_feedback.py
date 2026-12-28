"""Owner observations only. Helpfulness, timing and actual progress stay distinct."""

from collections import Counter
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import aliased

from ada.coaching_contracts import Feedback
from ada.errors import ServiceError
from ada.history_models import HistoryRecord as Record
from ada.models import Request
from ada.proposals import fingerprint
from ada.work_models import WorkItem


def timing_hold(bad, rated):
    return rated >= 5 and 5 * bad > rated


def records(coach, db, user, row, work_revision):
    """Reconstruct from current leaves. A newer correction removes the earlier vote."""
    successor = aliased(Record)
    newer = (
        select(successor.id)
        .where(
            successor.owner_id == Record.owner_id,
            successor.kind == "coach_feedback",
            successor.group_id == row.id,
            successor.anchor == Record.id,
        )
        .exists()
    )
    query = (
        select(Record)
        .where(
            Record.owner_id == user.id,
            Record.scope_id == row.scope_id,
            Record.group_id == row.id,
            Record.kind == "coach_feedback",
            ~newer,
        )
        .order_by(Record.created_at.desc(), Record.id.desc())
        .limit(256)
    )
    for event in db.scalars(query):
        data = coach.history.read(db, user, row.scope_id, event)
        if data["work_revision"] == work_revision:
            yield data | {"id": event.id, "at": event.created_at}


def counts(rows):
    result = Counter()
    for r in rows:
        result[r["feedback"]] += 1
        if r["feedback"] in {"helped", "unhelpful", "bad_timing"}:
            result["rated"] += 1
            result[f"{r['context']}.{r['tactic']}.rated"] += 1
        if r["progress"]:
            result["reported_progress"] += 1
    return dict(result)


def describe(coach, db, user, row, item, detail):
    if not row or row.quarantined or detail.reason == "goal_changed":
        return detail
    entries = list(records(coach, db, user, row, item.revision))
    last = db.scalar(
        select(Record)
        .where(
            Record.owner_id == user.id, Record.group_id == row.id, Record.kind == "coach_present"
        )
        .order_by(Record.created_at.desc(), Record.id.desc())
        .limit(1)
    )
    if last:
        preview = coach.history.read(db, user, item.scope_id, last)
        if preview["work_revision"] == item.revision:
            detail.last_tactic = preview["tactic"]
    if entries:
        from uuid import UUID

        report = entries[0]
        detail.feedback = report["feedback"]
        detail.feedback_id = UUID(report["id"])
        detail.feedback_offer_id = UUID(report["offer_id"])
        detail.counts = counts(entries)
        if detail.state == "active" and any(e["feedback"] == "wrong" for e in entries):
            detail.state, detail.reason = "paused", "correction_pending"
    return detail


def tactic(coach, db, user, row, terms, context):
    entries = list(records(coach, db, user, row, terms["work_revision"]))
    if any(e["feedback"] == "wrong" for e in entries):
        return None
    matching = [e for e in entries if e["context"] == context and e["revision"] == row.revision]
    samples = counts(matching)
    if timing_hold(samples.get("bad_timing", 0), samples.get("rated", 0)):
        return None
    if matching and matching[0]["feedback"] in ("dismiss", "bad_timing"):
        return None
    allowed = list(terms["settings"]["tactics"])
    if entries and entries[0]["feedback"] == "unhelpful":
        allowed = [key for key in allowed if key != entries[0]["tactic"]]
    if not allowed:
        return None
    scores = Counter()
    for e in matching:
        scores[e["tactic"]] += int(e["feedback"] == "helped") - int(e["feedback"] == "unhelpful")
    return max(allowed, key=lambda key: scores[key])


def record(coach, db, user, item, body):
    coach._check(db, user, item, body)
    row, terms = coach._agreement(db, user, item)
    if (
        not row
        or row.quarantined
        or terms["state"] == "off"
        or terms["work_revision"] != item.revision
        or row.revision != body.expected_revision
    ):
        raise ServiceError(409, "coaching_revision_changed")
    offer = db.get(Record, (user.id, str(body.offer_id)))
    if not offer or offer.kind != "coach_offer" or offer.group_id != row.id or offer.quarantined:
        raise ServiceError(404, "coaching_not_found")
    seen = db.scalar(
        select(Record).where(
            Record.owner_id == user.id,
            Record.kind == "coach_present",
            Record.anchor == offer.anchor,
            Record.group_id == row.id,
            Record.quarantined.is_(False),
        )
    )
    if not seen:
        raise ServiceError(404, "coaching_not_found")
    shown = coach.history.read(db, user, item.scope_id, seen)
    if (
        shown["offer_id"] != offer.id
        or shown["work_revision"] != item.revision
        or (shown["revision"] != row.revision and not body.corrects)
    ):
        raise ServiceError(409, "coaching_revision_changed")
    key = str(body.operation_id)
    binding = fingerprint({"feedback": body.model_dump(mode="json"), "item": item.id})
    old = db.get(Record, (user.id, key))
    if old:
        if (
            old.kind != "coach_feedback"
            or old.group_id != row.id
            or coach.history.read(db, user, item.scope_id, old)["binding"] != binding
        ):
            raise ServiceError(409, "coaching_operation_reused")
        return
    anchor = offer.id
    if body.corrects:
        parent = db.get(Record, (user.id, str(body.corrects)))
        if (
            not parent
            or parent.kind != "coach_feedback"
            or parent.group_id != row.id
            or coach.history.read(db, user, item.scope_id, parent)["offer_id"] != offer.id
        ):
            raise ServiceError(409, "coaching_revision_changed")
        anchor = parent.id
    if db.scalar(
        select(Record.id).where(
            Record.owner_id == user.id, Record.kind == "coach_feedback", Record.anchor == anchor
        )
    ):
        raise ServiceError(409, "coaching_revision_changed")
    data = {k: shown[k] for k in ("tactic", "context", "offer_id", "revision", "work_revision")}
    data.update(
        feedback=body.feedback,
        binding=binding,
        progress=body.progress or body.feedback == "progress",
    )
    coach.history.add(
        db,
        user,
        item.scope_id,
        key,
        "coach_feedback",
        data,
        anchor=anchor,
        group=row.id,
        at=coach.clock(),
    )


def feedback(coach, owner, key, body, principal):
    with coach.sessions.begin() as db:
        user = coach._owner(db, owner, principal)
        item = coach.work._item(db, owner, key)
        record(coach, db, user, item, body)
        return coach._detail(db, user, item, *coach._agreement(db, user, item))


RESPONSES = {
    "that helped": "helped",
    "helped": "helped",
    "that didn't help": "unhelpful",
    "didn't help": "unhelpful",
    "that did not help": "unhelpful",
    "bad timing": "bad_timing",
    "that's wrong": "wrong",
    "that's not right": "wrong",
    "i did it": "progress",
    "not today": "not_today",
    "i'm ill": "not_today",
    "i'm struggling": "not_today",
    "i'm sick": "not_today",
    "stop asking about this": "stop",
    "pause coaching": "pause",
}


def receive_reply(coach, db, user, conv, request, text, at):
    """Only a clear standalone reply to this conversation's immediately prior offer."""
    reply = RESPONSES.get(text.replace("’", "'").rstrip(".!"))
    if not reply:
        return False
    prior = db.scalar(
        select(Record)
        .join(Request, (Request.id == Record.anchor) & (Request.owner_id == Record.owner_id))
        .where(
            Record.kind == "coach_present",
            Record.owner_id == user.id,
            Record.scope_id == conv.scope_id,
            Request.conversation_id == conv.id,
            Request.status == "completed",
            Request.base_revision == request.base_revision - 1,
            Record.quarantined.is_(False),
        )
    )
    if reply == "not_today" and text.replace("’", "'").rstrip(".!") in {
        "i'm struggling",
        "i'm ill",
        "i'm sick",
    }:
        from ada.coaching import tomorrow

        for policy in db.scalars(
            select(Record).where(
                Record.owner_id == user.id,
                Record.scope_id == conv.scope_id,
                Record.kind == "coach_policy",
                Record.quarantined.is_(False),
            )
        ):
            terms = coach.history.read(db, user, conv.scope_id, policy)
            if terms["state"] != "active" or terms["agreed_at"] > request.created_at:
                continue
            until = tomorrow(request.created_at, terms["settings"]["timezone"])
            if until > (terms["hold_until"] or 0):
                terms.update(hold_until=until, last_operation=None)
                coach.history.replace(db, user, conv.scope_id, policy, terms)
        return True
    if not prior or not 0 <= at - prior.created_at <= 600000:
        return True
    row = db.get(Record, (user.id, prior.group_id))
    if not row or row.kind != "coach_policy" or row.quarantined:
        return True
    item = db.get(WorkItem, (user.id, row.anchor))
    shown = coach.history.read(db, user, conv.scope_id, prior)
    if (
        not item
        or item.scope_id != conv.scope_id
        or item.revision != shown["work_revision"]
        or row.revision != shown["revision"]
    ):
        return True
    if reply in {"not_today", "pause", "stop"}:
        from ada.coaching import tomorrow

        terms = coach.history.read(db, user, item.scope_id, row)
        terms["last_operation"] = None
        if reply == "not_today":
            terms["hold_until"] = max(
                terms["hold_until"] or 0, tomorrow(at, terms["settings"]["timezone"])
            )
        else:
            terms["state"] = "off" if reply == "stop" else "paused"
        coach.history.replace(db, user, item.scope_id, row, terms)
    elif not db.scalar(
        select(Record.id).where(
            Record.owner_id == user.id,
            Record.kind == "coach_feedback",
            Record.anchor == shown["offer_id"],
        )
    ):
        record(
            coach,
            db,
            user,
            item,
            Feedback(
                operation_id=uuid4(),
                scope_id=conv.scope_id,
                expected_epoch=user.data_epoch,
                expected_sequence=coach.sequence(db, user),
                expected_revision=row.revision,
                expected_work_revision=item.revision,
                offer_id=shown["offer_id"],
                feedback=reply,
            ),
        )
    return True
