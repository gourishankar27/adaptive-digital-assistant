"""Freeze a bounded local-time note in a single authorized prompt."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import bindparam, func, select

from ada.errors import ServiceError
from ada.feature_generation import ContextLine
from ada.features import FeatureWrite, fingerprint, require
from ada.history_models import HistoryKey, HistoryRecord
from ada.models import Conversation, Request, Scope, now_ms
from ada.records import DAY, ClockReceipt, LocalClock, Records
from ada.schedule_models import Schedule
from ada.schedule_time import zone
from ada.work_contracts import WorkFields
from ada.work_models import WorkItem


def period(hour):
    if hour < 5:
        return "late night"
    if hour < 12:
        return "morning"
    if hour < 17:
        return "afternoon"
    if hour < 22:
        return "evening"
    return "night"


def elapsed(now, previous):
    if previous is None or previous > now - 1_800_000:
        return None
    mins = (now - previous) // 60_000
    n, name = (
        (mins, "minute")
        if mins < 60
        else ((mins // 60, "hour") if mins < 1440 else (mins // 1440, "day"))
    )
    return f"{n} {name}" + ("s" if n != 1 else "")


def relation(value, today):
    days = (date.fromisoformat(value) - date.fromisoformat(today)).days
    return {0: "today", 1: "tomorrow", -1: "yesterday", -2: "two days ago"}.get(days, value)


def local(ms, tz):
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=ms)).astimezone(tz)


class SetClock(FeatureWrite):
    automatic: StrictBool = False
    scope_id: UUID
    clock_revision: int = Field(strict=True, ge=0)
    zone: str | None = Field(max_length=96)
    observed_at: int = Field(strict=True, ge=0)


class ClockState(BaseModel):
    automatic: bool = False
    zone: str | None
    clock_revision: int
    observed_at: int | None
    revision: int
    epoch: int


# Keep the same settings-space lock when no clock has been configured. Do not
# fetch another space's clock, or invent time information for a missing record.
_PROMPT_CLOCK = (
    select(Scope.id, HistoryRecord, HistoryKey)
    .select_from(Scope)
    .outerjoin(
        HistoryRecord,
        (HistoryRecord.owner_id == Scope.owner_id)
        & (HistoryRecord.scope_id == Scope.id)
        & (HistoryRecord.kind == "owner_clock")
        & (HistoryRecord.anchor == Scope.owner_id),
    )
    .outerjoin(HistoryKey, HistoryKey.owner_id == HistoryRecord.owner_id)
    .where(Scope.owner_id == bindparam("subject"), Scope.id == bindparam("home"))
    .with_for_update(of=Scope)
)


class Clock:
    def __init__(self, features):
        self.features = features
        self.now = now_ms

    def get(self, db, user, home):
        require(home, 409, "personal_space_needed")
        store = Records(self.features.history, db, user, home)
        row = store.find("owner_clock", user.id)
        return store, row, store.open(row) if row else None

    def settings(self, principal, scope, body=None):
        f = self.features
        with f.locked(principal, scope) as (db, user):
            state = f.require(db, user, scope, "time_sense")
            store, row, value = self.get(db, user, state.home_id)
            if body:
                require(state.epoch == body.epoch)
                op = str(body.operation_id)
                token = fingerprint(user, "clock", body)
                receipt = store.find("clock_receipt", op)
                if receipt:
                    saved = store.open(receipt)
                    require(
                        saved.binding == token and row and saved.counter == row.revision,
                        409,
                        "operation_reused",
                    )
                else:
                    require(
                        state.revision == body.expected_revision
                        and (row.revision if row else 0) == body.clock_revision
                    )
                    require(
                        abs(self.now() - body.observed_at) <= 300_000
                        and (not value or value.observed_at <= body.observed_at),
                        409,
                        "observation_expired",
                    )
                    if body.zone is not None:
                        try:
                            zone(body.zone)
                        except (ValueError, OverflowError):
                            raise ServiceError(422, "invalid_zone") from None
                    if body.automatic:
                        require(body.zone and (not value or not value.zone or value.automatic))
                    value = LocalClock(
                        zone=body.zone, observed_at=body.observed_at, automatic=body.automatic
                    )
                    row = store.save(
                        "owner_clock", value, anchor=user.id, expected=body.clock_revision
                    )
                    store.save(
                        "clock_receipt",
                        ClockReceipt(binding=token, counter=row.revision),
                        anchor=op,
                    )
                    f.bump(db, user, store.scope)
                    state = f.snapshot(db, user, scope)
            return ClockState(
                automatic=bool(value and value.automatic),
                zone=value.zone if value else None,
                clock_revision=row.revision if row else 0,
                observed_at=value.observed_at if value else None,
                revision=state.revision,
                epoch=state.epoch,
            )

    def dated(self, db, user, scope, now, tz):
        """Schedule metadata is inert evidence. Always recheck source authority first."""
        today = local(now, tz).date()
        options = []

        def consider(at, title, kind, key, revision, *, all_day=False):
            when = local(at, tz)
            days = (when.date() - today).days
            if not -2 <= days <= 30:
                return
            label = relation(when.date().isoformat(), today.isoformat())
            stamp = label if all_day else f"{label} {when:%H:%M}"
            rank = {0: 0, 1: 1, -1: 2, -2: 3}.get(days, 4)
            options.append(
                ((rank, at, key), kind, key, revision, stamp, " ".join(title.split())[:80])
            )

        work = (
            select(WorkItem)
            .filter_by(owner_id=user.id, scope_id=scope, epoch=user.data_epoch, status="planned")
            .where(
                WorkItem.updated_at <= now, WorkItem.due_at.between(now - 4 * DAY, now + 32 * DAY)
            )
        )
        for row in db.scalars(work.order_by(WorkItem.due_at, WorkItem.id)):
            try:
                fields = WorkFields(**row.fields)
                if fields.origin_request_id:
                    continue
                self.features.work._sources(db, user.id, scope, fields)
            except (ServiceError, ValueError):
                continue
            consider(row.due_at, fields.description, "due", row.id, row.revision)
        reminders = (
            select(Schedule)
            .filter_by(owner_id=user.id, scope_id=scope, status="active", epoch=user.data_epoch)
            .where(
                Schedule.next_at.is_not(None), Schedule.expires_at > now, Schedule.updated_at <= now
            )
        )
        for row in db.scalars(reminders.order_by(Schedule.next_at, Schedule.id)):
            try:
                if (
                    row.question_policy_revision is not None
                    or self.features.private.scheduler._authority(db, user, row)
                    or row.definition.get("kind", "reminder") != "reminder"
                ):
                    continue
            except (ServiceError, ValueError):
                continue
            consider(
                max(row.snoozed_until or 0, row.next_at),
                row.definition["text"],
                "reminder",
                row.id,
                row.generation,
            )
        return sorted(options)[:3]

    def context(self, db, user, conv, *, include_history=True):
        state = self.features.require(db, user, conv.scope_id, "time_sense")
        return self.for_prompt(db, user, conv, state, include_history=include_history)

    def for_prompt(self, db, user, conv, state, *, include_history, instant=None):
        """Use only the grant read by the enclosing turn, never a client-supplied revision."""
        require(
            str(state.scope_id) == conv.scope_id
            and user.id == conv.owner_id
            and state.epoch == user.data_epoch
            and any(x.feature == "time_sense" and x.effective for x in state.features)
        )
        require(state.home_id, 409, "personal_space_needed")
        entry = db.execute(
            _PROMPT_CLOCK, {"subject": user.id, "home": str(state.home_id)}
        ).one_or_none()
        require(entry, 404, "scope_not_found")
        home, row, _ = entry
        if row is None:
            return []
        choice = Records(self.features.history, db, user, home).open(row)
        if not choice.zone:
            return []
        now = self.now() if instant is None else instant
        if choice.observed_at > now + 300_000:
            return []
        try:
            tz = zone(choice.zone)
        except ValueError:
            return []
        when = local(now, tz)
        notes = [f"{when:%Y-%m-%d %a %H:%M %z} {choice.zone}, {period(when.hour)}"]
        if include_history:
            previous = db.scalar(
                select(func.max(Request.finished_at))
                .join(Conversation, Conversation.id == Request.conversation_id)
                .where(
                    Conversation.owner_id == user.id,
                    Conversation.scope_id == conv.scope_id,
                    Request.owner_id == user.id,
                    Request.status == "completed",
                )
            )
            gap = elapsed(now, previous)
            if gap:
                notes.append(f"last chat in this space {gap} ago")
            rows = self.dated(db, user, conv.scope_id, now, tz)
            if rows:
                notes.append("scheduled only, outcome unknown")
            for _, kind, _, _, stamp, title in rows:
                line = f"{kind} {stamp} {title}"
                if len(" · ".join([*notes, line]).encode()) <= 475:
                    notes.append(line)
        # The time basis stays fixed. Publication still requires the original permission
        # and any dates referenced by these words to be current.
        source = f"clock/{state.revision}/{now}/{int(include_history)}"
        return [ContextLine("time", " · ".join(notes), source)]

    def still_current(self, db, user, conv, state, line):
        parts = line["source"].split("/")
        if (
            len(parts) != 4
            or parts[0] != "clock"
            or parts[1] != str(state.revision)
            or parts[3] not in ("0", "1")
        ):
            return False
        instant = int(parts[2])
        if not 0 <= instant <= self.now() + 300_000:
            return False
        checked = self.for_prompt(
            db, user, conv, state, include_history=parts[3] == "1", instant=instant
        )
        return bool(
            checked and checked[0].source == line["source"] and checked[0].value == line["value"]
        )


def clock_routes(api, service, auth):
    @api.get("/v1/me/clock", response_model=ClockState)
    def clock_read(scope_id: UUID, principal=auth):
        return service.time.settings(principal, str(scope_id))

    @api.put("/v1/me/clock", response_model=ClockState)
    def clock_update(body: SetClock, principal=auth):
        return service.time.settings(principal, str(body.scope_id), body)
