"""A possible commitment is an editable view over one owner event."""

import re
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends
from fastapi import Request as HttpRequest
from pydantic import Field
from sqlalchemy import select

from ada.errors import ServiceError
from ada.evidence import content_hash
from ada.models import Conversation, Event, Request, Source, SourceVersion
from ada.outreach import DAY, holds
from ada.proposal_contracts import SourcePin
from ada.work_contracts import WorkInput
from ada.work_models import WorkItem


class PromiseCard(WorkInput):
    scope_id: UUID
    event_id: UUID
    request_id: UUID
    item_id: UUID
    action: str = Field(repr=False)
    person: str | None = Field(repr=False)
    when_text: str | None = Field(repr=False)
    prompt: str
    pin: SourcePin


def parse(text):
    match = re.fullmatch(
        r"I(?: will|'ll|’ll| promise to) ((?:call|text|email|meet|send|finish|review|read|write|study|practice|submit|visit|pay|return|bring|buy|check|help|pick up) [\w][\w :\-]{0,260})[.!]?",
        text,
        re.I,
    )
    if not match:
        return None
    action = match[1]
    if re.search(
        r"\b(if|or|unless|maybe|later on if|might|not|except|possibly|would|but|depending|probably|suppose|pretend|hypothetically|instead|perhaps|and|because)\b",
        action,
        re.I,
    ):
        return None
    who = re.match(r"(?:call|text|email|meet|send|visit|pay|help) ([A-Z][a-zA-Z-]+)\b", action)
    when = re.search(
        r"\b((?:by|at|on|before) [\w: -]+|(?:tomorrow|tonight|today)(?: [\w: -]+)?)$", action, re.I
    )
    return action, who[1] if who else None, when[1] if when else None


def missing():
    raise ServiceError(404, "outreach_missing")


def review(service, owner, scope, p, source):
    with service.authority(owner, scope, p) as (db, user, key, m, cfg):
        now = service.clock()
        if (
            not cfg["enabled"]
            or cfg["paused"]
            or cfg.get("focus_until", 0) > now
            or "promise" in holds(cfg, now)
        ):
            missing()
        item = uuid5(UUID(scope), "promise:" + source)
        if db.get(WorkItem, (owner, str(item))):
            missing()
        row = db.execute(
            select(SourceVersion, Event, Conversation.personality_snapshot)
            .select_from(SourceVersion)
            .join(Source, Source.id == SourceVersion.source_id)
            .join(Event, Event.id == Source.event_id)
            .join(Conversation, Conversation.id == Event.conversation_id)
            .join(Request, (Request.owner_id == owner) & (Request.id == Event.request_id))
            .where(
                SourceVersion.id == source,
                SourceVersion.owner_id == owner,
                SourceVersion.scope_id == scope,
                SourceVersion.created_at <= now,
                SourceVersion.created_at > now - DAY,
                SourceVersion.trust_class == "user_explicit",
                Source.kind == "chat_event",
                Source.scope_id == scope,
                Source.owner_id == owner,
                Event.owner_id == owner,
                Event.role == "user",
                Event.trust_class == "user_explicit",
                Event.created_at <= now,
                Request.status == "completed",
                Conversation.owner_id == owner,
                Conversation.scope_id == scope,
            )
        ).first()
        if not row:
            missing()
        version, event, personality = row
        if event.content != version.content or content_hash(event.content) != version.content_hash:
            missing()
        result = parse(event.content)
        if not result:
            missing()
        action, person, when = result
        return PromiseCard(
            scope_id=scope,
            event_id=event.id,
            request_id=event.request_id,
            item_id=item,
            action=action,
            person=person,
            when_text=when,
            prompt="Review this possible commitment?"
            if personality.get("style") == "formal"
            else "Want to keep track of this?",
            pin=SourcePin(
                source_version_id=source,
                version=version.version,
                content_hash=version.content_hash,
                span_start=0,
                span_end=len(version.content),
            ),
        )


def promise_router(service, current_user, errors):
    r = APIRouter(tags=["outreach"])

    @r.get(
        "/v1/scopes/{scope_id}/outreach/promises/{source_id}",
        response_model=PromiseCard,
        responses=errors(401, 404, 409, 410, 422, 503),
    )
    def suggest(
        scope_id: UUID, source_id: UUID, request: HttpRequest, owner: str = Depends(current_user)
    ):
        return review(service, owner, str(scope_id), request.scope["ada.principal"], str(source_id))

    return r
