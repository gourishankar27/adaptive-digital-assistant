"""Foreground, bounded sensor imports. Only the server commits a new cursor."""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from ada.errors import ServiceError
from ada.history_models import HistoryErasure, HistoryRecord
from ada.private_sources import (
    Access,
    Consent,
    PrivateSources,
    SourceWrite,
    check_revision,
    current_sequence,
)
from ada.proposals import fingerprint
from ada.work_contracts import WorkInput

DAY = 86400000
VERSION = "ada-observations-v1"
Source = Literal["sleep", "steps", "heart", "listening"]
LOCAL_PLAYER = "dev.ada.localplayer"
Label = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")]
Moment = Annotated[
    int, Field(strict=True, ge=0, le=4102444800000, json_schema_extra={"format": "int64"})
]
Offset = Annotated[int, Field(strict=True, ge=-1080, le=1080)]
Origin = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_.]{1,150}$")]
External = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,120}$")]
Cursor = Annotated[str, Field(min_length=1, max_length=8192)]


class Choice(Consent):
    origin: Origin
    automatic: StrictBool = False


class Panel(Access):
    origin: str | None = None
    automatic: bool = False
    cursor_revision: int = 0
    next_cursor: Cursor | None = Field(default=None, repr=False)
    last_sync: Moment | None = None


class Reading(WorkInput):
    external_id: External
    source_version: Moment
    deleted: StrictBool = False
    start: Moment | None = None
    end: Moment | None = None
    offset: Offset | None = None
    end_offset: Offset | None = None
    quality: Literal["observed", "manual", "unknown"] = "unknown"
    value: int | None = Field(default=None, strict=True, ge=0, le=1000000)
    sample_count: int | None = Field(default=None, strict=True, ge=1, le=1000000)

    title: Label | None = None
    artist: Label | None = None
    track_id: External | None = None
    played_ms: Moment | None = None
    input_kind: Literal["session", "archive"] | None = None

    def valid(self, source, window):
        if (source != "listening" or self.deleted) and any(
            x is not None
            for x in (self.title, self.artist, self.track_id, self.played_ms, self.input_kind)
        ):
            return False
        if self.deleted:
            return self.quality == "unknown" and all(
                x is None
                for x in (
                    self.start,
                    self.end,
                    self.value,
                    self.sample_count,
                    self.offset,
                    self.end_offset,
                )
            )
        if self.start is None or self.end is None or self.offset is None or self.end_offset is None:
            return False
        if (
            not window.start <= self.start < self.end <= window.end
            or self.end - self.start > 2 * DAY
        ):
            return False
        if source == "listening":
            return bool(
                self.title
                and self.title.strip()
                and self.artist
                and self.artist.strip()
                and self.track_id
                and self.value is None
                and self.sample_count is None
                and self.played_ms
                and self.played_ms <= self.end - self.start
                and (
                    (self.input_kind == "session" and self.quality == "observed")
                    or (
                        self.input_kind == "archive"
                        and self.quality == "unknown"
                        and window.mode == "reviewed"
                    )
                )
            )
        if source == "sleep":
            return self.value is None and self.sample_count is None
        if source == "steps":
            return self.value is not None and self.sample_count is None
        return (
            source == "heart"
            and self.value is not None
            and 1 <= self.value <= 300
            and self.sample_count is not None
        )


class Batch(SourceWrite):
    origin: Origin
    start: Moment
    end: Moment
    cursor_revision: int = Field(ge=0, strict=True)
    next_cursor: Cursor | None = Field(default=None, repr=False)
    items: list[Reading] = Field(max_length=32)
    reviewed_ids: list[External] = Field(max_length=32)
    mode: Literal["reviewed", "automatic"]
    backfill: StrictBool = False

    @model_validator(mode="after")
    def check(self):
        ids = [x.external_id for x in self.items]
        if len(set(ids)) != len(ids) or self.reviewed_ids != (
            ids if self.mode == "reviewed" else []
        ):
            raise ValueError("Inspect each item in order")
        if self.mode == "automatic" and (self.backfill or any(x.deleted for x in self.items)):
            raise ValueError("Review removals and backfills")
        return self


class Receipt(WorkInput):
    scope_id: UUID
    operation_id: UUID
    accepted: int
    unchanged: int
    deleted: int
    sequence: int
    cursor_revision: int


class Correction(WorkInput):
    title: Label | None = None
    artist: Label | None = None
    wake: Moment | None = None
    out_of_bed: Moment | None = None
    alarm: Moment | None = None


