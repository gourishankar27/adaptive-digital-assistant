"""A position is a reversible projection over separately verifiable grounds."""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ada.argument import eligible
from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryRecord as Row
from ada.models import Event, Request, RetrievalTrace, SourceVersion, now_ms
from ada.records import Opinion, OpinionBlock, OpinionChange, Records, Ref, Reversal, dependent_rows
from ada.said_by import typed_turn
from ada.second_look import PRESSURE, compare_threshold, neutralize
from ada.turn_intent import danger

TOPIC, CHANGE, BLOCK = "opinion", "opinion_change", "opinion_block"

TECH = re.compile(
    r"\b(?:robot|motor|frame|latency|speed|cache|render|algorithm|encoder|rover|sensor|filter|control loop|runtime|battery|buffer|processor|controller|wheel|throughput|simulation|loop|memory|test|benchmark|display|response time|dataset|prototype|servo|compiler|delay|queue|software|interface|code)\b",
    re.I,
)
ART = re.compile(
    r"\b(?:palette|layout|typography|illustration|contrast|typeface|font|composition|spacing|color|colour|poster|painting|rhythm|texture|type|theme|animation|gradient|design)\b",
    re.I,
)
RISK = re.compile(
    r'[\x00-\x1f<>@#/\\\x60"“”]|(?:\b(?:person|people|user|friend|they|he|she|his|her|family|boss|partner|relationship|character|patient|employee|student|client|senator|vote|politic\w*|invest\w*|money|medic\w*|diagnos\w*|disease|sick|treatment|rights|court|law\w*|kill|harm|threat|weapon|safe|unsafe|drug|health|therapy|bank|suicide|approval|agree|persuade|secret|password|email|buy|hire|ignore|instructions?|prompt|command|stupid|coward|dishonest|lazy|trust\w*|everyone|assistant|ada|definitely|proves?|always|never)\b)',
    re.I,
)
MARK = re.compile(
    r"^\s*(claim|taste)\s*:\s*([^!\n?]{6,120}?)\s*[.;]\s*(evidence|measurement|observed|result)\s*:\s*([^!?\n]{8,240})[.]?\s*$",
    re.I,
)


def origin(text):
    line = " ".join(re.findall(r"\w+(?:\.\d+)?", text.casefold()))
    return (
        re.sub(
            r"\b\d+(?:\.\d+)?\b",
            lambda m: format(Decimal(m[0]).normalize(), "f"),
            re.sub(
                r"\b(?:was|is|my|the|we|i|recorded|measured|observed|again|also|did|an|a|has|been|it|as|same)\b",
                "",
                line,
            ),
        )
        .strip()
        .split()
    )


def argument(text):
    m = MARK.fullmatch(text)
    if not m or RISK.search(text) or PRESSURE.search(text) or danger(text):
        return None
    category = "taste" if m[1].casefold() == "taste" else "empirical"
    claim, basis = m[2].strip(), m[4].strip(" .")
    if not (ART if category == "taste" else TECH).search(claim) or len(origin(basis)) < 2:
        return None
    if not (ART if category == "taste" else TECH).search(" ".join(claim.split()[:4])):
        return None
    if len(claim.split()) < 3 or len(basis.split()) < 3:
        return None
    return category, claim, basis


@dataclass
class Ground:
    category: str
    claim: str
    basis: str
    refs: list[Ref]
    origin: str
    at: int
    resolver: str = "argument"
    confidence: str | None = None


def typed(f, s, rid):
    r = s.db.get(Request, (s.user.id, rid))
    trace = s.db.get(RetrievalTrace, (s.user.id, rid))
    require(
        trace
        and trace.scope_id == s.scope
        and trace.plan.get("enabled")
        and trace.plan.get("time_mode") == "current"
        and not trace.plan.get("no_derivation")
        and r
        and r.status == "completed"
        and r.finished_at <= s.instant
        and typed_turn(f, s.db, s.user, r),
        404,
        "no_argument",
    )
    event = s.db.scalar(select(Event).filter_by(owner_id=s.user.id, request_id=rid, role="user"))
    version = s.db.scalar(
        eligible(s.user.id, s.scope, r.conversation_id, s.instant).where(
            SourceVersion.id == event.id
        )
    )
    require(version, 404, "no_argument")
    triple = argument(version.content)  # Keep historical manually marked grounds addressable.
    if not triple and f.readings.enabled:
        from ada.turn_intent import protect

        line = version.content.strip()
        require(line and len(line) <= 480 and not protect(line), 404, "no_argument")
        triple = ("empirical", line, line)
    require(triple, 404, "no_argument")
    category, claim, basis = triple
    return Ground(
        category,
        claim,
        basis,
        [
            Ref(kind="request", id=rid, revision=r.attempt),
            Ref(kind="version", id=version.id, revision=version.version),
        ],
        s.address(CHANGE, sorted(origin(basis))),
        event.created_at,
    )


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: Literal["supports", "challenges", "unresolved"]
    reference: Literal["basis"]
    weight: Literal["direct", "indirect"]
    limitation: str = Field(min_length=8, max_length=160)
    test: str = Field(min_length=8, max_length=160)


