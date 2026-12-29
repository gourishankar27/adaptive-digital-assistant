"""Explicit observation comparisons and private logs. No action, goal, or schedule mutation."""

from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select

from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.life_search import Day, Period, changed, collect
from ada.private_history import Title
from ada.private_sources import SourceWrite, check_revision
from ada.proposals import fingerprint
from ada.schedule_time import zone
from ada.work_contracts import WorkInput


class Comparison(Period):
    group: Literal["weekdays", "weekends"]
    minutes: int = Field(ge=1, le=1440, strict=True)

    @model_validator(mode="after")
    def restrict(self):
        if set(self.sources) != {"notes", "sleep"}:
            raise ValueError("Choose only reviewed ratings and sleep")
        return self


class Pair(WorkInput):
    day: str
    minutes: int
    rating: int
    sleep_id: UUID
    sleep_revision: int
    note_id: UUID
    note_revision: int


class Pattern(WorkInput):
    pairs: list[Pair]
    eligible: int
    missing_nights: int
    unmatched: list[str]
    above: int
    below: int
    summary: str
    proposal: str | None
    caution: str = "A difference cannot establish cause. Workload, time shifts, illness, missed sync or selective reporting may explain it. Do not change medical care."


def compare(owner, scope, p, s, q):
    with s.locked(owner, scope, p, "life") as (db, user, _):
        facts, excluded, _ = collect(s, db, user, scope, q)
        if excluded:
            raise ServiceError(409, "source_disabled")
        today = datetime.fromtimestamp(s.clock() / 1000, zone(q.timezone)).date()
        start = date.fromisoformat(q.start)
        pairs = []
        missing = eligible = 0
        unmatched = []
        while start <= min(today, date.fromisoformat(q.end)):
            d = start.isoformat()
            weekend = start.weekday() >= 5
            start += timedelta(days=1)
            if weekend != (q.group == "weekends"):
                continue
            eligible += 1
            nights = [x for x in facts if x.source == "sleep" and x.day == d]
            ratings = [x for x in facts if x.rating and x.day == d]
            if not nights:
                missing += 1
            if len(nights) != 1 or len(ratings) != 1 or ratings[0].at < nights[0].at:
                unmatched.append(d)
                continue
            night, rating = nights[0], ratings[0]
            pairs.append(
                Pair(
                    day=d,
                    minutes=night.minutes,
                    rating=rating.rating,
                    sleep_id=night.record_id,
                    sleep_revision=night.revision,
                    note_id=rating.record_id,
                    note_revision=rating.revision,
                )
            )
        above = [x.rating for x in pairs if x.minutes >= q.minutes]
        below = [x.rating for x in pairs if x.minutes < q.minutes]
        summary = "Too few comparable days. Keep the raw observations."
        proposal = None
        if min(len(above), len(below)) >= 3:
            summary = f"Average self-rating for intervals of at least {q.minutes} minutes was {sum(above) / len(above):.2f} across {len(above)} days and {sum(below) / len(below):.2f} across {len(below)} shorter days."
            if sum(above) * len(below) != sum(below) * len(above):
                proposal = "Would a small evening preparation routine change how the next day goes? Choose your own outcome and stop rule."
        return Pattern(
            pairs=pairs,
            eligible=eligible,
            missing_nights=missing,
            unmatched=unmatched,
            above=len(above),
            below=len(below),
            summary=summary,
            proposal=proposal,
        )


class TrialPlan(WorkInput):
    question: Title
    timezone: str = Field(max_length=80)
    baseline: Day
    start: Day
    end: Day
    change: Title
    outcome: Title
    stop_rule: Title
    review_day: Day

    @model_validator(mode="after")
    def dates(self):
        zone(self.timezone)
        a, b, c, d = map(date.fromisoformat, (self.baseline, self.start, self.end, self.review_day))
        if not all(
            x.strip() for x in (self.change, self.outcome, self.stop_rule, self.question)
        ) or not (a < b <= c <= d and (d - a).days <= 180 and a.year >= 1971 and d.year <= 2099):
            raise ValueError("Choose baseline, trial, and review in order")
        return self


Outcome = Literal["met", "missed", "unchanged", "worse"]


