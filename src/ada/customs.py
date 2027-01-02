"""Optional personal callbacks. A model can only choose or decline an owner-kept line."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.memory_visibility import visible
from ada.models import Conversation, Event, Request, RetrievalTrace
from ada.records import DAY, Custom, CustomTiming, Data, Records, Ref, Reversal, dependent_rows
from ada.said_by import statements, typed_turn
from ada.shelf import BAD, SENSITIVE, appropriate, concepts

FEATURE = "customs"
KIND = "custom"
USE = "custom_timing"
STOP = "custom_stop"
DESIGNATION = re.compile(r"My ([a-z][a-z -]{1,35}) (joke|ritual) is ([a-z][a-z ,'-]{2,89})[.!]?")
AVOID = re.compile(
    r"\b(?:sorry|sorry about|bad news|not|never|no|isn't|isn’t|don't|don’t|hurt|late|hard|failed?|busy|he|she|his|her|their|them|they|him|someone|boss|stupid|embarrass\w*|mistakes?|idiot|hate|panic|critical|crash\w*|broken|urgent|problem|formal|upset|lost|sad|worried|fired|friend|open|play|remind|install|execute|stop|close|turn on|hurry|but|only|despite|although|unsure|serious|quick|joking aside|meeting|deadline|rush|sick|bad|wrong|hurts?)\b",
    re.I,
)
RELATED = {
    "compile": "build",
    "compiling": "build",
    "compilation": "build",
    "builds": "build",
    "projects": "project",
    "launch": "release",
    "shipping": "release",
    "ships": "boat",
    "boats": "boat",
    "tests": "test",
    "testing": "test",
    "drawing": "sketch",
    "coding": "code",
    "programming": "code",
}


def family(text):
    return sorted({RELATED.get(v, v) for v in concepts(text)})


class CallbackChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    choice: str | None = Field(max_length=4)


class Tradition(BaseModel):
    id: str
    stamp: str
    topic: str
    phrase: str
    style: str
    next_at: int
    expires: int


class Customs(BaseModel):
    items: list[Tradition] = []
    suggestions: list[Tradition] = []
    shown: str | None = None


class CustomWrite(FeatureWrite):
    action: Literal["keep", "welcome", "retire", "offer"]
    item: UUID | None = None
    stamp: UUID | None = None
    request: UUID | None = None


def stops(s, value):
    return [
        s.address(STOP, [name, family(words)])
        for name, words in (("topic", value.topic), ("phrase", value.phrase))
    ]


def active(s):
    for row, value in s.available(s.db.scalars(s._rows(KIND).filter_by(quarantined=False))):
        timing = s.find(USE, row.id)
        if not timing or timing.quarantined:
            continue
        try:
            when = s.open(timing)
        except ServiceError as err:
            if err.status in (404, 409, 410):
                continue
            raise
        if any(s.find(STOP, k) for k in stops(s, value)):
            continue
        item = Tradition(
            id=row.id,
            stamp=s.address(KIND, [row.id, timing.revision]),
            topic=value.topic,
            phrase=value.phrase,
            style=value.style,
            next_at=when.earliest,
            expires=when.expires_at,
        )
        yield item, row, timing, when


def possible(f, s, kept=None):
    if f.readings.enabled:
        return []
    owner = s.user.id
    taken = {k for a in (kept if kept is not None else active(s)) for k in stops(s, a[0])}
    query = (
        select(Event.id, Request)
        .join(Request, Request.id == Event.request_id)
        .join(Conversation, Conversation.id == Event.conversation_id)
        .join(RetrievalTrace, RetrievalTrace.request_id == Request.id)
        .where(
            Request.owner_id == owner,
            Event.owner_id == owner,
            Conversation.owner_id == owner,
            RetrievalTrace.owner_id == owner,
            RetrievalTrace.scope_id == s.scope,
            Conversation.scope_id == s.scope,
            Event.trust_class == "user_explicit",
            Event.role == "user",
            Event.content.like("My % is %"),
            Request.status == "completed",
            Request.finished_at.between(s.instant - 30 * DAY + 1, s.instant),
            visible(Request.owner_id, Request.id, "memory_turn"),
        )
        .order_by(Request.finished_at.desc(), Event.id)
        .limit(20)
    )
    for key, r in s.db.execute(query):
        t = s.db.get(RetrievalTrace, (owner, r.id))
        if t.plan.get("no_derivation") or not typed_turn(f, s.db, s.user, r):
            continue
        parts = statements(f, s.db, s.user, key, records=s)
        if len(parts) != 1:
            continue
        part = parts[0]
        match = DESIGNATION.fullmatch(part.text)
        if (
            not match
            or BAD.search(part.text)
            or SENSITIVE.search(part.text)
            or AVOID.search(part.text)
        ):
            continue
        topic, style, phrase = match.groups()
        if not family(topic) or len(family(phrase)) < 2:
            continue
        # Exclude echoes within the original conversation, including partial ADA suggestions.
        if s.db.scalar(
            select(Event.id)
            .filter_by(owner_id=owner, conversation_id=r.conversation_id, role="assistant")
            .where(
                Event.created_at <= r.started_at,
                func.lower(Event.content).contains(phrase, autoescape=True),
            )
            .limit(1)
        ):
            continue
        value = Custom(
            topic=topic,
            style=style,
            phrase=phrase,
            sources=[
                part.source,
                part.provenance,
                Ref(kind="request", id=r.id, revision=r.attempt),
            ],
        )
        anchor, word = stops(s, value)
        if anchor in taken or word in taken or s.find(STOP, anchor) or s.find(STOP, word):
            continue
        yield (
            Tradition(
                id=key,
                stamp=s.address(KIND, [key, part.provenance.revision]),
                topic=topic,
                phrase=phrase,
                style=style,
                next_at=0,
                expires=r.finished_at + 30 * DAY,
            ),
            s.address(KIND, [key]),
            value,
        )


def page(f, s):
    kept = list(active(s))
    return Customs(items=[a[0] for a in kept], suggestions=[a[0] for a in possible(f, s, kept)])


def context(f, s, b):
    fail = "no_callback"
    r = s.db.get(Request, (s.user.id, str(b.request))) if b.request else None
    require(
        r
        and f.initiative._eligible(s.db, s.user, r, s.scope, s.instant)
        and not s.find("turn_extra", r.id)
        and typed_turn(f, s.db, s.user, r),
        404,
        fail,
    )
    text = r.messages[-1]["content"]
    if f.readings.enabled:
        reading = f.readings.open(s, r.id)
        require(reading and reading.state == "complete", 404, fail)
    else:
        require(
            len(text) <= 250
            and appropriate(text)
            and not AVOID.search(text)
            and re.search(r"\b(playful|lighthearted|joking|fun|relaxed)\b", text, re.I)
            and not AVOID.search(r.response)
            and not SENSITIVE.search(r.response),
            404,
            fail,
        )
    options = sorted(
        (
            i
            for i in active(s)
            if s.instant >= i[0].next_at
            and (f.readings.enabled or set(family(i[0].topic)) <= set(family(text)))
            and i[0].phrase not in text.lower()
            and i[0].phrase not in r.response.lower()
        ),
        key=lambda x: x[0].id,
    )[:6]
    require(options, 404, fail)
    choices = {str(j): x.phrase for j, (x, *_) in enumerate(options)}
    return (
        r,
        options,
        Input(
            "Choose a welcome, light callback only if clearly fitting. Return its index or null. Serious, ambiguous or hurried means null.",
            dict(utterance=text, answer=r.response[:800], options=choices),
            allowed=set(choices),
            version=".".join(x.stamp for x, *_ in options),
        ),
    )


def custom_routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/customs"

    def store(db, user, sid, b=None):
        st = f.require(db, user, sid, FEATURE, revision=b.expected_revision if b else None)
        require(not b or b.epoch == st.epoch)
        return Records(f.history, db, user, sid, instant=f.initiative.clock())

    @api.get(path, response_model=Customs)
    def review_customs(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, u):
            return page(f, store(db, u, sid))

    @api.post(path, response_model=Customs)
    def edit_customs(scope_id: UUID, body: CustomWrite, principal=auth):
        b = body
        sid = str(scope_id)
        op = str(b.operation_id)
        if b.action == "offer":

            def prepare(db, u):
                return context(f, store(db, u, sid, b), b)[2]

            def finish(db, u, result):
                if result.choice is None:
                    return Customs()
                s = store(db, u, sid, b)
                r, options, _ = context(f, s, b)
                item, row, timing, when = options[int(result.choice)]
                guard = f.initiative
                hold = guard.reserve(
                    db, u, r, sid, "other", stops(s, item)[0], op, related=s.open(row).sources
                )
                if not hold or not guard.authorize(db, u, r, sid, "other", hold, op):
                    return Customs()
                s.save(
                    USE,
                    when.model_copy(update=dict(earliest=s.instant + 5 * DAY)),
                    anchor=row.id,
                    expected=timing.revision,
                )
                return Customs(shown=item.id)

            try:
                with f.locked(principal, sid) as (db, u):
                    prepare(db, u)
                return f.generation.run(
                    principal,
                    sid,
                    FEATURE,
                    b.expected_revision,
                    "callback",
                    CallbackChoice,
                    prepare,
                    finish,
                    validate=lambda x, d: x.choice is None or x.choice in d.allowed,
                    automatic=True,
                    timeout=4,
                )
            except ServiceError as err:
                if err.code == "no_callback":
                    return Customs()
                raise

        with f.protected_change(principal, sid, erases=b.action == "retire") as (db, u, fence):
            s = store(db, u, sid, b)
            bind = fingerprint(u, sid + FEATURE, b)
            if receipt := s.find("memory_receipt", op):
                require(s.open(receipt).binding == bind)
                return page(f, s)
            if b.action == "keep":
                entry = next((a for a in possible(f, s) if a[0].id == str(b.item)), None)
                require(entry, 404, "no_custom")
                item, anchor, value = entry
                require(item.stamp == str(b.stamp) and len(list(active(s))) < 32)
                row = s.save(KIND, value.model_copy(update={"event_at": s.instant}), anchor=anchor)
                earliest = s.instant
                previous = 0
            else:
                entry = next((a for a in active(s) if a[0].id == str(b.item)), None)
                require(entry, 404, "no_custom")
                item, row, timing, when = entry
                require(item.stamp == str(b.stamp))
                earliest, previous = when.earliest, timing.revision
            if b.action == "retire":
                keys = stops(s, item)
                linked = dependent_rows(db, u, s.history, {("record", row.id)})
                fence()
                s.history.erase(db, u, [row, *linked])
                for k in keys:
                    if not s.find(STOP, k):
                        s.save(STOP, Data(event_at=s.instant), anchor=k)
            else:
                s.save(
                    USE,
                    CustomTiming(
                        sources=[Ref.record(row)],
                        event_at=s.instant,
                        earliest=earliest,
                        expires_at=s.instant + 90 * DAY,
                    ),
                    anchor=row.id,
                    expected=previous,
                )
            s.save("memory_receipt", Reversal(binding=bind), anchor=op)
            return page(f, s)
