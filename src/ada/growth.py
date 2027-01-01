"""A read-only weekly projection. Counts have no path back into selection policy."""

from collections import defaultdict
from datetime import date, timedelta
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import select

from ada.diary import bounds, context
from ada.features import require
from ada.history_models import HistoryRecord as Row
from ada.interests import permissions
from ada.memory_changes import verified
from ada.memory_visibility import history_condition
from ada.models import Claim, Conversation, Event, Request, RetrievalTrace, Source, SourceVersion
from ada.records import DAY, Records
from ada.shelf import approved
from ada.time_sense import local, zone

NAMES = {
    "facts": "Kept facts · currently active verified saves",
    "notes": "From owner notes",
    "chat": "From owner chat",
    "open": "Questions opened and still open",
    "corrections": "Answers marked wrong per 100 eligible answers",
    "helpful": "Helpful among explicitly rated ideas",
    "mistimed": "Bad timing among explicitly rated ideas",
    "quiet": "Deliberate silence among settled choices",
    "failures": "Unavailable among attempted choices",
}
RATES = {"corrections", "helpful", "mistimed", "quiet", "failures"}
CAP = 2000
POLICY = "weekly-observations-v1"


class EvidencePoint(BaseModel):
    id: UUID
    at: int
    label: str
    included: bool


class GrowthCell(BaseModel):
    metric: str
    label: str
    count: int | None
    total: int | None
    rate: float | None
    coverage: str


class GrowthWeek(BaseModel):
    start: date
    end: date
    complete: bool
    cells: list[GrowthCell]


class Growth(BaseModel):
    scope_id: UUID
    stamp: UUID
    policy: str
    zone: str
    weeks: list[GrowthWeek]
    items: list[EvidencePoint]
    more: bool
    chart: bool


def bucket(at, name):
    day = local(at, zone(name)).date()
    return (day - timedelta(days=day.weekday())).isoformat()


class Tallies:
    def __init__(self):
        self.entries = defaultdict(dict)
        self.disabled = set()
        self.partial = set()
        self.policies = defaultdict(set)

    def add(self, week, key, identity, source, at, label, included=True):
        self.entries[week, key][identity] = EvidencePoint(
            id=source, at=at, label=label, included=included
        )

    def values(self, week, key):
        return sorted(self.entries.get((week, key), {}).values(), key=lambda x: (-x.at, str(x.id)))

    def cell(self, week, key, cutoff, name):
        rows = self.values(week, key)
        flags = []
        count = sum(1 for row in rows if row.included)
        total = len(rows)
        if key in self.disabled:
            return GrowthCell(
                metric=key,
                label=NAMES[key],
                count=None,
                total=None,
                rate=None,
                coverage="source off",
            )
        if key in self.partial:
            flags.append("partial scan")
        if key in RATES:
            if bounds(date.fromisoformat(week), name)[0] < cutoff:
                flags.append("retention boundary")
            if len(self.policies[week]) > 1:
                flags.append("mixed prompt policies")
            if not total:
                flags.append("no observations")
            elif total < 10:
                flags.append("insufficient history")
        return GrowthCell(
            metric=key,
            label=NAMES[key],
            count=count,
            total=total if key in RATES else None,
            rate=round(100 * count / total, 1)
            if key in RATES and total and "mixed prompt policies" not in flags
            else None,
            coverage=", ".join(flags) or "observed",
        )


