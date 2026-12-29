"""Opted-in, correctable energy check-ins. No passive microphone or effect on authority."""

from statistics import median
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, StrictBool
from sqlalchemy import select

from ada.history_models import HistoryRecord
from ada.personal import Reviewed, changed, invalid
from ada.private_sources import check_revision
from ada.work_contracts import WorkInput

DAY = 86400000
SPAN = 28 * DAY
Level = Literal["low", "steady", "high"]
Style = Literal["gentle", "direct", "neutral"]


class Signal(WorkInput):
    route: Literal["builtin", "wired", "bluetooth"]
    rate: int = Field(strict=True, ge=5, le=100)
    pause: int = Field(strict=True, ge=0, le=75)
    pitch: int = Field(strict=True, ge=70, le=420)
    energy: int = Field(strict=True, ge=350, le=20000)
    clean: StrictBool
    live: StrictBool
    alone: StrictBool
    well: StrictBool
    stable: StrictBool
    foreground: StrictBool
    unlocked: StrictBool


class EnergyInput(Reviewed):
    action: Literal["add", "correct", "erase"]
    level: Level | None = None
    style: Style = "neutral"
    signal: Signal | None = Field(default=None, repr=False)


class EnergyItem(WorkInput):
    record_id: UUID
    revision: int
    at: int
    expires_at: int
    level: Level | None
    confidence: Literal["reported", "low", "unknown"]
    origin: Literal["correction", "report", "estimate"]
    style: Style
    corrected: bool


class EnergyPage(WorkInput):
    items: list[EnergyItem]
    low: int
    high: int
    steady: int
    missing: int
    reply: str


def estimate(signal, baseline):
    if len(baseline) < 4 or len({t // DAY for t, _ in baseline}) < 3:
        return None
    votes = []
    for measure, margin, direction in (
        ("energy", 0.20, 1),
        ("rate", 0.15, 1),
        ("pause", 0.20, -1),
        ("pitch", 0.12, 1),
    ):
        center = median(item[measure] for _, item in baseline[-12:])
        delta = direction * (signal[measure] - center)
        if abs(delta) > max(1, margin * center):
            votes.append(1 if delta > 0 else -1)
    if abs(sum(votes)) >= 3:
        return "high" if sum(votes) > 0 else "low"
    return None


def timeline(rows):
    items = []
    prior = {}
    for row, data in sorted(rows, key=lambda t: (t[1]["at"], t[0].created_at, t[0].id)):
        signal = data.get("signal")
        at = data["at"]
        level = data.get("level")
        if signal:
            history = prior.setdefault(signal["route"], [])
            level = estimate(signal, [(t, item) for t, item in history if t < at])
            history.append((at, signal))
        items.append(
            EnergyItem(
                record_id=row.id,
                revision=row.revision,
                at=at,
                expires_at=at + SPAN,
                level=level,
                style=data["style"],
                origin=data["origin"],
                corrected=data["origin"] == "correction",
                confidence=("low" if level else "unknown") if signal else "reported",
            )
        )
    return list(reversed(items))


def response(items):
    first = items[0] if items else None
    reply = "Would you like a quick plan or a little room to think?"
    if first:
        if first.style == "direct":
            reply = "What is the next step?"
        elif first.style == "gentle" or first.level == "low":
            reply = "Would a smaller step help, or would you prefer a pause?"
        elif first.level == "high":
            reply = "Would you like to tackle a bigger step?"
    levels = [i.level for i in items]
    return EnergyPage(
        items=items,
        low=levels.count("low"),
        high=levels.count("high"),
        steady=levels.count("steady"),
        missing=levels.count(None),
        reply=reply,
    )


def apply(s, db, user, scope, source, key, body, rows, now):
    at = now
    correcting = body.action != "add"
    if correcting:
        if body.signal is not None:
            invalid()
        pair = next((pair for pair in rows if pair[0].id == str(body.record_id)), None)
        if not pair or pair[0].revision != body.revision:
            changed()
        at = pair[1]["at"]
        if body.action == "erase":
            if body.level:
                invalid()
            s.receipt(db, user, scope, body, source, pair[0].id)
        s.remove(db, user, [pair[0]])
        rows.remove(pair)
        if body.action == "erase":
            return
    elif body.record_id is not None or body.revision or len(rows) >= 64:
        changed()
    data = dict(
        at=at, style=body.style, origin="correction" if correcting else "report", level=body.level
    )
    if source == "tone" and not correcting:
        x = body.signal
        if (
            body.level
            or not x
            or not all((x.clean, x.live, x.alone, x.well, x.stable, x.foreground, x.unlocked))
        ):
            invalid()
        data.update(signal=x.model_dump(), origin="estimate", algorithm="acoustic-v1")
    elif not body.level or body.signal:
        invalid()
    rid = str(uuid4())
    s.receipt(db, user, scope, body, source, rid)
    row = s.history.add(db, user, scope, rid, "energy_entry", data, group=key, at=now)
    rows.append((row, data))


def check_in(owner, scope, p, s, source, body=None):
    with s.locked(owner, scope, p, source) as (db, user, a):
        if body:
            check_revision(a, body)
        key = s.grant(db, user, scope, source)[0]
        now = s.clock()
        records = db.scalars(
            select(HistoryRecord)
            .filter_by(
                owner_id=user.id,
                scope_id=scope,
                kind="energy_entry",
                group_id=key,
                epoch=user.data_epoch,
            )
            .where(HistoryRecord.created_at <= now)
        )
        active = []
        expired = []
        for row, data in s.history.read_many(db, user, scope, records):
            if data["at"] + SPAN <= now:
                expired.append(row)
            elif not row.quarantined:
                active.append((row, data))
        if expired:
            s.remove(db, user, expired)
        if body:
            apply(s, db, user, scope, source, key, body, active, now)
        return response(timeline(active))
