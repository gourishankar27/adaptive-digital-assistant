"""Source-backed practice. Only explicit owner assessments update mastery."""

import re
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ada.coaching import tomorrow
from ada.companion import _allow_offer, _trusted_turn
from ada.errors import ServiceError
from ada.evidence import content_hash
from ada.history_models import HistoryRecord
from ada.models import Conversation, DocumentChunk, DocumentUpload, Event, SourceVersion
from ada.models import Request as Turn
from ada.modes import quiet
from ada.outreach import DAY, holds
from ada.personal import Reviewed
from ada.private_sources import Access, Consent, ReviewedSources, check_revision
from ada.work_contracts import WorkInput


class NewCard(Reviewed):
    topic: str = Field(min_length=1, max_length=60, repr=False)
    days: int = Field(ge=1, le=90, strict=True)
    timezone: str = Field(min_length=1, max_length=80)
    chunk_id: UUID
    quote_hash: str = Field(pattern="^[a-f0-9]{64}$")
    answer: str = Field(min_length=1, max_length=80, repr=False)
    breaks: StrictBool
    question: str | None = Field(None, min_length=5, max_length=200, repr=False)


class Practice(Reviewed):
    action: Literal[
        "open",
        "hint",
        "source",
        "check",
        "correct",
        "helped",
        "retry",
        "wrong_key",
        "skip",
        "today",
        "erase",
    ]
    response: str | None = Field(None, max_length=1000, repr=False)


class Break(WorkInput):
    request_id: UUID
    conversation_id: UUID
    interrupted: StrictBool = False
    approval_pending: StrictBool = False
    quiz_active: StrictBool = False


class StudyCard(WorkInput):
    record_id: UUID
    revision: int
    topic: str = Field(repr=False)
    difficulty: int
    due_at: int
    until: int
    outcome: str
    active: bool
    question: str | None = Field(None, repr=False)
    chunk_id: UUID | None = None


class Cards(WorkInput):
    items: list[StudyCard]


class Passage(WorkInput):
    source_id: UUID
    version_id: UUID
    version: int
    start: int
    end: int
    answer_start: int
    answer_end: int
    quote: str = Field(repr=False)
    quote_hash: str


class StudyResult(WorkInput):
    card: StudyCard | None = None
    citation: Passage | None = None
    check: Literal["exact", "different", "review"] | None = None
    clue: str | None = None
    rubric: str | None = None


def invalid():
    raise ServiceError(422, "study_invalid")


def asks(question, answer):
    """A question must be plain text and must not contain its own answer."""
    return (
        question.isprintable()
        and bool(question.strip())
        and answer.casefold() not in question.casefold()
    )


def changed():
    raise ServiceError(409, "study_changed")


def resolve(db, user, scope, key, digest, now):
    c = db.get(DocumentChunk, str(key))
    if not c or c.owner_id != user.id or c.scope_id != scope or c.quote_hash != digest:
        return None
    upload = db.get(DocumentUpload, (user.id, c.upload_id))
    if (
        not upload
        or upload.scope_id != scope
        or upload.state != "ready"
        or not upload.published_at
        or upload.published_at > now
        or upload.available_from > now
        or upload.available_to is not None
        and upload.available_to <= now
    ):
        return None
    later = db.scalar(
        select(DocumentUpload.version)
        .filter_by(owner_id=user.id, scope_id=scope, source_id=c.source_id, state="ready")
        .where(DocumentUpload.version > upload.version)
        .limit(1)
    )
    if later:
        return None
    v = db.get(SourceVersion, c.source_version_id)
    if (
        not v
        or v.owner_id != user.id
        or v.scope_id != scope
        or v.created_at > now
        or v.version != upload.version
        or v.trust_class != "imported_untrusted"
        or c.source_id != v.source_id
        or v.content_hash != c.content_hash
        or content_hash(v.content) != v.content_hash
        or v.content[c.span_start : c.span_end] != c.quote
        or content_hash(c.quote) != digest
    ):
        return None
    return c, v