def project(s, state, start, name):
    db, uid, sid = s.db, s.user.id, s.scope
    center = s.instant
    result = Tallies()

    def on(k):
        return approved(state, k)

    def rows(kind, keys):
        query = (
            s._rows(kind)
            .where(Row.quarantined.is_(False), Row.created_at.between(start, center))
            .order_by(Row.created_at.desc(), Row.id)
        )
        raw = list(db.scalars(query.limit(CAP + 1)))
        if len(raw) > CAP:
            result.partial.update(keys)
        return s.available(raw[:CAP])

    turns = {}
    if on("said_by"):
        # Only authorship decisions still bound to the original owner turn qualify.
        marked = {
            r.anchor: d
            for r, d in rows("said_by", RATES)
            if any(x.origin in {"typed", "reviewed_voice"} for x in d.spans)
        }
        query = (
            select(
                Request.id,
                Request.finished_at,
                RetrievalTrace.plan,
                Request.conversation_id,
                Request.started_at,
                Event.content,
                Event.id,
            )
            .select_from(Request)
            .join(
                Event,
                (Event.request_id == Request.id)
                & (Event.owner_id == Request.owner_id)
                & (Event.role == "user")
                & (Event.trust_class == "user_explicit"),
            )
            .join(Conversation, Request.conversation_id == Conversation.id)
            .join(
                RetrievalTrace,
                (RetrievalTrace.request_id == Request.id)
                & (RetrievalTrace.owner_id == Request.owner_id),
            )
            .where(
                Request.owner_id == uid,
                Conversation.owner_id == uid,
                Conversation.scope_id == sid,
                RetrievalTrace.scope_id == sid,
                Request.status == "completed",
                Request.finished_at.between(start, center),
                history_condition(),
            )
            .order_by(Request.finished_at.desc(), Request.id)
            .limit(CAP + 1)
        )
        raw = db.execute(query).all()
        if len(raw) > CAP:
            result.partial.update(RATES)
        authors = {}
        for rid, at, plan, cid, began, words, eid in raw[:CAP]:
            if (
                rid not in marked
                or plan.get("no_derivation")
                or not plan.get("enabled")
                or plan.get("time_mode") != "current"
            ):
                continue
            data = marked[rid]
            if not any(x.kind == "version" and x.id == eid for x in data.sources):
                continue
            previous = list(
                db.scalars(
                    select(Event.content)
                    .filter_by(owner_id=uid, conversation_id=cid, role="assistant")
                    .where(Event.created_at <= began)
                    .order_by(Event.created_at.desc())
                    .limit(40)
                )
            )
            spans = [
                (x.start, x.end)
                for x in data.spans
                if x.origin in {"typed", "reviewed_voice"}
                and (part := words[x.start : x.end].strip())
                and not any(part.casefold() in text.casefold() for text in previous)
            ]
            if not spans:
                continue
            authors[rid] = spans
            turns[rid] = at
            result.policies[bucket(at, name)].add(plan.get("prompt_version", "unknown"))
    else:
        result.disabled.update(RATES)

    if on("memory_changes"):
        query = (
            select(Claim)
            .where(
                Claim.owner_id == uid,
                Claim.scope_id == sid,
                Claim.status == "active",
                Claim.created_at.between(start, center),
                Claim.valid_from <= center,
                Claim.valid_to.is_(None) | (Claim.valid_to > center),
            )
            .order_by(Claim.created_at.desc(), Claim.id)
            .limit(CAP + 1)
        )
        facts = list(db.scalars(query))
        if len(facts) > CAP:
            result.partial.update(("facts", "notes", "chat"))
        for fact in facts[:CAP]:
            if not verified(s, fact):
                continue
            version = db.get(SourceVersion, fact.source_version_id)
            source = db.scalar(
                select(Source).filter_by(owner_id=uid, scope_id=sid, id=version.source_id)
            )
            if source is None or source.created_at > center:
                continue
            label = "notes"
            if source.kind == "chat_event":
                event = db.scalar(
                    select(Event).filter_by(
                        owner_id=uid, id=source.event_id, role="user", trust_class="user_explicit"
                    )
                )
                if (
                    not event
                    or event.request_id not in turns
                    or not any(
                        a <= fact.span_start and fact.span_end <= b
                        for a, b in authors[event.request_id]
                    )
                ):
                    continue
                label = "chat"
            elif source.kind != "user_note":
                continue
            for key in ("facts", label):
                result.add(
                    bucket(fact.created_at, name),
                    key,
                    fact.id,
                    fact.id,
                    fact.created_at,
                    "Owner note" if label == "notes" else "Owner chat",
                )
        if not on("said_by"):
            result.disabled.add("chat")
            result.partial.add("facts")
        if "corrections" in result.partial:
            result.partial.update(("facts", "chat"))
    else:
        result.disabled.update(("facts", "notes", "chat"))

    areas = permissions(s)[0] if on("curiosity_open") else []
    if areas:
        for row, value in rows("interest", ["open"]):
            if value.area in areas and not value.retired and not value.quiet:
                result.add(
                    bucket(row.created_at, name),
                    "open",
                    row.id,
                    row.id,
                    row.created_at,
                    "Open question · " + value.area,
                )
    else:
        result.disabled.add("open")

    def eligible(value):
        return next(
            (src.id for src in value.sources if src.kind == "request" and src.id in turns), None
        )

    wrong = {}
    if on("ideas"):
        ratings = {}
        for row, value in rows("idea_outcome", ["helpful", "mistimed", "corrections"]):
            rid = eligible(value)
            if rid and value.action in ("helped", "bad_timing", "wrong", "ineffective"):
                ratings.setdefault(value.offer, (row, value, rid))
        for row, value, rid in ratings.values():
            at = turns[rid]
            for key, match in (("helpful", "helped"), ("mistimed", "bad_timing")):
                result.add(
                    bucket(at, name),
                    key,
                    value.offer,
                    row.id,
                    at,
                    value.action.replace("_", " "),
                    value.action == match,
                )
            if value.action == "wrong":
                wrong[rid] = row.id
    else:
        result.disabled.update(("helpful", "mistimed"))
    if on("style"):
        for row, value in rows("style_vote", ["corrections"]):
            if (rid := eligible(value)) and value.signal == "wrong":
                wrong[rid] = row.id
    if on("style") or on("ideas"):
        for rid, at in turns.items():
            result.add(
                bucket(at, name),
                "corrections",
                rid,
                wrong.get(rid, rid),
                at,
                "Marked wrong" if rid in wrong else "Eligible answer",
                rid in wrong,
            )
    else:
        result.disabled.add("corrections")

    if on("mind"):
        priorities = {"timeout": 1, "invalid": 1, "abstained": 2, "authorized": 3, "rendered": 4}
        features = {
            "ideas": "ideas",
            "curiosity": "curiosity_open",
            "goal": "goal_coaching_v1",
            "association": "recall",
            "followup": "followups",
            "correction": "corrections",
            "requested_return": "followups",
            "other": "mind",
        }
        settled = {}
        for row, value in rows("decision", ["quiet", "failures"]):
            rid = eligible(value)
            if (
                not rid
                or value.outcome not in priorities
                or not on(features.get(value.producer, ""))
            ):
                continue
            key = (rid, value.producer)
            if (
                key not in settled
                or priorities[value.outcome] > priorities[settled[key][1].outcome]
            ):
                settled[key] = (row, value)
        for key, (row, value) in settled.items():
            at = turns[key[0]]
            label = value.producer + " · " + value.outcome
            failure = value.outcome in ("timeout", "invalid")
            result.add(bucket(at, name), "failures", key, row.id, at, label, failure)
            if not failure:
                result.add(
                    bucket(at, name), "quiet", key, row.id, at, label, value.outcome == "abstained"
                )
    else:
        result.disabled.update(("quiet", "failures"))
    return result


