"""Bounded, local calendar-day views over currently authorized sources."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator
from sqlalchemy import select

from ada.energy import SPAN
from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.observations import LOCAL_PLAYER
from ada.proposals import fingerprint
from ada.schedule_models import Schedule, ScheduleConsent, ScheduleOccurrence
from ada.schedule_time import zone
from ada.work_contracts import WorkInput
from ada.work_models import WorkItem

Source = Literal[
    "notes",
    "objects",
    "people",
    "projects",
    "journal_index",
    "energy",
    "listening",
    "steps",
    "heart",
    "sleep",
    "work",
    "schedules",
]
Day = Annotated[str, Field(pattern=r"^\d{4}-\d\d-\d\d$")]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]


class Period(WorkInput):
    start: Day
    end: Day
    timezone: str = Field(min_length=1, max_length=80)
    sources: list[Source] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def check(self):
        zone(self.timezone)
        a, b = date.fromisoformat(self.start), date.fromisoformat(self.end)
        if not (
            1971 <= a.year <= b.year <= 2099
            and 0 <= (b - a).days < 366
            and len(set(self.sources)) == len(self.sources)
        ):
            raise ValueError("Check selected sources and date range")
        return self


class LifeQuery(Period):
    query: str = Field(default="", max_length=120)
    similar: StrictBool = False
    rating: int | None = Field(default=None, strict=True, ge=1, le=5)
    offset: int = Field(default=0, strict=True, ge=0)
    expected_snapshot: Digest | None = None

    @model_validator(mode="after")
    def stable(self):
        if self.offset and not self.expected_snapshot:
            raise ValueError("Refresh the first page")
        return self


class Fact(WorkInput):
    source: Source
    record_id: UUID
    revision: int
    at: int
    day: Day
    original_offset: int | None = None
    original_zone: str | None = None
    evidence: Literal["owner", "reviewed", "recorded", "schedule", "status"]
    label: str
    text: str = ""
    fragment: bool = False
    rating: int | None = None
    minutes: int | None = None
    started: int | None = None
    value: int | None = None


class Coverage(WorkInput):
    records: int
    days: int
    missing: int


class LifePage(WorkInput):
    items: list[Fact]
    matched: list[str]
    conflicts: list[str]
    excluded: list[Source]
    coverage: dict[Source, Coverage]
    snapshot: Digest
    next_offset: int | None = None
    clarifier: str | None = None


def changed():
    raise ServiceError(409, "life_changed")


def bounded(rows, n=8192):
    for index, row in enumerate(rows):
        if index >= n:
            raise ServiceError(409, "history_limit")
        yield row


def sealed(s, db, user, scope, key, kind):
    rows = db.scalars(
        select(HistoryRecord)
        .filter_by(
            owner_id=user.id,
            scope_id=scope,
            epoch=user.data_epoch,
            kind=kind,
            group_id=key,
            quarantined=False,
        )
        .order_by(HistoryRecord.revision.desc(), HistoryRecord.id)
        .limit(8193)
    )
    yield from s.history.read_many(db, user, scope, bounded(rows))


def sensor(source, item, correction):
    fields = {"original_offset": item["end_offset"], "started": item["start"]}
    if source == "sleep":
        minutes = (item["end"] - item["start"]) // 60000
        fields.update(label="Recorded sleep interval", text=f"{minutes} min", minutes=minutes)
    elif source == "listening":
        title = correction.get("title") or item["title"]
        artist = correction.get("artist") or item["artist"]
        fields.update(
            label=title,
            text=f"{artist} · {item['played_ms']} ms",
            minutes=item["played_ms"] // 60000,
        )
    else:
        fields.update(
            label="Steps" if source == "steps" else "Heart rate sample",
            text=str(item["value"]),
            value=item["value"],
        )
    return fields


def collect(s, db, user, scope, q):
    tz = zone(q.timezone)
    now = s.clock()

    def local(ms):
        return datetime.fromtimestamp(ms / 1000, tz).date().isoformat()

    if q.start > local(now):
        raise ServiceError(422, "life_dates")
    excluded = []
    facts = []
    revisions = {}
    for source in q.sources:

        def add(rid, rev, ms, kind, label, text="", **kw):
            if ms > now:
                return
            day = local(ms)
            if q.start <= day <= q.end:
                if len(facts) >= 4096:
                    raise ServiceError(409, "history_limit")
                facts.append(
                    Fact(
                        source=source,
                        record_id=rid,
                        revision=rev,
                        at=ms,
                        day=day,
                        evidence=kind,
                        label=label,
                        text=text[:480],
                        fragment=len(text) > 480,
                        **kw,
                    )
                )

        if source == "work":
            rows = db.scalars(
                select(WorkItem).filter_by(owner_id=user.id, scope_id=scope, epoch=user.data_epoch)
            )
            for row in bounded(rows):
                if row.fields.get("pins") or row.fields.get("origin_request_id"):
                    continue
                add(
                    row.id,
                    row.revision,
                    row.updated_at,
                    "status",
                    row.kind + " · " + row.status,
                    row.fields["description"],
                    original_zone=row.fields.get("timezone"),
                )
        elif source == "schedules":
            consent = db.get(ScheduleConsent, user.id)
            if not consent or not consent.enabled:
                excluded.append(source)
                continue
            revisions[source] = consent.revision
            rows = db.execute(
                select(ScheduleOccurrence, Schedule)
                .join(
                    Schedule,
                    (Schedule.owner_id == ScheduleOccurrence.owner_id)
                    & (Schedule.id == ScheduleOccurrence.schedule_id),
                )
                .where(
                    Schedule.owner_id == user.id,
                    Schedule.scope_id == scope,
                    Schedule.epoch == user.data_epoch,
                    Schedule.status.in_(["active", "completed"]),
                    Schedule.consent_revision == consent.revision,
                    Schedule.generation == ScheduleOccurrence.generation,
                    ScheduleOccurrence.status == "delivered",
                    Schedule.source_version_id.is_(None),
                )
                .limit(8193)
            )
            for occ, plan in bounded(rows):
                add(
                    occ.id,
                    occ.generation,
                    occ.scheduled_for,
                    "schedule",
                    "Scheduled time · reminder delivered",
                    original_zone=(plan.definition or {}).get("timezone"),
                )
        elif source in ("sleep", "steps", "listening", "heart"):
            if not s.sensors.available(source):
                excluded.append(source)
                continue
            key, _, _, a = s.sensors.panel(db, user, scope, source)
            if not a.enabled or source == "listening" and a.origin != LOCAL_PLAYER:
                excluded.append(source)
                continue
            revisions[source] = a.revision
            seen = set()
            for row, d in sealed(s.sensors, db, user, scope, key, "sensor_record"):
                if d["source"] != source or d["origin"] != a.origin or d["received_at"] > now:
                    continue
                i = d["item"]
                if i.get("deleted"):
                    continue
                sig = (i["start"], i["end"], i.get("track_id"), i.get("played_ms"), i.get("value"))
                if sig in seen:
                    continue
                seen.add(sig)
                add(
                    row.id,
                    row.revision,
                    i["end"],
                    "recorded",
                    **sensor(source, i, d["correction"] or {}),
                )
        elif source == "energy":
            svc = s.personal
            if not svc.available(source):
                excluded.append(source)
                continue
            key, _, a = svc.grant(db, user, scope, source)
            if not a.enabled:
                excluded.append(source)
                continue
            revisions[source] = a.revision
            for row, d in sealed(svc, db, user, scope, key, "energy_entry"):
                if d["at"] + SPAN > now and d["origin"] in ("report", "correction"):
                    add(row.id, row.revision, d["at"], "owner", "Energy", d["level"])
        else:
            if not s.enabled(db, user, scope, source):
                excluded.append(source)
                continue
            revisions[source] = s.notes.grant(db, user, scope, source)[2].revision
            for n in s.notes.records(db, user, scope, source, 1024):
                add(
                    n.record_id,
                    n.revision,
                    n.observed_at,
                    "reviewed" if source in ("projects", "journal_index") else "owner",
                    n.title,
                    n.text,
                    rating=n.feeling,
                )
    facts.sort(key=lambda x: (x.at, x.source, str(x.record_id)), reverse=True)
    token = fingerprint(
        [
            user.id,
            user.data_epoch,
            scope,
            q.model_dump(mode="json", exclude={"expected_snapshot", "offset"}),
            revisions,
            excluded,
            [x.model_dump(mode="json") for x in facts],
        ]
    )
    return facts, excluded, token


def coverage(q, facts, excluded):
    size = (date.fromisoformat(q.end) - date.fromisoformat(q.start)).days + 1
    result = {}
    for source in q.sources:
        if source in excluded:
            continue
        values = [item.day for item in facts if item.source == source]
        days = len(set(values))
        result[source] = Coverage(records=len(values), days=days, missing=size - days)
    return result


def search(owner, scope, p, s, q):
    with s.locked(owner, scope, p, "life") as (db, user, _):
        facts, excluded, token = collect(s, db, user, scope, q)
        if q.expected_snapshot and q.expected_snapshot != token:
            changed()
        ratings = {}
        for f in facts:
            if f.rating:
                ratings.setdefault(f.day, set()).add(f.rating)
        conflicts = {d for d, values in ratings.items() if len(values) > 1}
        term = q.query.strip().casefold()
        clarifier = None
        matched = {x.day for x in facts if term in (x.label + " " + x.text).casefold()}
        if q.similar and not q.rating:
            clarifier = "Which feeling rating from 1 to 5 should I compare? Energy and activity cannot answer that."
            matched.clear()
        if q.rating:
            matched &= {d for d, values in ratings.items() if values == {q.rating}}
            if not ratings:
                clarifier = "Choose reviewed notes with a feeling rating in this period."
        results = [x for x in facts if x.day in matched]
        end = q.offset + 32
        return LifePage(
            items=results[q.offset : end],
            matched=sorted(matched, reverse=True),
            next_offset=end if end < len(results) else None,
            coverage=coverage(q, facts, excluded),
            snapshot=token,
            clarifier=clarifier,
            conflicts=sorted(conflicts),
            excluded=excluded,
        )
