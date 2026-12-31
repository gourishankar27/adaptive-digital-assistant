"""A possible commitment is an editable view over one owner event."""

import re
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends
from fastapi import Request as HttpRequest
from pydantic import Field, StrictStr
from sqlalchemy import select

from ada.calendar_ask import one_call
from ada.errors import ServiceError
from ada.evidence import content_hash
from ada.models import Conversation, Event, Request, Source, SourceVersion
from ada.outreach import DAY, holds
from ada.proposal_contracts import SourcePin
from ada.providers import ProviderError
from ada.reminder_ask import Nothing
from ada.tools import Arguments, ToolSpec
from ada.work_contracts import WorkInput
from ada.work_models import WorkItem

HINT = re.compile(
    r"\bI(?:['\u2019]ll| will| need to| have to| must|['\u2019]m going to| am going to|"
    r"['\u2019]ve got to| promised)\b",
    re.I,
)
POLICY = """The owner tapped a message of theirs to turn it into a task. Find the one thing in it that
the owner says they need to, have to, must, will, are going to or promised to do.
If there is one, call note_commitment once. Feelings, reasons and other remarks around it
do not matter. Copy the words exactly as written:
- action: from the verb to the end of that thought, with the person and time if they are there.
- person: a name or person in the action. when: the time words in the action. Leave either
  out if it is not there.
Examples:
"Ugh, I have to email Ana the form by Tuesday." -> action "email Ana the form by Tuesday",
person "Ana", when "by Tuesday"
"I'm going to see my uncle tomorrow, he moved." -> action "see my uncle tomorrow",
person "my uncle", when "tomorrow"
Reply only with: none
when it is undecided (maybe, probably, if), a figure of speech ("I have to say"), something
the owner wants from you, what another person will do, or a list of several different tasks.
"""


class Commitment(Arguments):
    action: StrictStr = Field(min_length=2, max_length=300)
    person: StrictStr | None = Field(default=None, max_length=80)
    when: StrictStr | None = Field(default=None, max_length=80)


NOTE = ToolSpec(
    "note_commitment", "note-commitment-v1", "Note one commitment.", Commitment, Nothing, 64, 1, 30
)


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


def possible(text):
    """The cheap check before a model call. It also bounds what one tap can send."""
    return len(text) <= 1000 and "?" not in text and bool(HINT.search(text))


def notice(provider, text):
    """Only exact words of the owner's own message can become the suggestion."""
    picked = one_call(provider, POLICY, text, NOTE, missing)
    action = picked.action.strip().rstrip(".!")
    if not action or action not in text:
        missing()
    return (
        action,
        *(part if part and part in text else None for part in (picked.person, picked.when)),
    )


def review(service, owner, scope, p, source):
    row = owned(service, owner, scope, p, source)
    result = parse(row[1])
    if not result:
        if service.reader is None or not possible(row[1]):
            missing()
        if not service.capacity.acquire(blocking=False):
            raise ServiceError(503, "generation_capacity_busy")
        try:
            result = notice(service.reader, row[1])
        except (ProviderError, ValueError, KeyError, TypeError):
            raise ServiceError(503, "outreach_unavailable") from None
        finally:
            service.capacity.release()
        # Consent, deletion and sign-in may have changed while the model was reading.
        if owned(service, owner, scope, p, source) != row:
            missing()
    card, _ = row
    action, person, when = result
    return PromiseCard(**card, action=action, person=person, when_text=when)


def owned(service, owner, scope, p, source):
    """The fixed part of the card and the owner's words, checked in one short transaction."""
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
        card = dict(
            scope_id=scope,
            event_id=event.id,
            request_id=event.request_id,
            item_id=item,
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
        return card, event.content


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
