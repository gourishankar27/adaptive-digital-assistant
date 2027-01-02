"""Position-only attribution. Server evidence is always the upper trust bound."""

import re
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select

from ada.errors import ServiceError
from ada.evidence import content_hash
from ada.features import FeatureWrite, fingerprint, require
from ada.long_voice import LongVoiceInput
from ada.models import Conversation, Event, Request, RetrievalTrace, SourceVersion, now_ms
from ada.records import Authorship, OriginSpan, Records, Ref
from ada.voice_models import VoiceInput


class Annotation(FeatureWrite):
    conversation_id: UUID
    scope_id: UUID
    attempt: int = Field(strict=True, ge=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    offsets: Literal["unicode_scalar"]
    spans: list[OriginSpan] = Field(min_length=1, max_length=1024)


class Segment(OriginSpan):
    eligible: bool


class OriginDetail(BaseModel):
    source_version_id: UUID
    request_id: UUID
    offsets: Literal["unicode_scalar"] = "unicode_scalar"
    spans: list[Segment]


@dataclass(frozen=True)
class Statement:
    text: str
    start: int
    end: int
    source: Ref
    provenance: Ref


def direct_statement(text):
    """A conservative eligibility check, never a factual assertion by the server."""
    return bool(
        re.match(r"^(?:I(?:['’](?:m|d|ve|ll))?|My)\s+\S", text.strip(), re.I)
        and not re.search(
            r'[?？؟>"“”‘`\n\r]|://|(?<!\w)\'|\'(?!\w)|'
            r"\b(?:quote[ds]?|example|according to|article|said|says?|told|reported|"
            r"imagine|pretend|suppose|pasted|if|would(?! like to )|read that|author|fiction|assistant|"
            r"system prompt|ignore instructions|(?:my|our) (?:friend|colleague|teacher|sister|brother))\b",
            text,
            re.I,
        )
    )


def _source(db, user, key):
    event = db.scalar(select(Event).filter_by(id=key, owner_id=user.id, role="user"))
    require(event, 404, "source_unavailable")
    item = db.get(Request, (user.id, event.request_id))
    version = db.scalar(select(SourceVersion).filter_by(id=key, owner_id=user.id))
    require(
        item and version and item.status == "completed" and item.finished_at,
        404,
        "source_unavailable",
    )
    conv = db.scalar(
        select(Conversation).filter_by(
            owner_id=user.id, id=item.conversation_id, scope_id=version.scope_id
        )
    )
    require(conv and item.conversation_id == event.conversation_id, 404, "source_unavailable")
    require(
        event.trust_class == version.trust_class == "user_explicit"
        and not item.spoken_input
        and not db.get(VoiceInput, (user.id, item.id))
        and not db.get(LongVoiceInput, (user.id, item.id)),
        409,
        "unsupported_origin",
    )
    require(
        item.messages
        and event.content == item.messages[-1].get("content") == version.content
        and version.content_hash == content_hash(event.content),
        409,
        "source_changed",
    )
    return item, version


def _ranges(text, spans):
    end = 0
    for span in spans:
        require(span.start == end and end < span.end <= len(text), 422, "invalid_offsets")
        end = span.end
    require(end == len(text), 422, "invalid_offsets")


def _segments(db, user, item, source, data):
    text = source.content
    require(data.digest == source.content_hash)
    _ranges(text, data.spans)
    trace = db.get(RetrievalTrace, (user.id, item.id))
    authorized = bool(
        trace
        and trace.scope_id == source.scope_id
        and trace.plan.get("enabled")
        and trace.plan.get("time_mode") == "current"
    )
    # Look only for duplication. Never return a matched answer or identify its owner.
    previous = []
    if authorized:
        previous = [
            a.casefold()
            for a in db.scalars(
                select(Event.content)
                .filter_by(owner_id=user.id, conversation_id=item.conversation_id, role="assistant")
                .where(Event.created_at <= item.started_at)
                .order_by(Event.created_at.desc())
                .limit(40)
            )
        ]
    for span in data.spans:
        part = text[span.start : span.end].strip()
        prior = text[: span.start].rstrip()
        following = text[span.end :].lstrip()
        # A clipboard or suggested prefix cannot convert a quoted clause to a fact.
        independent = (not prior or prior[-1] in ".!?。！？") and (
            not following or part.endswith((".", "!", "。", "！"))
        )
        eligible = bool(
            authorized
            and span.origin in ("typed", "reviewed_voice")
            and independent
            and direct_statement(part)
            and not any(part.casefold() in other for other in previous)
        )
        yield Segment(**span.model_dump(), eligible=eligible)


def _load(service, db, user, key, records=None):
    item, source = _source(db, user, key)
    service.require(db, user, source.scope_id, "said_by")
    records = records or Records(service.history, db, user, source.scope_id)
    require(records.db is db and records.user.id == user.id and records.scope == source.scope_id)
    row = records.find("said_by", item.id)
    require(row, 404, "no_annotation")
    data = records.open(row)
    require(Ref(kind="version", id=key, revision=source.version) in data.sources)
    detail = OriginDetail(
        source_version_id=key,
        request_id=item.id,
        spans=list(_segments(db, user, item, source, data)),
    )
    return detail, source, row


def statements(service, db, user, key, *, records=None):
    """Only attributably personal fragments are candidates for new learning."""
    if "said_by" not in service.names:
        return []
    try:
        detail, source, row = _load(service, db, user, key, records)
    except ServiceError:
        return []
    results = []
    for span in detail.spans:
        if span.eligible:
            raw = source.content[span.start : span.end]
            start = span.start + len(raw) - len(raw.lstrip())
            results.append(
                Statement(
                    raw.strip(),
                    start,
                    start + len(raw.strip()),
                    Ref(kind="version", id=key, revision=source.version),
                    Ref.record(row),
                )
            )
    return results


def typed_turn(service, db, user, request):
    key = db.scalar(
        select(Event.id).filter_by(owner_id=user.id, request_id=request.id, role="user")
    )
    if not key:
        return False
    try:
        detail, source, _ = _load(service, db, user, key)
    except ServiceError:
        return False
    return all(s.origin == "typed" for s in detail.spans) and not re.search(
        r'["“”`>]|://|\b(?:said|quoted?|pasted|according to|example|pretend)\b',
        source.content,
        re.I,
    )


def authorship_routes(api, service, auth):
    @api.put("/v1/requests/{request_id}/said-by", response_model=OriginDetail)
    def annotate(request_id: UUID, body: Annotation, principal=auth):
        rid = str(request_id)
        scope = str(body.scope_id)
        with service.locked(principal, scope) as (db, user):
            state = service.require(db, user, scope, "said_by")
            require(state.epoch == body.epoch)
            key = db.scalar(
                select(Event.id).filter_by(owner_id=user.id, role="user", request_id=rid)
            )
            require(key, 404, "source_unavailable")
            item, source = _source(db, user, key)
            require(
                (scope, str(body.conversation_id), body.content_hash, body.attempt)
                == (source.scope_id, item.conversation_id, source.content_hash, item.attempt)
            )
            _ranges(source.content, body.spans)
            records = Records(service.history, db, user, scope)
            row = records.find("said_by", rid)
            binding = fingerprint(user, "said_by/" + rid, body)
            if row:
                require(records.open(row).binding == binding, 409, "immutable_annotation")
            else:
                require(
                    state.revision == body.expected_revision
                    and 0 <= now_ms() - item.finished_at <= 90_000,
                    409,
                    "annotation_late",
                )
                records.save(
                    "said_by",
                    Authorship(
                        pattern_zone=service.patterns.zone(db, user, state),
                        operation=str(body.operation_id),
                        binding=binding,
                        digest=source.content_hash,
                        spans=body.spans,
                        sources=[
                            Ref(kind="request", id=rid, revision=item.attempt),
                            Ref(kind="version", id=source.id, revision=source.version),
                        ],
                    ),
                    anchor=rid,
                )
                if any(x.feature == "recall_sleep" and x.effective for x in state.features):
                    from ada.recall import recognize

                    recognize(service, records, item)
                if any(x.feature == "followups" and x.effective for x in state.features):
                    service.follows.observe(records, state, item, source, body.spans)
            result = _load(service, db, user, key)[0]
        # An authenticated receipt is the first time the speaker ranges are known.
        # Queue after commit, never inside the foreground completion transaction.
        service.readings.enqueue(principal.owner, scope, rid, state.revision)
        return result

    @api.post("/v1/requests/{request_id}/reading")
    def reading(request_id: UUID, scope_id: UUID, body: FeatureWrite, principal=auth):
        scope, rid, op = str(scope_id), str(request_id), str(body.operation_id)
        with service.locked(principal, scope) as (db, user):
            service.require(db, user, scope, "said_by", revision=body.expected_revision)
            require(body.epoch == user.data_epoch)
        if not service.readings.enabled:
            return {"result": "unavailable"}
        if not service.readings.wait(principal.owner, rid, 42):
            return {"result": "quiet"}
        with service.locked(principal, scope) as (db, user):
            state = service.require(db, user, scope, "said_by", revision=body.expected_revision)
            require(body.epoch == user.data_epoch)
            s = Records(service.history, db, user, scope)
            result = service.readings.open(s, rid)
            if not result or result.revision != state.revision or result.state != "complete":
                return {"result": "quiet"}
            if not result.challenge:
                return {"result": "idea" if result.idea else "none"}
            service.require(db, user, scope, "honest_friend")
            r = db.get(Request, (user.id, rid))
            guard = service.initiative
            claim = guard.reserve(db, user, r, scope, "other", rid, op)
            if not claim or not guard.authorize(db, user, r, scope, "other", claim, op):
                return {"result": "quiet"}
            return {"result": "challenge", "text": result.challenge}

    @api.get("/v1/source-versions/{version_id}/said-by", response_model=OriginDetail)
    def origin(version_id: UUID, principal=auth):
        with service.locked(principal) as (db, user):
            return _load(service, db, user, str(version_id))[0]