def arithmetic(quote, start, answer):
    match = re.search(r"(?<![.\d-])(\d{1,6})\s*([+*-])\s*(\d{1,6})\s*=\s*$", quote[:start])
    if not match or not re.fullmatch(r"-?\d{1,12}", answer):
        return False
    x, y = int(match[1]), int(match[3])
    if int(answer) != {"+": x + y, "-": x - y, "*": x * y}[match[2]]:
        invalid()
    return True


def passage(db, user, scope, row, d, now):
    if row.quarantined or d["retired"] or not row.created_at <= now < d["until"]:
        return None
    pair = resolve(db, user, scope, d["chunk"], d["hash"], now)
    if not pair:
        return None
    c, v = pair
    if v.id != d["version_id"] or c.span_start != d["base"]:
        return None
    return Passage(
        source_id=c.source_id,
        version_id=v.id,
        version=v.version,
        start=c.span_start,
        end=c.span_end,
        answer_start=d["left"],
        answer_end=d["right"],
        quote=c.quote,
        quote_hash=c.quote_hash,
    )


def card(row, d, c):
    question = None
    if c:
        masked = c.quote[: c.answer_start] + " […] " + c.quote[c.answer_end :]
        question = (
            [
                d.get("ask") or "Recall the missing term or result.",
                "Explain why the missing part fits.",
                "Work through a new example using the missing part.",
            ][d["level"] - 1]
            + "\n"
            + masked
        )
    return StudyCard(
        record_id=row.id,
        revision=row.revision,
        topic=d["topic"] if c else "Inactive card",
        difficulty=d["level"],
        due_at=d["due"],
        until=d["until"],
        outcome=d["outcome"],
        active=bool(c),
        question=question,
        chunk_id=d["chunk"] if c else None,
    )


def rows(service, db, u, scope):
    query = select(HistoryRecord).filter_by(
        owner_id=u.id, scope_id=scope, epoch=u.data_epoch, kind="study_card"
    )
    return list(
        service.history.read_many(
            db,
            u,
            scope,
            db.scalars(query.order_by(HistoryRecord.created_at, HistoryRecord.id).limit(32)),
        )
    )


class SelectionAccess(WorkInput):
    version: Literal["ada-selection-v1"] = "ada-selection-v1"
    scope_id: UUID
    epoch: int
    ttl_ms: int = 15000


