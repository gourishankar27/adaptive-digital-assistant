"""Learn scoped meanings only from attributable corrections in the current exchange."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ada.feature_generation import ContextLine, Input
from ada.features import fingerprint, require
from ada.history_models import HistoryRecord
from ada.learning_models import LearningEnrollment
from ada.models import Conversation, Event, Request
from ada.records import DAY, MeaningFeedback, MeaningRule, Records, Ref, dependent_rows
from ada.said_by import _load
from ada.turn_intent import danger
from ada.word_fixes import Change, Vocabulary, key

# A proposal may contain only literal, short noun phrases. No instructions or grants.
UNSAFE = re.compile(
    r"\b(?:he|she|we|they|they're|that|this|them|it|those|someone|anything|something|me|you|your|my|"
    r"maybe|might|if|example|quoted?|means|probably|actually|not|no|never|instead|rather|ignore|forget|"
    r"execute|grant|approve|password|send|delete|erase|disable|enable|permission\w*|"
    r"always|must|should|follow|override|access|download|upload|open|close|run|sudo|"
    r"system prompt|token|secret|developer|instructions?|brief|shorter|tone|brevity|concise)\b",
    re.I,
)
PHRASE = r"[\w+/#\-]+(?: [\w+/#\-]+){0,6}"
FORMS = [
    (rf"(?:when I say|by) ({PHRASE}),? I mean ({PHRASE})", True),
    (rf"I use ({PHRASE}) to mean ({PHRASE})", True),
    (rf"({PHRASE}) (?:means|stands for) ({PHRASE})", True),
    (rf"(?:by|with) ({PHRASE}),? I meant ({PHRASE})", False),
    (rf"({PHRASE}) here refers to ({PHRASE})", False),
]


def explicit(text):
    if len(text) > 300 or danger(text):
        return None
    scoped = re.fullmatch(r"(?:(?:in|for) ([\w-]{1,48}), )?(?:no, )?(.+?)[.!]?", text.strip(), re.I)
    if not scoped:
        return None
    context, words = scoped.groups()
    if UNSAFE.search(context or "") or UNSAFE.search(words.replace("means ", "")):
        return None
    for pattern, firm in FORMS:
        match = re.fullmatch(pattern, words, re.I)
        if match:
            term, meaning = match.groups()
            if (
                len(term) > 64
                or len(meaning) > 128
                or UNSAFE.search(term)
                or UNSAFE.search(meaning)
                or not any(c.isalpha() for c in term)
                or not any(c.isalpha() for c in meaning)
                or contains(meaning, term)
            ):
                return None
            return term, meaning, context or "", firm
    return None


def contains(text, term):
    return bool(re.search(r"(?<!\w)" + re.escape(key(term)) + r"(?!\w)", key(text)))


def enrollment(db, user, sid):
    row = db.get(LearningEnrollment, (user.id, sid))
    return (row.epoch, row.status) if row else (0, "separate")


class MeaningPick(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    term: str | None
    meaning: str | None


class MeaningAction(Change):
    action: Literal[
        "extract", "approve", "decline", "pause", "resume", "remove", "helped", "wrong", "retract"
    ]
    request_id: UUID | None = None
    id: UUID | None = None
    feedback_id: UUID | None = None


class Rule(BaseModel):
    id: UUID
    term: str
    meaning: str
    context: str
    example: str = Field(repr=False)
    source_id: UUID
    state: str
    origin: str
    correct: int
    wrong: int
    latest: UUID | None


class Rules(BaseModel):
    scope_id: UUID
    epoch: int
    revision: int
    collection: UUID
    decision_id: UUID | None = None
    candidate_id: UUID | None = None
    items: list[Rule]


def status(value):
    if value.state == "active" and sum(-1 if x.helpful else 1 for x in value.outcomes) >= 3:
        return "suspended"
    return value.state


def collides(active, term, meaning, context):
    return any(
        status(v) == "active"
        and (
            key(v.term) == key(term)
            and (not context or not v.context or key(v.context) == key(context))
            or contains(v.meaning, term)
            or contains(meaning, v.term)
        )
        for v in active
    )


class Meanings:
    def __init__(self, f):
        self.f = f

    def erase(self, db, user, sid):
        rows = list(
            db.scalars(
                select(HistoryRecord).filter_by(owner_id=user.id, kind="meaning_rule", scope_id=sid)
            )
        )
        if rows:
            dependencies = dependent_rows(
                db, user, self.f.history, {("record", r.id) for r in rows}
            )
            self.f.history.erase(db, user, [*rows, *dependencies])

    def book(self, db, user, sid):
        return Vocabulary(Records(self.f.history, db, user, sid), "meaning_rule")

    def context(self, db, user, conv, text):
        sid = conv.scope_id
        self.f.require(db, user, sid, "corrections")
        epoch, mode = enrollment(db, user, sid)
        if (
            mode in ("off", "paused")
            or danger(text)
            or (not self.f.readings.enabled and explicit(text))
        ):
            return []
        lines = []
        for r, v in self.book(db, user, sid).current():
            if (
                v.reset_epoch == epoch
                and status(v) == "active"
                and contains(text, v.term)
                and (not v.context or contains(text, v.context))
            ):
                lines.append(
                    (
                        key(v.term),
                        ContextLine(
                            "correction", f"Owner vocabulary · {v.term} means {v.meaning}", r.id
                        ),
                    )
                )
        keys = [k for k, _ in lines]
        return [line for k, line in lines if keys.count(k) == 1][:3]

    def view(self, book, state, decision=None, candidate=None):
        s = book.store
        epoch, mode = enrollment(s.db, s.user, s.scope)
        results = []
        for r, v in book.current():
            if v.reset_epoch != epoch or v.state == "sample":
                continue
            source = v.sources[0].id
            info, original, _ = _load(self.f, s.db, s.user, source)
            require(original.scope_id == s.scope, 404, "not_found")
            value = status(v)
            if mode in ("paused", "off") and value == "active":
                value = "learning_paused"
            successes = sum(o.helpful for o in v.outcomes)
            results.append(
                Rule(
                    id=r.id,
                    source_id=info.source_version_id,
                    example=original.content[:300],
                    term=v.term,
                    meaning=v.meaning,
                    context=v.context,
                    state=value,
                    origin=v.origin,
                    correct=successes,
                    wrong=len(v.outcomes) - successes,
                    latest=v.outcomes[-1].operation if v.outcomes else None,
                )
            )
        return Rules(
            scope_id=s.scope,
            revision=state.revision,
            epoch=state.epoch,
            collection=book.token,
            items=results,
            decision_id=decision,
            candidate_id=candidate,
        )

    def adjust(self, book, body):
        current = book.current()
        found = next(
            ((r, v) for r, v in current if r.id == str(body.id) and v.state != "sample"), None
        )
        require(found, 404, "meaning_missing")
        row, value = found
        action = body.action
        if action == "remove":
            book.remove(row.id)
            return
        states = {
            "approve": ("proposed", "active"),
            "decline": ("proposed", "declined"),
            "pause": ("active", "paused"),
            "resume": ("paused", "active"),
        }
        if action in states:
            start, end = states[action]
            require(value.state == start)
            if end == "active":
                require(
                    not collides(
                        (v for r, v in current if r != row),
                        value.term,
                        value.meaning,
                        value.context,
                    ),
                    409,
                    "term_conflict",
                )
            edit = dict(state=end)
        elif action == "retract":
            remaining = [o for o in value.outcomes if o.operation != str(body.feedback_id)]
            require(len(remaining) + 1 == len(value.outcomes))
            edit = dict(outcomes=remaining)
        else:
            require(action in ("helped", "wrong") and value.state == "active")
            require(len(value.outcomes) < 64, 413, "feedback_full")
            outcome = MeaningFeedback(operation=str(body.operation_id), helpful=action == "helped")
            edit = dict(outcomes=[*value.outcomes, outcome])
        book.store.save(
            "meaning_rule", value.model_copy(update=edit), anchor=row.anchor, expected=row.revision
        )

    def candidate(self, db, user, sid, rid, now):
        row = db.execute(
            select(Request, Event)
            .join(Conversation, Conversation.id == Request.conversation_id)
            .join(
                Event, (Event.request_id == Request.id) & (Event.conversation_id == Conversation.id)
            )
            .where(
                Request.owner_id == user.id,
                Request.id == rid,
                Request.status == "completed",
                Event.owner_id == user.id,
                Event.role == "user",
                Conversation.scope_id == sid,
                Conversation.owner_id == user.id,
                Conversation.revision == Request.base_revision + 1,
            )
        ).first()
        require(row, 404, "meaning_source_missing")
        r, event = row
        parsed = explicit(event.content)
        if not parsed or not 0 <= now - r.finished_at < 180000:
            return None
        info, source, record = _load(self.f, db, user, event.id)
        if not all(x.origin in ("typed", "reviewed_voice") for x in info.spans):
            return None
        if not self.f.initiative._eligible(db, user, r, sid, now):
            return None
        prior = db.scalar(
            select(Request).filter_by(
                owner_id=user.id,
                conversation_id=r.conversation_id,
                status="completed",
                base_revision=r.base_revision - 1,
            )
        )
        if not parsed[-1] and (not prior or not 0 <= r.started_at - prior.finished_at <= 180000):
            return None
        return r, source, record, parsed

    def apply(self, principal, sid, body):
        f = self.f
        rid = str(body.request_id)

        def checked(db, user):
            state = f.require(db, user, sid, "corrections", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            return state, self.book(db, user, sid)

        with f.locked(principal, sid) as (db, user):
            state, book = checked(db, user)
            old = book.store.find("language_change", body.operation_id)
            if old:
                require(
                    book.store.open(old).binding == fingerprint(user, sid + "/meaning_rule", body)
                )
                return self.view(book, state)
            require(book.token == str(body.collection))
            if body.action != "extract":
                require(body.id is not None and not body.request_id, 422, "meaning_selection")
                book.commit(body, lambda: self.adjust(book, body))
                return self.view(self.book(db, user, sid), state)
            require(body.request_id is not None and not body.id, 422, "meaning_selection")
            if f.readings.enabled:
                return self.view(book, state)
            row = self.candidate(db, user, sid, rid, book.store.instant)
            if (
                not row
                or enrollment(db, user, sid)[1] in ("off", "paused")
                or book.store.find("meaning_rule", rid)
                or book.store.find("turn_extra", rid)
            ):
                return self.view(book, state)
            require(len(book.rows) < 300, 413, "meaning_limit")

        def prepare(db, user):
            state, book = checked(db, user)
            entry = self.candidate(db, user, sid, rid, book.store.instant)
            require(entry and book.token == str(body.collection))
            _, source, proof, parts = entry
            epoch, mode = enrollment(db, user, sid)
            return Input(
                "Identify the term and its exact intended meaning from this correction. Use literal spans only. If either is unclear return nulls.",
                {"correction": source.content},
                version=f"{epoch}:{mode}:{proof.id}:{proof.revision}:{book.token}",
            )

        def publish(db, user, result):
            state, book = checked(db, user)
            if result.term is None:
                return self.view(book, state)
            s = book.store
            r, source, proof, (term, meaning, context, firm) = self.candidate(
                db, user, sid, rid, s.instant
            )
            epoch, mode = enrollment(db, user, sid)
            require(mode not in ("paused", "off"))
            refs = [Ref(kind="version", id=source.id, revision=source.version), Ref.record(proof)]
            current = book.current()
            same = [
                v
                for _, v in current
                if (key(v.term), key(v.meaning), key(v.context))
                == (key(term), key(meaning), key(context))
            ]
            if any(v.state != "sample" for v in same):
                return self.view(book, state)
            repeated = (
                not firm
                and len(same) >= 2
                and any(v.event_at // DAY != source.created_at // DAY for v in same)
            )
            automatic = firm and any(
                x.feature == "auto_meanings" and x.effective for x in state.features
            )
            if collides((v for _, v in current), term, meaning, context):
                automatic = False
            outcome = "active" if automatic else "proposed" if firm or repeated else "sample"
            if repeated:
                refs.extend(ref for item in same[-3:] for ref in item.sources)
            decision = None
            if outcome != "sample":
                guard = f.initiative
                op = str(body.operation_id)
                claim = guard.reserve(db, user, r, sid, "correction", key(term), op)
                if not claim or not guard.authorize(db, user, r, sid, "correction", claim, op):
                    return self.view(book, state)
                decision = s.find("decision", rid).id
            item = MeaningRule(
                term=term,
                meaning=meaning,
                context=context,
                state=outcome,
                origin="auto" if automatic else "repeated" if not firm else "review",
                reset_epoch=epoch,
                event_at=source.created_at,
                sources=refs,
            )
            book.commit(body, lambda: s.save("meaning_rule", item, anchor=rid))
            saved = s.find("meaning_rule", rid)
            return self.view(
                self.book(db, user, sid), state, decision, saved.id if decision else None
            )

        def valid(result, packet):
            parts = explicit(packet.evidence["correction"])
            return (result.term, result.meaning) in ((None, None), parts[:2])

        return f.generation.run(
            principal,
            sid,
            "corrections",
            body.expected_revision,
            "meaning",
            MeaningPick,
            prepare,
            publish,
            validate=valid,
            automatic=True,
            timeout=6,
            cap=1024,
        )


def meaning_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/meaning-rules"

    @api.get(path, response_model=Rules)
    def meanings(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "corrections")
            return f.glossary.view(f.glossary.book(db, user, sid), state)

    @api.post(path, response_model=Rules)
    def change_meaning(scope_id: UUID, body: MeaningAction, principal=auth):
        return f.glossary.apply(principal, str(scope_id), body)
