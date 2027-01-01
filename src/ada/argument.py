"""One decision, at most two independently verified owner passages. No stored argument."""

from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import exists, select

from ada.coaching import local
from ada.errors import ServiceError
from ada.evidence import content_hash
from ada.history_models import HistoryRecord
from ada.long_voice import LongVoiceInput
from ada.memory import owned_scope
from ada.models import Claim, Conversation, Event, Request, Source, SourceVersion
from ada.study import changed, invalid
from ada.voice_models import VoiceInput
from ada.work_contracts import WorkInput


class FindEvidence(WorkInput):
    conversation_id: UUID
    timezone: str = Field(min_length=1, max_length=80)
    query: str = Field(default="", max_length=80, repr=False)


class Span(WorkInput):
    version_id: UUID
    start: int = Field(strict=True, ge=0, le=3999)
    end: int = Field(strict=True, ge=1, le=4000)
    content_hash: str = Field(pattern="^[a-f0-9]{64}$")


class Quotation(Span):
    quote: str = Field(repr=False)
    date: str
    timezone: str
    request_id: UUID
    origin: Literal["typed_owner"] = "typed_owner"


class EvidenceList(WorkInput):
    items: list[Quotation]


class Decision(WorkInput):
    conversation_id: UUID
    timezone: str = Field(min_length=1, max_length=80)
    decision: str = Field(min_length=1, max_length=400, repr=False)
    tradeoff: Literal["time", "cost", "reversibility"]
    challenge: Span | None = None
    support: Span | None = None


class Withdrawal(WorkInput):
    conversation_id: UUID
    version_id: UUID
    operation_id: UUID
    expected_epoch: int = Field(strict=True, ge=0)
    review: Literal["confirm"]


class Argument(WorkInput):
    objection: str = Field(repr=False)
    uncertainty: str
    counterpoint: str
    challenge: Quotation | None = None
    support: Quotation | None = None


def eligible(owner, scope, cid, now):
    v = SourceVersion
    from ada.memory_visibility import visible

    return (
        select(v, Event)
        .join(Source, Source.id == v.source_id)
        .join(Event, Event.id == Source.event_id)
        .join(Request, (Request.owner_id == Event.owner_id) & (Request.id == Event.request_id))
        .where(
            v.owner_id == owner,
            v.scope_id == scope,
            v.trust_class == "user_explicit",
            visible(v.owner_id, v.id, "memory_source"),
            v.created_at <= now,
            Source.owner_id == owner,
            Source.scope_id == scope,
            Source.kind == "chat_event",
            Source.conversation_id == cid,
            Source.created_at <= now,
            Event.owner_id == owner,
            Event.conversation_id == cid,
            Event.role == "user",
            Event.trust_class == "user_explicit",
            Event.created_at == v.created_at,
            Event.content == v.content,
            Event.id == v.id,
            Request.status == "completed",
            Request.conversation_id == cid,
            Request.finished_at <= now,
            Request.spoken_input.is_(None),
            ~exists().where(VoiceInput.owner_id == owner, VoiceInput.request_id == Request.id),
            ~exists().where(
                LongVoiceInput.owner_id == owner, LongVoiceInput.request_id == Request.id
            ),
            ~exists().where(
                HistoryRecord.owner_id == owner,
                HistoryRecord.kind == "debate_exclusion",
                HistoryRecord.anchor == v.id,
            ),
            ~exists().where(
                Claim.owner_id == owner,
                Claim.source_version_id == v.id,
                Claim.status == "superseded",
            ),
        )
    )


def extract(v, event, tz, start, end):
    if (
        not 0 <= start < end <= len(v.content)
        or end - start > 480
        or content_hash(v.content) != v.content_hash
    ):
        changed()
    return Quotation(
        version_id=v.id,
        start=start,
        end=end,
        content_hash=v.content_hash,
        quote=v.content[start:end],
        date=local(event.created_at, tz).isoformat(),
        timezone=tz,
        request_id=event.request_id,
    )


def respond(owner, scope, p, s, b):
    with s.sessions.begin() as db:
        if db.bind.dialect.name == "sqlite" and isinstance(b, Withdrawal):
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        u = s.scheduler._owner(db, owner, p)
        owned_scope(db, owner, scope, lock=True)
        if not s.settings.debate:
            raise ServiceError(409, "source_disabled")
        cid = str(b.conversation_id)
        if not db.scalar(select(Conversation.id).filter_by(id=cid, owner_id=owner, scope_id=scope)):
            raise ServiceError(404, "history_not_found")
        now = s.clock()
        query = eligible(owner, scope, cid, now)
        if isinstance(b, Withdrawal):
            if b.expected_epoch != u.data_epoch:
                raise ServiceError(410, "history_erased")
            v = db.scalar(query.where(SourceVersion.id == str(b.version_id)))
            if not v or db.get(HistoryRecord, (owner, str(b.operation_id))):
                changed()
            s.history.add(
                db,
                u,
                scope,
                b.operation_id,
                "debate_exclusion",
                {"reason": "withdrawn"},
                anchor=v.id,
            )
            return EvidenceList(items=[])
        try:
            local(now, b.timezone)
        except ValueError:
            invalid()
        if isinstance(b, FindEvidence):
            if b.query:
                query = query.where(SourceVersion.content.contains(b.query, autoescape=True))
            rows = db.execute(
                query.order_by(SourceVersion.created_at.desc(), SourceVersion.id).limit(16)
            )
            items = []
            for v, event in rows:
                start = max(0, v.content.find(b.query) - 80) if b.query else 0
                items.append(extract(v, event, b.timezone, start, min(len(v.content), start + 480)))
            return EvidenceList(items=items)

        def resolve(span):
            if not span:
                return None
            row = db.execute(query.where(SourceVersion.id == str(span.version_id))).first()
            if not row or row[0].content_hash != span.content_hash:
                changed()
            return extract(*row, b.timezone, span.start, span.end)

        if not b.decision.strip() or not b.decision.isprintable():
            invalid()
        if b.challenge and b.support and b.challenge.version_id == b.support.version_id:
            changed()
        challenge, support = resolve(b.challenge), resolve(b.support)
        objection, counter = {
            "cost": (
                "A smaller trial could answer the same question before committing the full budget. What loss could you tolerate?",
                "Waiting may cost more than the trial saves. Compare both totals.",
            ),
            "time": (
                "What existing commitment would have to slip? Test the shortest useful version first.",
                "Delay may close a real opportunity. Check whether the deadline is fixed.",
            ),
            "reversibility": (
                "Which part would be hardest to undo? Define a stop condition and a reversible first step.",
                "A firm commitment can remove uncertainty for others. Check who is relying on it.",
            ),
        }[b.tradeoff]
        return Argument(
            objection=f"Before you decide on “{b.decision}” — {objection}",
            counterpoint=counter,
            uncertainty="You selected these passages. Their relevance today is uncertain."
            if challenge or support
            else "No dated owner evidence selected. This is a hypothetical objection.",
            challenge=challenge,
            support=support,
        )