class Study(ReviewedSources):
    def selection(self, owner, scope, p):
        from ada.memory import owned_scope

        with self.sessions.begin() as db:
            u = self.scheduler._owner(db, owner, p)
            owned_scope(db, owner, scope)
            if not self.settings.debug_selection:
                raise ServiceError(409, "source_disabled")
            return SelectionAccess(scope_id=scope, epoch=u.data_epoch)

    version = "ada-study-v1"
    writer = capacity = None  # Set where a model may suggest questions.
    warning = (
        "Use only the reviewed document selection. Erase cards separately from document history."
    )

    def available(self, source):
        return source == "study" and self.settings.study_enabled

    def cards(self, owner, scope, p, b=None):
        with self.locked(owner, scope, p, "study") as (db, u, a):
            now = self.clock()
            all_rows = rows(self, db, u, scope)
            if not b:
                return Cards(
                    items=[card(r, d, passage(db, u, scope, r, d, now)) for r, d in all_rows]
                )
            check_revision(a, b)
            if (
                b.revision
                or b.record_id
                or not b.topic.isprintable()
                or not b.topic.strip()
                or not b.answer.strip()
                or b.question is not None
                and not asks(b.question, b.answer)
            ):
                invalid()
            pair = resolve(db, u, scope, b.chunk_id, b.quote_hash, now)
            if not pair or len(all_rows) >= 32:
                changed()
            c, v = pair
            if (
                c.quote.count(b.answer) != 1
                or b.answer != b.answer.strip()
                or len(b.answer) == len(c.quote)
            ):
                invalid()
            i = c.quote.index(b.answer)
            if any(d["chunk"] == c.id and d["left"] == i and not d["retired"] for _, d in all_rows):
                changed()
            try:
                tomorrow(now, b.timezone)
            except ValueError:
                invalid()
            key = str(uuid4())
            data = dict(
                chunk=c.id,
                version_id=v.id,
                base=c.span_start,
                hash=c.quote_hash,
                topic=b.topic,
                zone=b.timezone,
                until=now + b.days * DAY,
                level=1,
                due=now,
                outcome="new",
                retired=False,
                left=i,
                right=i + len(b.answer),
                arithmetic=arithmetic(c.quote, i, b.answer),
                breaks=b.breaks,
                ask=b.question,
                streak=0,
                offered=0,
            )
            self.receipt(db, u, scope, b, "study", key)
            r = self.history.add(db, u, scope, key, "study_card", data, at=now)
            return card(r, data, passage(db, u, scope, r, data, now))

    def practice(self, owner, scope, p, b):
        with self.locked(owner, scope, p, "study") as (db, u, a):
            check_revision(a, b)
            r = db.get(HistoryRecord, (owner, str(b.record_id)))
            if not r or r.scope_id != scope or r.kind != "study_card" or r.revision != b.revision:
                changed()
            if (b.action == "check") != bool(b.response):
                invalid()
            d = self.history.read(db, u, scope, r)
            now = self.clock()
            if b.action == "erase":
                self.receipt(db, u, scope, b, "study", r.id)
                self.remove(db, u, [r])
                return StudyResult()
            c = passage(db, u, scope, r, d, now)
            if not c:
                changed()
            answer = c.quote[c.answer_start : c.answer_end]
            result = StudyResult(card=card(r, d, c))
            if b.action == "open":
                return result
            if b.action == "hint":
                result.clue = (
                    f"Think of the first step. The missing part has {len(answer)} characters."
                )
                return result
            if b.action == "source":
                result.citation = c
                return result
            if b.action == "check":
                result.check = "review"
                if d["arithmetic"] and d["level"] == 1:
                    result.check = "exact" if answer == b.response.strip() else "different"
                result.rubric = [
                    "Compare the missing term with the source.",
                    "Identify what changes and explain why, using the passage.",
                    "Show inputs, intermediate steps and the result. Compare with the principle.",
                ][d["level"] - 1]
                return result
            self.receipt(db, u, scope, b, "study", r.id)
            if b.action == "wrong_key":
                d["retired"] = True
            elif b.action == "today":
                d["due"] = max(d["due"], tomorrow(now, d["zone"]))
            elif b.action == "skip":
                d["due"] = max(d["due"], now + 3600000)
            elif b.action == "correct":
                d["streak"] += 1
                d["level"] = min(3, d["level"] + 1)
                d["due"] = now + [1, 3, 7][min(2, d["streak"] - 1)] * DAY
            elif b.action == "helped":
                d.update(due=now + DAY, streak=0)
            else:
                d.update(streak=0, level=max(1, d["level"] - 1), due=now + 3600000)
                result.clue = "Try the smallest case first. Then fill the gap again."
            d.update(outcome=b.action, due=min(d["due"], d["until"]))
            if b.action in ("correct", "helped", "retry") and (patterns := db.info.get("patterns")):
                patterns.capture(db, u, scope, "practice", str(b.operation_id), r.id)
            self.history.replace(db, u, scope, r, d)
            result.card = card(r, d, passage(db, u, scope, r, d, now))
            return result

    def opening(self, owner, scope, p, b):
        empty = Cards(items=[])
        o = self.outreach
        if not o.settings.outreach_enabled:
            return empty
        with o.authority(owner, scope, p) as (db, u, key, m, cfg):
            if not self.available("study") or not self.grant(db, u, scope, "study")[2].enabled:
                return empty
            t = o.clock()
            if (
                not m
                or not cfg["enabled"]
                or cfg["paused"]
                or quiet(cfg, t)
                or cfg.get("focus_until", 0) > t
                or "quiz" in holds(cfg, t)
                or o.effective(owner, cfg, t)[0] != "home"
                or any(
                    k[0] == owner and at <= t < at + 15000 and not presence.private
                    for k, (at, presence) in o.live.items()
                )
            ):
                return empty
            now = self.clock()
            r = db.get(Turn, (owner, str(b.request_id)))
            conv = db.get(Conversation, str(b.conversation_id))
            if (
                not r
                or not conv
                or conv.owner_id != owner
                or conv.scope_id != scope
                or r.conversation_id != conv.id
                or not _trusted_turn(db, u, r, conv, b, now)
                or not _allow_offer(db, owner, r, conv)
            ):
                return empty
            text = db.scalar(
                select(Event.content).filter_by(
                    owner_id=owner,
                    conversation_id=conv.id,
                    request_id=r.id,
                    role="user",
                    trust_class="user_explicit",
                )
            )
            if (
                not text
                or text != r.messages[-1]["content"]
                or not re.fullmatch(
                    r"i have (?:five|ten|a few|[1-9]\d?) minutes free to study[.!]?",
                    text.strip().casefold(),
                )
            ):
                return empty
            cards = rows(self, db, u, scope)
            if any(d["offered"] > now - 3600000 for _, d in cards):
                return empty
            for row, d in cards:
                if not d["breaks"] or d["due"] > now or row.created_at > r.created_at:
                    continue
                c = passage(db, u, scope, row, d, now)
                if c:
                    d["offered"] = now
                    self.history.replace(db, u, scope, row, d)
                    return Cards(items=[card(row, d, c)])
            return empty


