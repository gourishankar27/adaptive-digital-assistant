"""Owner-permitted original questions. Neither silence nor a model choice is feedback."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ada.background import Task
from ada.background_jobs import generate
from ada.curiosity_models import CuriosityPolicy, CuriosityQuestion
from ada.feature_generation import Input
from ada.features import FeatureWrite, require
from ada.ideas import EXCLUDE, similar, words
from ada.idle_work import Unit
from ada.models import Conversation, Request
from ada.records import DAY, Data, Interest, InterestQuiet, Records, Ref
from ada.said_by import typed_turn

NAME = "curiosity_open"
TOPIC = "interest"
VISIT = "interest_visit"
QUIET = "interest_quiet"
AREAS = ("interests", "work", "routines")

PRIVATE = re.compile(
    r"[:/@<>\n]|\b(?:relationships?|romantic|personal|grief|doctor|medical|therapy|diagnos\w*|"
    r"religio\w*|salary|partner|family|friends?|my|their|they|he|she|his|her|names?|address|anonymous|married|"
    r"health|politic\w*|medication|secrets?|age|private|live|location|money|contact|sex\w*|"
    r"run|send|install|paste|upload|call|always|must|should|delete|execute|give me|your feelings?)\b",
    re.I,
)


def concepts(subject):
    # Match conservatively across changes of wording. The generation pass also checks meaning.
    line = re.sub(
        r"\b(?:paper[- ]folding|folding paper|folded paper)\b", "origami", subject.casefold()
    )
    line = re.sub(r"\b(?:software development|programming|coding|debugging)\b", "software", line)
    line = re.sub(r"\b(?:bikes?|cycling|bicycles?)\b", "cycling", line)
    return {w.rstrip("s") for w in words(line)} - {
        "project",
        "thing",
        "different",
        "which",
        "when",
        "there",
        "most",
        "more",
        "interest",
        "change",
        "explore",
        "like",
    }


class NewTopic(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["keep", "ask"]
    subject: str = Field(min_length=4, max_length=64)
    question: str = Field(min_length=14, max_length=165)
    why: str = Field(min_length=5, max_length=190)
    area: Literal["interests", "work", "routines"]
    links: list[str] = Field(max_length=2)


class Drop(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["retire"]
    links: list[str] = Field(min_length=1, max_length=1)


class Thought(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    choice: NewTopic | Drop | None


class Update(FeatureWrite):
    action: Literal["more", "less", "pin", "unpin", "quiet", "resume", "consider"]
    item_id: UUID | None = None
    revision: int | None = None
    request_id: UUID | None = None


class Item(BaseModel):
    id: UUID
    revision: int
    subject: str
    area: str
    question: str
    why: str
    pinned: bool
    quiet: bool
    weight: float
    asked_at: int | None


class Board(BaseModel):
    consent: bool
    topics: list[str]
    items: list[Item]
    asked: UUID | None = None


def permissions(s, *, chat=False):
    row = s.db.get(CuriosityPolicy, s.user.id)
    if not row and not chat:
        return list(AREAS), None
    if not row or not row.settings["enabled"] or (chat and not row.settings["chat_enabled"]):
        return [], row
    return [a for a in AREAS if row.settings["topics"][a] == "enabled"], row


def active(s, areas):
    return [
        (r, t)
        for r, t in s.available(s.db.scalars(s._rows(TOPIC).filter_by(quarantined=False)))
        if t.area in areas and not t.retired
    ]


def board(s, asked=None):
    areas, p = permissions(s)
    items = (
        [Item(id=r.id, revision=r.revision, **t.model_dump()) for r, t in active(s, areas)]
        if areas
        else []
    )
    items.sort(key=lambda x: (not x.pinned, x.quiet, -x.weight, x.subject, str(x.id)))
    return Board(consent=bool(areas), topics=areas, items=items, asked=asked)


def masks(s, text):
    return {s.address(QUIET, [key]) for key in concepts(text)}


def stopped(s, subject):
    keys = masks(s, subject)
    for r in s.db.scalars(s._rows(QUIET)):
        if r.quarantined:
            return True
        value = s.open(r)
        if value.active and keys.intersection(value.keys):
            return True
    return False


def adjust(s, b):
    require(b.item_id and b.revision and not b.request_id, 422)
    r = s.by_id(b.item_id)
    require(r.kind == TOPIC and r.revision == b.revision)
    current = s.open(r)
    require(current.area in permissions(s)[0] and not current.retired)
    if b.action in ("more", "less"):
        factor = 1.5 if b.action == "more" else 0.5
        update = {"weight": min(1e6, max(1e-6, factor * current.weight))}
    elif b.action in ("pin", "unpin"):
        update = {"pinned": b.action == "pin"}
    else:
        quiet = b.action == "quiet"
        marker = s.find(QUIET, r.id)
        s.save(
            QUIET,
            InterestQuiet(keys=sorted(masks(s, current.subject)), active=quiet),
            anchor=r.id,
            expected=marker.revision if marker else 0,
        )
        update = {"quiet": quiet}
    s.save(TOPIC, current.model_copy(update=update), anchor=r.anchor, expected=r.revision)
    return board(s)


def version(s, rid):
    if not rid:
        return None
    row = s.db.scalar(
        select(Request)
        .join(Conversation, Request.conversation_id == Conversation.id)
        .where(
            Request.owner_id == s.user.id,
            Request.id == rid,
            Conversation.owner_id == s.user.id,
            Conversation.scope_id == s.scope,
        )
    )
    require(row and row.status == "completed", 404, "no_turn")
    return row


def opportunity(f, s, r):
    areas, p = permissions(s, chat=True)
    if (
        not areas
        or r.finished_at < p.updated_at
        or s.find(VISIT, r.id)
        or s.find(VISIT, r.conversation_id)
    ):
        return False
    if s.find("turn_extra", r.id) or not f.initiative._eligible(
        s.db, s.user, r, s.scope, s.instant
    ):
        return False
    if s.db.scalar(
        select(CuriosityQuestion.id)
        .filter_by(owner_id=s.user.id, conversation_id=r.conversation_id)
        .limit(1)
    ):
        return False
    line = r.messages[-1]["content"]
    if (
        not 16 <= len(line) <= 720
        or PRIVATE.search(line)
        or EXCLUDE.search(line)
        or not typed_turn(f, s.db, s.user, r)
    ):
        return False
    count = s.db.scalar(
        select(func.count())
        .select_from(Request)
        .filter_by(owner_id=s.user.id, conversation_id=r.conversation_id, status="completed")
    )
    return not count % {"rare": 5, "occasional": 3, "every_reply": 1}[p.settings["frequency"]]


def capture(f, s, r):
    areas, p = permissions(s, chat=bool(r))
    require(areas and (not r or opportunity(f, s, r)))
    rows = active(s, areas)
    known = {
        r.id: dict(
            subject=t.subject,
            question=t.question,
            weight=t.weight,
            pinned=t.pinned,
            revision=r.revision,
        )
        for r, t in sorted(rows, key=lambda item: (not item[1].pinned, -item[1].weight, item[0].id))
        if not t.quiet and not stopped(s, t.subject)
    }
    known = dict(list(known.items())[:10])
    return Input(
        "Choose one original, light and nonpersonal question, or return a null choice. "
        "You may keep a new topic private, revisit or combine at most two linked IDs or retire one. "
        "A new subject may be unfamiliar. Respect topic weights. No names, private lives, sensitive inference, actions, or questions already answered or repeated in substance. "
        "Only choose ask if a new detail in this turn makes it directly relevant. Give a short public reason, no process notes. "
        "Use plain lowercase topic labels. A weekly reflection has no turn and cannot interrupt.",
        {
            "topics": areas,
            "known": known,
            "turn": r.messages[-1]["content"] if r else "",
            "answer": r.response[:512] if r else "",
        },
        set(known),
        str(p.revision if p else 0),
    )


def valid(result, data):
    x = result.choice
    if x is None:
        return True
    if not set(x.links) <= data.allowed or len(set(x.links)) != len(x.links):
        return False
    if isinstance(x, Drop):
        return True
    q = x.question
    return bool(
        x.area in data.evidence["topics"]
        and concepts(x.subject)
        and re.fullmatch(r"[a-z][a-z -]+", x.subject)
        and re.fullmatch(r"(?:What|Which|How|Why|Could|Would|Where) [a-z][a-z ,'-]+\?", q)
        and all(
            v.isprintable() and not EXCLUDE.search(v) and not PRIVATE.search(v)
            for v in (x.subject, q, x.why)
        )
    )


def publish(f, s, r, marker, op, result):
    refs = (
        []
        if not r
        else [Ref(kind="request", id=r.id, revision=r.attempt), Ref.record(s.find("said_by", r.id))]
    )
    s.save(VISIT, Data(sources=refs, event_at=s.instant), anchor=marker)
    x = result.choice

    def decline():
        f.initiative.observe(s, "curiosity", "abstained", "model", refs)
        return board(s)

    if not x:
        return decline()
    rows = active(s, permissions(s)[0])
    linked = [(row, t) for row, t in rows if row.id in x.links]
    require(len(linked) == len(x.links))
    if isinstance(x, Drop):
        for row, t in linked:
            if not t.pinned and not t.quiet:
                s.save(
                    TOPIC,
                    t.model_copy(update={"retired": True}),
                    anchor=row.anchor,
                    expected=row.revision,
                )
        return decline()
    keys = concepts(x.subject)
    if stopped(s, x.subject) or any(t.quiet or stopped(s, t.subject) for _, t in linked):
        return decline()
    matches = [(row, t) for row, t in rows if keys & concepts(t.subject)]
    if any(
        similar(x.question, t.question)
        or (t.asked_at and t.asked_at > s.instant - 14 * DAY and keys & concepts(t.subject))
        for _, t in rows
    ):
        return decline()
    if matches and not all(row.id in x.links for row, _ in matches):
        return decline()
    if len(rows) >= 40 and not matches:
        return decline()
    line = r.messages[-1]["content"] if r else ""
    if r and any(similar(x.question, v) for v in (line, r.response)):
        return decline()
    for _, t in linked:
        refs.extend(ref for ref in t.sources if ref not in refs)
    if len(refs) > 48:
        return decline()
    # Inherit original evidence, never use another question as evidence.
    prior = matches[0] if matches else None
    previous = prior[1] if prior else None
    can_ask = bool(
        r and x.action == "ask" and keys & concepts(line) and keys & concepts(x.question)
    )
    if can_ask:
        topic = "interest/" + ",".join(sorted(keys))
        guard = f.initiative
        claim = guard.reserve(s.db, s.user, r, s.scope, "curiosity", topic, op, related=refs[1:])
        can_ask = bool(claim and guard.authorize(s.db, s.user, r, s.scope, "curiosity", claim, op))
    if can_ask:
        s.save(VISIT, Data(sources=refs, event_at=s.instant), anchor=r.conversation_id)
    item = Interest(
        subject=x.subject,
        area=x.area,
        question=x.question,
        why=x.why,
        sources=refs,
        event_at=s.instant,
        asked_at=s.instant if can_ask else previous.asked_at if previous else None,
        pinned=bool(previous and previous.pinned),
        weight=previous.weight if previous else 1.0,
    )
    row = s.save(
        TOPIC,
        item,
        anchor=prior[0].anchor if prior else None,
        expected=prior[0].revision if prior else 0,
    )
    return board(s, row.id if can_ask else None)


def routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/interests"

    @api.get(path, response_model=Board)
    def interests(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, NAME)
            return board(Records(f.history, db, user, sid))

    @api.post(path, response_model=Board)
    def change_interest(scope_id: UUID, body: Update, principal=auth):
        sid = str(scope_id)
        rid = str(body.request_id) if body.request_id else None

        def context(db, user):
            state = f.require(db, user, sid, NAME, revision=body.expected_revision)
            require(state.epoch == body.epoch)
            return Records(f.history, db, user, sid, instant=f.initiative.clock())

        with f.locked(principal, sid) as (db, user):
            s = context(db, user)
            if body.action != "consider":
                return adjust(s, body)
            require(rid and not body.item_id and body.revision is None, 422)
            if not opportunity(f, s, version(s, rid)):
                return board(s)

        def prepare(db, user):
            s = context(db, user)
            return capture(f, s, version(s, rid))

        def apply(db, user, result):
            s = context(db, user)
            return publish(f, s, version(s, rid), rid, str(body.operation_id), result)

        return f.generation.run(
            principal,
            sid,
            NAME,
            body.expected_revision,
            "interest",
            Thought,
            prepare,
            apply,
            validate=valid,
            creative=True,
            timeout=5,
        )

    def weekly(s, state):
        if not permissions(s)[0]:
            return
        owner, sid = s.user.id, s.scope
        marker = s.address(VISIT, ["curiosity", s.instant // (7 * DAY)])
        if s.find(VISIT, marker):
            return

        def execute(w):
            job = Unit("creative", NAME, marker, w.start, w.end, state.revision)

            def current(db, user):
                records = Records(f.history, db, user, sid, instant=f.idle.clock())
                require(not records.find(VISIT, marker))
                return records

            return generate(
                f,
                owner,
                sid,
                job,
                w,
                "weekly_interests",
                Thought,
                lambda db, user: capture(f, current(db, user), None),
                lambda db, user, res: publish(f, current(db, user), None, marker, marker, res),
                validate=valid,
                creative=True,
            )

        return Task("creative", NAME, marker, execute)

    f.background.providers[NAME] = weekly