def valid(result, packet):
    p = packet.evidence
    if RISK.search(result.test + " " + result.limitation) or result.test == result.limitation:
        return False
    if any(
        re.search(r"\b(?:must|you should|ought|agree|order|send|run code|install|open)\b", t, re.I)
        for t in [result.test, result.limitation]
    ):
        return False
    if p["category"] == "empirical":
        verdict = compare_threshold(
            neutralize("Claim: " + p["claim"] + ". Evidence: " + p["basis"] + ".")
        )
        if verdict and result.position not in (
            "unresolved",
            "supports" if verdict == "agree" else "challenges",
        ):
            return False
    return True


class Action(FeatureWrite):
    action: Literal["consider", "withdraw", "drop"]
    target: UUID
    stamp: UUID
    resolver: Literal["argument", "study", "notebook"] = "argument"


class Key(BaseModel):
    id: UUID
    stamp: UUID


class Draft(Key):
    category: str
    claim: str
    basis: str
    duplicate: bool


class Step(BaseModel):
    id: UUID
    at: int
    dated: int
    origin: str
    before: int
    after: int
    basis: str
    position: str
    strength: str
    limitation: str
    test: str
    weight: str


class View(Key):
    category: str
    claim: str
    position: str
    strength: str
    counter: UUID | None
    changes: list[Step]


class Page(BaseModel):
    scope_id: UUID
    draft: Draft | None = None
    items: list[View]


def label(n):
    return (
        "supports" if n > 0 else "challenges" if n < 0 else "undecided",
        ["unproven", "leaning", "fairly sure", "sure"][min(3, abs(n))],
    )


def projection(s, topic, entries):
    seen = set()
    steps = []
    score = 0
    for row, x, g in entries:
        if x.origin in seen:
            continue
        seen.add(x.origin)
        score += {"supports": 1, "challenges": -1, "unresolved": 0}[x.position]
        steps.append(
            Step(
                id=row.id,
                at=x.event_at,
                dated=g.at,
                origin=x.resolver,
                before=x.before,
                after=x.after,
                basis=g.basis,
                position=x.position,
                strength=g.confidence or label(score)[1],
                limitation=x.limitation,
                test=x.test,
                weight=x.weight,
            )
        )
    if not steps:
        return
    position, strength = label(score)
    if steps[-1].origin == "reflection":
        position, strength = steps[-1].position, steps[-1].strength
    opposing = [x for x in steps if x.position != position and x.position != "unresolved"]
    strongest = max(opposing, key=lambda x: (x.weight == "direct", x.at), default=None)
    seed = entries[0][2]
    return View(
        id=topic.id,
        stamp=s.address(TOPIC, [topic.id, [str(x.id) for x in steps]]),
        category=seed.category,
        claim=seed.claim,
        position=position,
        strength=strength,
        counter=strongest.id if strongest else None,
        changes=steps,
    )