def growth_routes(api, f, auth):
    @api.get("/v1/me/growth", response_model=Growth)
    def growth(
        scope_id: UUID,
        weeks: int = Query(12, ge=1, le=14),
        start: date | None = None,
        metric: str | None = None,
        stamp: UUID | None = None,
        offset: int = Query(0, ge=0, le=5000),
        principal=auth,
    ):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "growth")
            s = Records(f.history, db, user, sid)
            name, revision, instant = context(f, s, state)
            today = instant.date()
            top = today - timedelta(days=today.weekday())
            starts = [top - timedelta(weeks=i) for i in range(weeks)]
            with s.read_index():
                counts = project(s, state, bounds(starts[-1], name)[0], name)
            result = []
            identity = []
            for first in starts:
                label = first.isoformat()
                cells = [counts.cell(label, key, s.instant - 30 * DAY, name) for key in NAMES]
                result.append(
                    GrowthWeek(
                        start=first,
                        end=min(today, first + timedelta(days=6)),
                        complete=first != top,
                        cells=cells,
                    )
                )
                for cell in cells:
                    identity.append(
                        [
                            label,
                            cell.metric,
                            cell.coverage,
                            [
                                [str(x.id), x.at, x.label, x.included]
                                for x in counts.values(label, cell.metric)
                            ],
                        ]
                    )
            key = s.address(
                "decision", [POLICY, name, today.isoformat(), revision, state.revision, identity]
            )
            details = []
            if start or metric or stamp or offset:
                require(
                    start in starts
                    and metric in NAMES
                    and metric not in counts.disabled
                    and key == str(stamp),
                    404,
                    "growth_changed",
                )
                details = counts.values(start.isoformat(), metric)
            return Growth(
                scope_id=sid,
                stamp=key,
                policy=POLICY,
                zone=name,
                weeks=result,
                items=details[offset : offset + 30],
                more=len(details) > offset + 30,
                chart=approved(state, "drawings"),
            )