class Review(SourceWrite):
    action: Literal["delete", "correct"]
    record_id: UUID
    record_revision: int = Field(strict=True, gt=0)
    correction: Correction | None = None
    review: Literal["confirm"]


class Query(WorkInput):
    start: Moment
    end: Moment
    offset: int = Field(default=0, ge=0, strict=True)
    manage: StrictBool = False


class Observation(WorkInput):
    record_id: UUID
    revision: int
    source: Source
    origin: Origin
    item: Reading
    correction: Correction | None
    received_at: Moment
    automatic: bool


class Timeline(WorkInput):
    scope_id: UUID
    source: Source
    items: list[Observation]
    coverage: int
    missing_days: int
    overlaps: int
    sleep_ms: int
    steps: int
    played_ms: int
    matched: int
    uncertain: int
    stale: bool
    next_offset: int | None


def check_window(body, now, days):
    if not body.start < body.end <= now:
        raise ServiceError(422, "invalid_sensor_time")
    if body.end - body.start > days * DAY:
        raise ServiceError(413, "sensor_window_too_large")


def named(scope, *parts):
    return str(uuid5(UUID(scope), fingerprint(parts)))


def conflict():
    raise ServiceError(409, "sensor_changed")


def summarize(source, items, body, now, last):
    days = set()
    overlaps = duration = steps = 0
    finish = 0
    played = longest = matched = uncertain = 0
    intervals = set()
    # For steps take one whole interval per intersecting group. Never prorate a count.
    step_max = 0
    for obs in sorted(items, key=lambda o: (o.item.start, o.item.end)):
        i = obs.item
        days.add(datetime.fromtimestamp(i.end / 1000 + i.end_offset * 60, timezone.utc).date())
        if i.start < finish:
            overlaps += 1
        else:
            steps += step_max
            step_max = 0
            played += longest
            longest = 0
            intervals.clear()
        if source == "listening":
            signature = (
                i.start,
                i.end,
                i.played_ms,
                i.track_id,
                i.title.casefold(),
                i.artist.casefold(),
            )
            if signature in intervals:
                matched += 1
            elif i.start < finish:
                uncertain += 1
            intervals.add(signature)
            longest = max(longest, i.played_ms)
        if source == "steps":
            step_max = max(step_max, i.value)
        duration += max(0, i.end - max(i.start, finish))
        finish = max(finish, i.end)
    return dict(
        coverage=len(days),
        missing_days=max(0, (body.end - body.start + DAY - 1) // DAY - len(days)),
        overlaps=overlaps,
        sleep_ms=duration if source == "sleep" else 0,
        steps=steps + step_max,
        played_ms=played + longest,
        matched=matched,
        uncertain=uncertain,
        stale=not last or now - last > 2 * DAY or not finish or now - finish > 2 * DAY,
    )


class Observations(PrivateSources):
    version = VERSION
    warning = "Separate local history. A recorded interval is an estimate. Turning off stops imports. Review retained records separately."

    def available(self, source):
        return self.settings.observations_enabled

    def panel(self, db, user, scope, source):
        key, row, access = self.grant(db, user, scope, source)
        data = self.history.read(db, user, scope, row) if row else {}
        cursor_id = named(scope, "cursor", source)
        cursor = db.get(HistoryRecord, (user.id, cursor_id))
        state = {}
        if cursor:
            if cursor.scope_id != scope or cursor.kind != "sensor_cursor":
                conflict()
            if access.enabled and not cursor.quarantined:
                state = self.history.read(db, user, scope, cursor)
        return (
            key,
            row,
            cursor,
            Panel(
                **access.model_dump(),
                origin=data.get("origin"),
                automatic=bool(
                    access.enabled
                    and data.get("automatic")
                    and self.settings.automatic_observations
                ),
                cursor_revision=cursor.revision if cursor else 0,
                next_cursor=state.get("next_cursor"),
                last_sync=state.get("last_sync"),
            ),
        )

    def access(self, owner, scope, principal, source, body=None):
        with self.locked(owner, scope, principal, source, require=False) as (db, user, _):
            key, row, cursor, access = self.panel(db, user, scope, source)
            if not body:
                return access
            if source == "listening" and body.origin != LOCAL_PLAYER:
                raise ServiceError(422, "unknown_player")
            if body.retention_days is not None:
                raise ServiceError(422, "manual_retention_only")
            if body.automatic and (not body.enabled or not self.settings.automatic_observations):
                conflict()
            op = str(body.operation_id)
            binding = fingerprint([owner, scope, source, "grant", body.model_dump(mode="json")])
            prior = db.get(HistoryRecord, (owner, op))
            if prior:
                if (
                    prior.kind != "source_receipt"
                    or prior.group_id != key
                    or prior.quarantined
                    or access.last_operation != body.operation_id
                    or self.history.read(db, user, scope, prior)["binding"] != binding
                ):
                    conflict()
                return access
            check_revision(access, body)
            data = dict(
                enabled=body.enabled,
                operation=op,
                source=source,
                origin=body.origin,
                automatic=body.automatic,
            )
            if row:
                self.history.replace(db, user, scope, row, data, reconfirm=True)
            else:
                self.history.add(db, user, scope, key, "source_grant", data)
            if cursor:
                self.history.replace(db, user, scope, cursor, {}, reconfirm=True)
            self.history.add(
                db, user, scope, op, "source_receipt", dict(binding=binding), group=key
            )
            return self.panel(db, user, scope, source)[3]

    def locate(self, db, user, scope, source, origin, external):
        base = named(scope, "observation", source, origin, external)
        record = base
        count = 0
        while db.get(HistoryErasure, (user.id, record)):
            count += 1
            if count > 512:
                raise ServiceError(409, "sensor_history_full")
            record = named(scope, base, count)
        row = db.get(HistoryRecord, (user.id, record))
        if row and (
            row.kind != "sensor_record"
            or row.scope_id != scope
            or row.anchor != base
            or row.quarantined
        ):
            conflict()
        return base, record, row

    def ingest(self, db, user, scope, source, key, body, i, now):
        base, record, row = self.locate(db, user, scope, source, body.origin, i.external_id)
        old = self.history.read(db, user, scope, row) if row else {}
        if row and old["item"]["source_version"] > i.source_version:
            return "unchanged"
        if i.deleted:
            if not row:
                return "unchanged"
            self.history.erase(db, user, [row])
            return "deleted"
        if not row and record != base and not body.backfill:
            raise ServiceError(410, "sensor_erased")
        payload = i.model_dump(mode="json")
        if row and old["item"]["source_version"] == i.source_version:
            if Reading(**old["item"]).model_dump(mode="json") != payload:
                conflict()
            return "unchanged"
        data = dict(
            item=payload,
            origin=body.origin,
            source=source,
            correction=old.get("correction"),
            automatic=body.mode == "automatic",
            received_at=now,
        )
        if row:
            self.history.replace(db, user, scope, row, data)
        else:
            self.history.add(
                db, user, scope, record, "sensor_record", data, group=key, anchor=base, at=now
            )
        return "accepted"

    def change(self, owner, scope, principal, source, body):
        sync = isinstance(body, Batch)
        with self.locked(
            owner, scope, principal, source, require=sync or body.action != "delete"
        ) as (db, user, _):
            key, _, cursor, a = self.panel(db, user, scope, source)
            op = str(body.operation_id)
            binding = fingerprint(
                [owner, scope, source, "sync" if sync else "review", body.model_dump(mode="json")]
            )
            prior = db.get(HistoryRecord, (owner, op))
            if prior:
                if (
                    prior.kind != "sensor_receipt"
                    or prior.group_id != key
                    or prior.scope_id != scope
                    or prior.quarantined
                ):
                    conflict()
                old = self.history.read(db, user, scope, prior)
                if binding != old["binding"]:
                    conflict()
                return Receipt(**old["result"])
            check_revision(a, body)
            now = self.clock()
            counts = dict(unchanged=0, accepted=0, deleted=0)
            if sync:
                if (
                    body.origin != a.origin
                    or body.cursor_revision != a.cursor_revision
                    or body.mode == "automatic"
                    and not a.automatic
                ):
                    conflict()
                if source == "listening" and body.next_cursor is not None:
                    raise ServiceError(422, "unexpected_cursor")
                check_window(body, now, 30)
                for i in body.items:
                    if not i.valid(source, body) or i.source_version > now:
                        raise ServiceError(422, "invalid_sensor_item")
                    counts[self.ingest(db, user, scope, source, key, body, i, now)] += 1
                state = dict(last_sync=now, next_cursor=body.next_cursor)
                if cursor:
                    self.history.replace(db, user, scope, cursor, state)
                else:
                    cursor = self.history.add(
                        db,
                        user,
                        scope,
                        named(scope, "cursor", source),
                        "sensor_cursor",
                        state,
                        group=key,
                    )
            else:
                row = db.get(HistoryRecord, (owner, str(body.record_id)))
                if (
                    not row
                    or row.scope_id != scope
                    or row.group_id != key
                    or row.kind != "sensor_record"
                ):
                    raise ServiceError(404, "reading_not_found")
                if row.revision != body.record_revision:
                    conflict()
                if body.action == "delete":
                    if body.correction:
                        raise ServiceError(422, "invalid_sensor_review")
                    self.history.erase(db, user, [row])
                    counts["deleted"] = 1
                else:
                    data = self.history.read(db, user, scope, row)
                    if data["origin"] != a.origin:
                        conflict()
                    correction = (
                        body.correction.model_dump(exclude_none=True) if body.correction else {}
                    )
                    if source == "listening":
                        if set(correction) != {"title", "artist"} or not all(
                            s.strip() for s in correction.values()
                        ):
                            raise ServiceError(422, "invalid_sensor_review")
                    elif (
                        source != "sleep"
                        or set(correction) - {"wake", "out_of_bed", "alarm"}
                        or not correction
                        or any(
                            not data["item"]["start"] - DAY
                            <= t
                            <= min(now, data["item"]["end"] + DAY)
                            for t in correction.values()
                        )
                    ):
                        raise ServiceError(422, "invalid_sensor_review")
                    self.history.replace(db, user, scope, row, data | dict(correction=correction))
                    counts["accepted"] = 1
            result = Receipt(
                **counts,
                scope_id=scope,
                operation_id=op,
                sequence=current_sequence(db, user),
                cursor_revision=cursor.revision if cursor else 0,
            )
            self.history.add(
                db,
                user,
                scope,
                op,
                "sensor_receipt",
                dict(binding=binding, result=result.model_dump(mode="json")),
                group=key,
            )
            return result

    def timeline(self, owner, scope, principal, source, body):
        with self.locked(owner, scope, principal, source, require=not body.manage) as (db, user, _):
            now = self.clock()
            check_window(body, now, 366)
            key, _, _, a = self.panel(db, user, scope, source)
            rows = db.scalars(
                select(HistoryRecord).where(
                    HistoryRecord.owner_id == owner,
                    HistoryRecord.scope_id == scope,
                    HistoryRecord.kind == "sensor_record",
                    HistoryRecord.group_id == key,
                    HistoryRecord.epoch == user.data_epoch,
                )
            )
            values = []
            visible = (row for row in rows if body.manage or not row.quarantined)
            for row, data in self.history.read_many(db, user, scope, visible):
                if not body.manage and data["origin"] != a.origin:
                    continue
                if (
                    body.start < data["item"]["end"] <= body.end
                    and data["item"]["start"] >= body.start
                ):
                    values.append(Observation(record_id=row.id, revision=row.revision, **data))
            values.sort(key=lambda r: (r.item.end, r.record_id), reverse=True)
            end = body.offset + 32
            return Timeline(
                scope_id=scope,
                source=source,
                items=values[body.offset : end],
                next_offset=end if len(values) > end else None,
                **summarize(source, values, body, now, a.last_sync),
            )


def observation_router(service, current_user, errors):
    router = APIRouter(
        tags=["observations"],
        prefix="/v1/scopes/{scope_id}/observations/{source}",
        responses=errors(401, 404, 409, 410, 413, 422, 503),
    )

    def context(
        scope_id: UUID, source: Source, request: Request, owner: str = Depends(current_user)
    ):
        def invoke(method, *args):
            try:
                return method(owner, str(scope_id), request.scope["ada.principal"], source, *args)
            except IntegrityError:
                raise ServiceError(409, "sensor_conflict") from None
            except (SQLAlchemyError, OSError):
                raise ServiceError(503, "sensor_store_unavailable") from None

        return invoke

    run = Annotated[object, Depends(context)]

    @router.get("/access", response_model=Panel)
    def read_observation_access(call: run):
        return call(service.access)

    @router.put("/access", response_model=Panel)
    def set_observation_access(body: Choice, call: run):
        return call(service.access, body)

    @router.post("/sync", response_model=Receipt)
    def sync_observations(body: Batch, call: run):
        return call(service.change, body)

    @router.post("/review", response_model=Receipt)
    def review_observation(body: Review, call: run):
        return call(service.change, body)

    @router.post("/timeline", response_model=Timeline)
    def observation_timeline(body: Query, call: run):
        return call(service.timeline, body)

    return router