class TrialWrite(SourceWrite):
    action: Literal["accept", "record", "stop"]
    review: Literal["confirm"]
    revision: int = Field(ge=0, strict=True)
    record_id: UUID
    plan: TrialPlan | None = None
    day: Day | None = None
    result: Outcome | None = None

    @model_validator(mode="after")
    def exact(self):
        if self.day:
            date.fromisoformat(self.day)
        if (
            self.record_id == self.operation_id
            or (self.action == "accept") != (self.plan is not None)
            or (self.action == "accept") != (self.revision == 0)
            or (self.action == "record") != (self.day is not None)
            or (self.action == "record") != (self.result is not None)
        ):
            raise ValueError("Review one exact trial operation")
        return self


class Trial(WorkInput):
    record_id: UUID
    revision: int
    plan: TrialPlan
    stopped: bool
    review_due: bool
    log: dict[Day, Outcome]
    baseline_count: int
    trial_count: int
    summary: str


class Trials(WorkInput):
    items: list[Trial]


def today(at, plan):
    return datetime.fromtimestamp(at / 1000, zone(plan.timezone)).date().isoformat()


def render(row, data, at):
    plan = TrialPlan(**data["plan"])
    log = data["log"]
    before = [v for k, v in log.items() if k < plan.start]
    during = [v for k, v in log.items() if k >= plan.start]
    base = (date.fromisoformat(plan.start) - date.fromisoformat(plan.baseline)).days
    span = (date.fromisoformat(plan.end) - date.fromisoformat(plan.start)).days + 1
    summary = (
        f"Baseline met on {before.count('met')} of {len(before)} logged days ({base} planned). "
        f"Trial met on {during.count('met')} of {len(during)} logged days ({span} planned). "
        f"Trial unchanged on {during.count('unchanged')}, worse on {during.count('worse')}. "
        "Unlogged dates are unknown. This is not proof of cause."
    )
    return Trial(
        record_id=row.id,
        revision=row.revision,
        plan=plan,
        log=log,
        stopped=data["stopped"],
        review_due=today(at, plan) >= plan.review_day,
        baseline_count=len(before),
        trial_count=len(during),
        summary=summary,
    )


def invalid():
    raise ServiceError(422, "life_dates")


def trials(owner, scope, p, s, b=None):
    with s.locked(owner, scope, p, "life") as (db, user, a):
        group = s.grant(db, user, scope, "life")[0]
        now = s.clock()
        rows = list(
            db.scalars(
                select(HistoryRecord)
                .filter_by(
                    owner_id=owner,
                    scope_id=scope,
                    epoch=user.data_epoch,
                    group_id=group,
                    kind="trial_record",
                    quarantined=False,
                )
                .order_by(HistoryRecord.created_at.desc())
                .limit(33)
            )
        )
        if not b:
            return Trials(
                items=[render(r, d, now) for r, d in s.history.read_many(db, user, scope, rows)]
            )
        check_revision(a, b)
        op, key = str(b.operation_id), str(b.record_id)
        digest = fingerprint([owner, scope, b.model_dump(mode="json")])
        row = next((r for r in rows if r.id == key), None)
        prior = db.get(HistoryRecord, (owner, op))
        if prior:
            if (
                not row
                or prior.kind != "history_receipt"
                or prior.group_id != key
                or prior.quarantined
                or prior.scope_id != scope
                or row.revision != b.revision + 1
                or s.history.read(db, user, scope, prior)["binding"] != digest
            ):
                changed()
            return render(row, s.history.read(db, user, scope, row), now)
        if b.action == "accept":
            if db.get(HistoryRecord, (owner, key)):
                changed()
            if len(rows) >= 32:
                raise ServiceError(409, "history_limit")
            if b.plan.start < today(now, b.plan):
                invalid()
            plan = b.plan.model_dump(mode="json")
            data = dict(
                source="trials",
                title=b.plan.question,
                text=" ".join(plan.values()),
                expires_at=None,
                subject_ids=[],
                parent_ids=[],
                links={},
                plan=plan,
                stopped=False,
                log={},
            )
            row = s.history.add(db, user, scope, key, "trial_record", data, group=group)
        else:
            if not row:
                raise ServiceError(404, "history_not_found")
            data = s.history.read(db, user, scope, row)
            if row.revision != b.revision or data["stopped"]:
                changed()
            if b.action == "stop":
                data["stopped"] = True
            else:
                plan = TrialPlan(**data["plan"])
                if not plan.baseline <= b.day <= min(today(now, plan), plan.end):
                    invalid()
                data["log"][b.day] = b.result
            s.history.replace(db, user, scope, row, data)
        s.history.add(db, user, scope, op, "history_receipt", {"binding": digest}, group=key)
        return render(row, data, now)