def study_router(service, current_user, errors):
    router = APIRouter(
        tags=["study"],
        prefix="/v1/scopes/{scope_id}/study",
        responses=errors(401, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        def invoke(method, *args):
            try:
                return method(owner, str(scope_id), request.scope["ada.principal"], *args)
            except (SQLAlchemyError, OSError):
                raise ServiceError(503, "history_unavailable") from None

        return invoke

    run = Annotated[object, Depends(context)]

    @router.get("/access", response_model=Access)
    def study_access(call: run):
        return call(service.access, "study")

    @router.put("/access", response_model=Access)
    def study_consent(body: Consent, call: run):
        if body.retention_days is not None:
            invalid()
        return call(service.access, "study", body)

    @router.get("/cards", response_model=Cards)
    def study_list(call: run):
        return call(service.cards)

    @router.post("/cards", response_model=StudyCard)
    def add_study_card(body: NewCard, call: run):
        return call(service.cards, body)

    from ada.study_writer import Suggestions, SuggestQuestions, suggest

    @router.post("/suggest", response_model=Suggestions)
    def suggest_questions(body: SuggestQuestions, call: run):
        return call(suggest, service, body)

    @router.post("/practice", response_model=StudyResult)
    def study_practice(body: Practice, call: run):
        return call(service.practice, body)

    @router.post("/break", response_model=Cards)
    def study_opening(body: Break, call: run):
        return call(service.opening, body)

    @router.get("/selection", response_model=SelectionAccess)
    def debug_selection(call: run):
        return call(service.selection)

    from ada.argument import Argument, Decision, EvidenceList, FindEvidence, Withdrawal, respond

    @router.post("/evidence", response_model=EvidenceList)
    def debate_evidence(body: FindEvidence, call: run):
        return call(respond, service, body)

    @router.post("/argument", response_model=Argument)
    def debate_argument(body: Decision, call: run):
        return call(respond, service, body)

    @router.post("/withdraw", response_model=EvidenceList)
    def debate_withdraw(body: Withdrawal, call: run):
        return call(respond, service, body)

    return router
