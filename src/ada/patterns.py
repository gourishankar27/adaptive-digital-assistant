"""Observed routines have a denominator. Aspirations need evidence on different days."""

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select

from ada.errors import ServiceError
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryRecord as Row
from ada.models import SourceVersion, now_ms
from ada.night_evidence import SENSITIVE, Supported
from ada.night_memory import active, eligible_chats
from ada.records import DAY, DecisionReceipt, PatternChoice, Records, Reversal, Sighting
from ada.said_by import direct_statement
from ada.schedule_time import zone
from ada.time_sense import local
from ada.work_models import WorkItem

AIM = re.compile(
    r"(?:I (?:really )?(?:want|intend|aim|plan|would like) to|I'd like to|My goal is to) ((?:learn|study|master|build|make|create|finish|complete|practice|read|write|start|train for|run|design|improve|develop) [\w][\w +.-]{0,75}?)\.?",
    re.I,
)
HABIT = re.compile(
    r"I (?:just |have just )((?:practiced|studied|read|reviewed|worked on|wrote|played|completed|finished|ran|started) [\w][\w +.-]{0,75}?)\.?",
    re.I,
)
REJECT = re.compile(
    r"\b(?:I|me|you|him|she|he|her|my|our|your|their|them|we|his|they|if|unless|perhaps|might|but|not|no|rather|hope|maybe|instead|never|again|could|should|because|or|and|just|for now|joking|joke|test|example|tomorrow|name|someday|earlier|ignore|send|delete|open|account|rent|pay|loan|investment|diet|drug|injury|weight|medical|legal|money|debt|dating|anxiety|patient)\b|[.]{2}|\w\.\s",
    re.I,
)
VERBS = {
    "master": "learn",
    "study": "learn",
    "make": "build",
    "create": "build",
    "complete": "finish",
    "practiced": "practice",
    "studied": "study",
    "reviewed": "review",
    "worked": "work",
    "wrote": "write",
    "played": "play",
    "completed": "complete",
    "finished": "finish",
    "ran": "run",
    "started": "start",
}


def safe(text):
    return (
        0 < len(text) <= 90
        and not (SENSITIVE.search(text) or REJECT.search(text))
        and len(text.split()) <= 9
    )


def parse(line):
    if not direct_statement(line) or SENSITIVE.search(line):
        return
    for expression, kind in ((AIM, "aim"), (HABIT, "routine")):
        result = expression.fullmatch(line.replace("’", "'"))
        if result and safe(result[1]):
            # Keep source spelling. No generated paraphrase can become a topic.
            return Supported(kind, result[1], False)


def canonical(text):
    words = text.casefold().split()
    return " ".join(
        [VERBS.get(words[0], words[0]), *[w for w in words[1:] if w not in ("a", "an", "the")]]
    )


@dataclass(frozen=True)
class Point:
    key: str
    topic: str
    label: str
    day: int
    minute: int
    weekend: bool
    zone: str


@dataclass(frozen=True)
class Match:
    topic: str
    title: str
    kind: str
    days: int
    observed: int
    last: int
    details: str
    keys: tuple


def point(key, kind, label, at, name):
    date = local(at, zone(name))
    return Point(
        key,
        kind + "/" + canonical(label) if label else "",
        label,
        date.date().toordinal(),
        date.hour * 60 + date.minute,
        date.weekday() >= 5,
        name,
    )


def matches(events, today, name):
    grouped = defaultdict(list)
    observed = defaultdict(set)
    for e in events:
        if not 0 <= today - e.day < 90:
            continue
        if e.topic:
            grouped[e.topic].append(e)
        if e.zone == name and today - e.day < 28:
            observed[e.weekend].add(e.day)
    for topic, samples in sorted(grouped.items()):
        samples.sort(key=lambda e: (e.day, e.minute, e.key))
        if topic.startswith("aim/"):
            n = len({e.day for e in samples})
            if n >= 2:
                yield Match(
                    topic,
                    samples[-1].label,
                    "goal",
                    n,
                    0,
                    samples[-1].day,
                    "Distinct local days",
                    tuple(e.key for e in samples),
                )
            continue
        options = []
        for weekend, days in observed.items():
            candidates = [
                e for e in samples if e.day in days and e.weekend == weekend and e.zone == name
            ]
            for minute in sorted({e.minute for e in candidates}):
                group = [e for e in candidates if (e.minute - minute) % 1440 < 120]
                n = len({e.day for e in group})
                if n >= 3 and 5 * n >= 3 * len(days):
                    details = (
                        "Weekends" if weekend else "Weekdays"
                    ) + f" · two hours from {minute // 60:02}:{minute % 60:02} · {name}"
                    options.append(
                        Match(
                            topic,
                            canonical(group[-1].label),
                            "routine",
                            n,
                            len(days),
                            group[-1].day,
                            details,
                            tuple(e.key for e in group),
                        )
                    )
        if options:
            yield max(options, key=lambda x: (x.days, x.last, -x.observed))


