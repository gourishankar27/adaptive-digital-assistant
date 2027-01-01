"""Bind a desktop preview to the statement, space, clock and target it showed."""

import re
from typing import Literal
from uuid import UUID, uuid5

from pydantic import BaseModel
from sqlalchemy import select

from ada.features import FeatureWrite, require
from ada.history_models import HistoryRecord
from ada.memory import owned_scope
from ada.models import Conversation, Event, Request
from ada.outreach import holds
from ada.promises import parse
from ada.records import Records
from ada.said_by import typed_turn

DIRECT = re.compile(
    r"^(?:please |(?:can|could|would) you )?(?:remind me\b|set (?:a |an? \w+ )?reminder\b)", re.I
)


class Ask(FeatureWrite):
    scope_id: UUID


class Review(BaseModel):
    kind: Literal["none", "direct", "promise"] = "none"
    source_id: UUID | None = None
    decision_id: UUID | None = None
    schedule_id: UUID | None = None


def statement(f, db, user, scope, rid):
    row = db.execute(
        select(Request, Event)
        .join(Conversation, Request.conversation_id == Conversation.id)
        .join(Event, (Event.request_id == Request.id) & (Event.conversation_id == Conversation.id))
        .where(
            Request.owner_id == user.id,
            Request.id == rid,
            Request.status == "completed",
            Conversation.owner_id == user.id,
            Conversation.scope_id == scope,
            Event.owner_id == user.id,
            Event.role == "user",
            Event.trust_class == "user_explicit",
        )
    ).first()
    require(row, 404, "no_turn")
    r, event = row
    if not typed_turn(f, db, user, r) or not 0 <= f.initiative.clock() - r.finished_at < 86400000:
        return r, event, "none"
    text = event.content.strip()
    if DIRECT.match(text) and len(text) <= 1000 and "\n" not in text:
        return r, event, "direct"
    return r, event, "promise" if parse(text) else "none"


def target(scope, rid):
    return uuid5(UUID(scope), "desktop-reminder:" + rid)


def fence(f, db, user, scope, definition, approval):
    if not approval:
        return
    require(f and f.settings.scheduler_enabled, 409, "scheduling_disabled")
    owned_scope(db, user.id, scope)
    state = f.require(db, user, scope, "scheduling", revision=approval.revision)
    _, row, clock = f.time.get(db, user, state.home_id)
    require(
        state.epoch == approval.epoch
        and row
        and row.revision == approval.clock_revision
        and clock.zone == definition.timezone
        and definition.kind == "reminder",
        409,
        "schedule_review_changed",
    )
    if approval.commitment:
        f.commitments.fence(db, user, scope, definition, approval)
    if approval.request_id:
        rid = str(approval.request_id)
        _, _, kind = statement(f, db, user, scope, rid)
        require(
            kind == "direct"
            and approval.schedule_id == target(scope, rid)
            and approval.expected_generation == 0,
            409,
            "schedule_review_changed",
        )


def allows_promise(f, db, user):
    if not f.settings.outreach_enabled:
        return False
    key = str(uuid5(UUID(user.id), f"ada:mode:{user.data_epoch}"))
    row = db.get(HistoryRecord, (user.id, key))
    if not row or row.kind != "mode_control" or row.quarantined:
        return False
    owned_scope(db, user.id, row.scope_id)
    cfg = f.history.read(db, user, row.scope_id, row)
    now = f.initiative.clock()
    return (
        cfg["enabled"]
        and not cfg["paused"]
        and cfg.get("focus_until", 0) <= now
        and "promise" not in holds(cfg, now)
    )


def sentence_routes(api, f, auth):
    @api.post("/v1/requests/{request_id}/reminder-review", response_model=Review)
    def review(request_id: UUID, body: Ask, principal=auth):
        sid, rid, op = str(body.scope_id), str(request_id), str(body.operation_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "scheduling", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            r, event, kind = statement(f, db, user, sid, rid)
            if kind == "direct":
                return Review(kind=kind, source_id=event.id, schedule_id=target(sid, rid))
            if kind != "promise" or not allows_promise(f, db, user):
                return Review()
            g = f.initiative
            topic = str(uuid5(UUID(sid), "promise:" + event.id))
            claim = g.reserve(db, user, r, sid, "followup", topic, op)
            if not claim or not g.authorize(db, user, r, sid, "followup", claim, op):
                return Review()
            record = Records(f.history, db, user, sid).find("decision", rid)
            return Review(kind=kind, source_id=event.id, decision_id=record.id)