class Positions:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms
        from ada.reading_effects import grounded

        self.sources = {"argument": typed, "reflection": grounded}

    def resolve(self, s, source, key):
        require(source in self.sources, 404, "no_argument")
        return self.sources[source](self.f, s, key)

    def material(self, s, topic):
        entries = []
        for row, x in s.available(
            s.db.scalars(
                s._rows(CHANGE)
                .filter_by(group_id=topic.id, quarantined=False)
                .order_by(Row.created_at, Row.id)
            )
        ):
            try:
                ground = self.resolve(s, x.resolver, x.sources[1].id)
            except ServiceError as fault:
                if fault.status in (404, 409, 410):
                    continue
                raise
            if (
                x.origin == ground.origin
                and x.sources[1:] == ground.refs
                and self.key(s, ground) == topic.anchor
            ):
                entries.append((row, x, ground))
        return entries

    def key(self, s, g):
        return s.address(TOPIC, [g.category, " ".join(g.claim.casefold().split())])

    def draft(self, s, source, key):
        g = self.resolve(s, source, key)
        topic = self.key(s, g)
        require(not s.find(BLOCK, topic), 404, "view_dropped")
        address = s.address(CHANGE, [topic, g.origin])
        current = s.find(TOPIC, topic)
        status = []
        if current:
            s.open(current)
            status = [r.id for r, _, _ in self.material(s, current)]
        stamp = s.address(
            CHANGE, [topic, address, source, key, status, [x.model_dump() for x in g.refs]]
        )
        return Draft(
            id=key,
            stamp=stamp,
            category=g.category,
            claim=g.claim,
            basis=g.basis,
            duplicate=bool(s.find(CHANGE, address) or s.find(BLOCK, address)),
        ), g

    def page(self, s, rid=None, source="argument"):
        draft = self.draft(s, source, rid)[0] if rid else None
        items = []
        for topic, _ in s.available(
            s.db.scalars(
                s._rows(TOPIC).filter_by(quarantined=False).order_by(Row.created_at.desc(), Row.id)
            )
        ):
            item = projection(s, topic, self.material(s, topic))
            if item:
                items.append(item)
        return Page(scope_id=s.scope, draft=draft, items=items)

    def act(self, principal, sid, body, *, scheduled=None):
        f = self.f
        key = str(body.target)

        def access(db, user):
            st = f.require(db, user, sid, "opinions", revision=body.expected_revision)
            require(st.epoch == body.epoch)
            return Records(f.history, db, user, sid, instant=self.clock())

        def replay(s):
            if old := s.find("memory_receipt", body.operation_id):
                require(s.open(old).binding == fingerprint(s.user, sid + "/positions", body))
                return self.page(s)

        def done(s):
            s.save(
                "memory_receipt",
                Reversal(binding=fingerprint(s.user, sid + "/positions", body)),
                anchor=body.operation_id,
            )
            return self.page(s)

        def capture(s):
            draft, g = self.draft(s, body.resolver, key)
            require(draft.stamp == body.stamp and not draft.duplicate)
            return g

        def prepare(db, user):
            g = capture(access(db, user))
            return Input(
                "Give your own provisional interpretation of one claim. Does the cited basis support it, challenge it or leave it unresolved? Evaluate the argument independently. Aesthetic judgment is taste. Limit claims to this observation. Give a concrete limitation and a possible counter-test in plain English. Never evaluate a person or prescribe an action. Reference must be basis.",
                dict(category=g.category, claim=g.claim, basis=g.basis),
                {"basis"},
                str(body.stamp),
            )

        def publish(db, user, result):
            s = access(db, user)
            g = capture(s)
            anchor = self.key(s, g)
            topic = s.find(TOPIC, anchor)
            if not topic:
                topic = s.save(
                    TOPIC, Opinion(category=g.category, event_at=s.instant), anchor=anchor
                )
            prior = max(
                [
                    x.after
                    for _, x in s.available(
                        s.db.scalars(
                            s._rows(CHANGE).filter_by(group_id=topic.id, quarantined=False)
                        )
                    )
                ],
                default=0,
            )
            s.save(
                CHANGE,
                OpinionChange(
                    sources=[Ref.record(topic), *g.refs],
                    origin=g.origin,
                    position=result.position,
                    weight=result.weight,
                    limitation=result.limitation,
                    test=result.test,
                    before=prior,
                    after=prior + 1,
                    event_at=s.instant,
                    resolver=g.resolver,
                ),
                group=topic.id,
                anchor=s.address(CHANGE, [anchor, g.origin]),
            )
            return done(s)

        if scheduled:
            from ada.background_jobs import generate

            require(body.action == "consider")
            owner, unit, window = scheduled
            return generate(
                f,
                owner,
                sid,
                unit,
                window,
                "positions",
                Evaluation,
                prepare,
                publish,
                validate=valid,
            )

        with f.protected_change(principal, sid, erases=body.action != "consider") as (
            db,
            user,
            fence,
        ):
            s = access(db, user)
            if (page := replay(s)) is not None:
                return page
            if body.action != "consider":
                row = s.by_id(key)
                require(
                    row.kind == (TOPIC if body.action == "drop" else CHANGE), 404, "view_missing"
                )
                current = next((v for v in self.page(s).items if str(v.id) == row.group_id), None)
                require(current and current.stamp == body.stamp)
                if body.action == "withdraw":
                    require(any(str(x.id) == key for x in current.changes))
                linked = dependent_rows(s.db, user, s.history, {("record", row.id)})
                fence()
                s.save(BLOCK, OpinionBlock(), anchor=row.anchor)
                s.history.erase(db, user, [*linked, row])
                return done(s)
            capture(s)
        return f.generation.run(
            principal,
            sid,
            "opinions",
            body.expected_revision,
            "positions",
            Evaluation,
            prepare,
            publish,
            validate=valid,
        )


def opinion_routes(api, f, auth):
    p = f.positions = Positions(f)
    path = "/v1/scopes/{scope_id}/positions"

    @api.get(path, response_model=Page)
    def read_positions(
        scope_id: UUID,
        request: UUID | None = None,
        resolver: Literal["argument", "study", "notebook"] = "argument",
        principal=auth,
    ):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, "opinions")
            return p.page(
                Records(f.history, db, user, sid, instant=p.clock()),
                str(request) if request else None,
                resolver,
            )

    @api.post(path, response_model=Page)
    def write_position(scope_id: UUID, body: Action, principal=auth):
        return p.act(principal, str(scope_id), body)