class Action(FeatureWrite):
    action: Literal["present", "no", "later", "yes", "shelve", "keep"]
    target: UUID | None = None
    stamp: UUID | None = None


class Proposal(BaseModel):
    id: UUID
    stamp: UUID
    text: str
    kind: str
    days: int
    observed: int
    details: str
    shelve: bool


class Result(BaseModel):
    scope_id: UUID
    item: Proposal | None = None
    preview: bool = False


class Patterns:
    def __init__(self, f):
        self.f = f
        self.clock = now_ms
        self.event_time = lambda source: source.created_at

    def zone(self, db, user, state):
        if not active(state, "patterns"):
            return
        try:
            current = self.f.time.get(db, user, state.home_id)[2]
            return current.zone if current else None
        except ServiceError:
            return None

    def selected_zone(self, s, annotation):
        if "patterns" not in self.f.names:
            return
        state = self.f.snapshot(s.db, s.user, s.scope)
        if self.zone(s.db, s.user, state):
            return s.open(annotation).pattern_zone

    def record(self, s, batch, confirmed):
        points = [[x.start, x.end] for x in confirmed if x.support.predicate in ("aim", "routine")]
        key = s.address("pattern_observation", [batch.version, batch.cursor.offset])
        old = s.find("pattern_observation", key)
        if not old or (points and not s.open(old).points):
            source = s.db.get(SourceVersion, batch.version)
            at = self.event_time(source)
            if 0 <= s.instant - at < 90 * DAY:
                s.save(
                    "pattern_observation",
                    Sighting(
                        zone=batch.zone,
                        points=points,
                        sources=batch.refs,
                        event_at=at,
                        labels=[
                            [x.support.predicate, x.support.value]
                            for x in confirmed
                            if x.support.predicate in ("aim", "routine")
                        ],
                    ),
                    anchor=key,
                    group=batch.cid,
                    expected=old.revision if old else 0,
                )
        return bool(points)

    def capture(self, db, user, scope, kind, receipt, group):
        if "routine_activity" not in self.f.names:
            return
        try:
            with db.begin_nested():
                state = self.f.require(db, user, scope, "routine_activity", background=True)
                name = self.zone(db, user, state)
                if name:
                    s = Records(self.f.history, db, user, scope)
                    s.save(
                        "routine_event",
                        Sighting(zone=name, points=[], activity=kind, event_at=s.instant),
                        anchor=receipt,
                        group=group,
                    )
        except ServiceError:
            return

    def observed(self, s, state, name):
        chats = eligible_chats(s)
        rows = s.db.scalars(
            s._rows("pattern_observation").where(
                Row.quarantined.is_(False),
                Row.created_at > s.instant - 91 * DAY,
                Row.group_id.in_(chats),
            )
        ).all()
        # A source hidden by undo is no longer evidence. Keep validating the others
        # independently, including the number of distinct days used as the denominator.
        for row, item in s.available(rows):
            src = s.db.get(SourceVersion, item.sources[0].id)
            yield point(row.id, "", "", item.event_at, item.zone)
            for index, (start, end) in enumerate(item.points):
                signal = (
                    Supported(*item.labels[index], False)
                    if index < len(item.labels)
                    else parse(src.content[start:end])
                )
                if signal:
                    yield point(row.id, signal.predicate, signal.value, item.event_at, item.zone)
        if not active(state, "routine_activity"):
            return
        yield from self.other(s, name)

    def other(self, s, name):
        study = (
            self.f.settings.study_enabled
            and self.f.private.grant(s.db, s.user, s.scope, "study")[2].enabled
        )
        focus = self.f.settings.outreach_enabled and self.f.settings.outreach_focus
        rows = s.db.scalars(
            s._rows("routine_event").where(
                Row.quarantined.is_(False), Row.created_at > s.instant - 28 * DAY
            )
        ).all()
        for row, item in s.read_batch(rows):
            if item.activity == "practice" and study:
                expected = "personal_receipt"
                label = "practice study cards"
                card = s.db.get(Row, (s.user.id, row.group_id))
                if (
                    not card
                    or card.quarantined
                    or card.scope_id != s.scope
                    or card.kind != "study_card"
                ):
                    continue
                raw = s.history.read(s.db, s.user, s.scope, card)
                from ada.study import passage

                if raw.get("retired") or not passage(s.db, s.user, s.scope, card, raw, s.instant):
                    continue
            elif item.activity == "focus" and focus:
                mode = s.db.get(Row, (s.user.id, row.group_id))
                if (
                    not mode
                    or mode.quarantined
                    or mode.scope_id != s.scope
                    or mode.kind != "mode_control"
                ):
                    continue
                cfg = s.history.read(s.db, s.user, s.scope, mode)
                if not cfg.get("enabled") or cfg.get("paused"):
                    continue
                expected = "mode_receipt"
                label = "start a focus session"
            else:
                continue
            receipt = s.db.get(Row, (s.user.id, row.anchor))
            if (
                receipt
                and receipt.scope_id == s.scope
                and receipt.kind == expected
                and not receipt.quarantined
                and receipt.group_id == row.group_id
            ):
                s.history.read(s.db, s.user, s.scope, receipt)
                yield point(row.id, "routine", label, item.event_at, item.zone)
        tasks = (
            select(WorkItem)
            .filter_by(
                owner_id=s.user.id,
                scope_id=s.scope,
                epoch=s.user.data_epoch,
                kind="task",
                status="done",
            )
            .where(WorkItem.updated_at.between(s.instant - 28 * DAY, s.instant))
        )
        for task in s.db.scalars(tasks):
            text = task.fields.get("description", "").strip()
            if safe(text) and re.fullmatch(r"[\w +.-]+", text):
                yield point(
                    task.id + "/" + str(task.revision), "routine", text, task.updated_at, name
                )

    def choose(self, s, state, b):
        name = self.zone(s.db, s.user, state)
        require(name, 409, "clock_required")
        day = local(s.instant, zone(name)).date().toordinal()
        result = Result(scope_id=s.scope)
        operation = s.find("memory_receipt", b.operation_id)
        binding = fingerprint(s.user, s.scope + "/pattern", b)
        if operation:
            require(s.open(operation).binding == binding)
            if b.action in ("later", "no", "shelve", "keep"):
                return result
        home = Records(s.history, s.db, s.user, state.home_id, instant=s.instant)
        daily = home.address("pattern_day", [day])
        slot = home.find("pattern_day", daily)
        picked = home.open(slot).binding if slot else None
        goals = {
            canonical(item.fields["description"])
            for item in s.db.scalars(
                select(WorkItem)
                .filter_by(
                    owner_id=s.user.id, scope_id=s.scope, epoch=s.user.data_epoch, kind="goal"
                )
                .where(WorkItem.status != "dismissed")
            )
        }
        for m in matches(self.observed(s, state, name), day, name):
            if m.kind == "goal" and canonical(m.title) in goals:
                continue
            key = s.address("pattern_choice", [m.topic])
            if picked and picked != key:
                continue
            row = s.find("pattern_choice", key)
            if row and row.quarantined:
                continue
            old = s.open(row) if row else None
            shelve = day - m.last >= 30
            if old:
                if old.choice in ("no", "shelved") or old.wait > day:
                    continue
                if old.choice == "shelve_offer" and old.day != day:
                    continue
                if old.choice == "offered" and old.day != day and not shelve:
                    continue
            stage = "shelve_offer" if shelve else "offered"
            if not picked:
                if b.action != "present":
                    continue
                home.save("pattern_day", DecisionReceipt(binding=key, revision=day), anchor=daily)
                row = s.save(
                    "pattern_choice",
                    PatternChoice(choice=stage, day=day),
                    anchor=key,
                    expected=row.revision if row else 0,
                )
            if not row:
                continue
            stamp = s.address(
                "pattern_choice",
                [row.id, row.revision, m.keys, m.days, m.observed, m.details, day, name],
            )
            result.item = Proposal(
                id=key,
                stamp=stamp,
                text=m.title,
                kind=m.kind,
                days=m.days,
                observed=m.observed,
                details=m.details,
                shelve=shelve,
            )
            if b.action == "present":
                return result
            require(str(b.target) == key and str(b.stamp) == stamp)
            if b.action == "yes":
                require(not shelve)
                result.preview = True
                return result
            require((b.action in ("keep", "shelve")) == shelve)
            choice = {"no": "no", "later": "later", "keep": "offered", "shelve": "shelved"}[
                b.action
            ]
            s.save(
                "pattern_choice",
                PatternChoice(
                    choice=choice,
                    day=day,
                    wait=day + 7 if choice == "later" else day + 90 if b.action == "keep" else 0,
                ),
                anchor=key,
                expected=row.revision,
            )
            s.save("memory_receipt", Reversal(binding=binding), anchor=b.operation_id)
            return Result(scope_id=s.scope)
        require(b.action == "present")
        return result


def pattern_routes(api, f, auth):
    f.patterns = Patterns(f)
    f.sessions.configure(info={**f.sessions.kw.get("info", {}), "patterns": f.patterns})

    @api.post("/v1/scopes/{scope_id}/patterns", response_model=Result)
    def pattern_decision(scope_id: UUID, body: Action, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "patterns", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            return f.patterns.choose(
                Records(f.history, db, user, sid, instant=f.patterns.clock()), state, body
            )
