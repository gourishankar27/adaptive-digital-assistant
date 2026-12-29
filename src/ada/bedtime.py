"""Transient, owner-started bedtime. No chat ingestion or generated health advice."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.memory import owned_scope
from ada.models import now_ms
from ada.observations import DAY
from ada.work import local_day
from ada.work_contracts import WorkInput
from ada.work_models import WorkItem


class BedtimeInput(WorkInput):
    expected_epoch: int = Field(ge=0, strict=True)
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    timezone: str = Field(max_length=80)
    report: str | None = Field(default=None, max_length=1000, repr=False)
    goal_id: UUID | None = None
    use_sleep: StrictBool = False
    wind_down: StrictBool = False
    style: Literal["reflect", "quiet", "listen"] = "reflect"


class BedtimeReply(WorkInput):
    scope_id: UUID
    day: str
    line: str
    observation: str | None = Field(repr=False)
    missing: list[str]
    wind_down: str | None
    closing: str


class Bedtime:
    def __init__(self, scheduler, settings, sensors):
        self.scheduler, self.settings, self.sensors = scheduler, settings, sensors
        self.clock = now_ms

    def _sleep(self, db, user, scope, now, b):
        s = self.sensors
        if not s.available("sleep"):
            return None
        key, _, _, access = s.panel(db, user, scope, "sleep")
        if (
            not access.enabled
            or not access.last_sync
            or not now - 2 * DAY <= access.last_sync <= now
        ):
            return None
        rows = db.scalars(
            select(HistoryRecord).where(
                HistoryRecord.owner_id == user.id,
                HistoryRecord.scope_id == scope,
                HistoryRecord.kind == "sensor_record",
                HistoryRecord.group_id == key,
                HistoryRecord.epoch == user.data_epoch,
                HistoryRecord.quarantined.is_(False),
                HistoryRecord.created_at <= now,
            )
        )
        latest = None
        for _, record in s.history.read_many(db, user, scope, rows):
            item = record["item"]
            if (
                record["origin"] == access.origin
                and record["received_at"] <= now
                and item["end"] <= now
                and local_day(item["end"], b.timezone) == b.day
                and (latest is None or item["end"] > latest["end"])
            ):
                latest = item
        if latest:
            minutes = (latest["end"] - latest["start"]) // 60000
            return f"The latest recorded sleep interval ending today lasted {minutes} minutes. Your actual wake time may differ."
        return None

    def reflect(self, owner, scope, principal, b):
        with self.scheduler.sessions.begin() as db:
            user = self.scheduler._owner(db, owner, principal)
            owned_scope(db, owner, scope, lock=True)
            if not self.settings.bedtime_enabled:
                raise ServiceError(409, "bedtime_disabled")
            if user.data_epoch != b.expected_epoch:
                raise ServiceError(410, "history_erased")
            now = self.clock()
            if local_day(now, b.timezone) != b.day:
                raise ServiceError(422, "bedtime_wrong_day")
            observation = exercise = None
            missing = []
            line = {
                "quiet": "",
                "listen": "I’m here. Thanks for sharing your day.",
                "reflect": "You can leave the rest for tomorrow.",
            }[b.style]
            if b.style == "reflect":
                report = (b.report or "").strip()
                goal = None
                if b.goal_id:
                    row = db.get(WorkItem, (owner, str(b.goal_id)))
                    if (
                        not row
                        or row.scope_id != scope
                        or row.kind != "goal"
                        or row.epoch != user.data_epoch
                        or row.updated_at > now
                        or row.status not in ("planned", "done")
                    ):
                        raise ServiceError(404, "bedtime_goal_unavailable")
                    goal = row.fields["description"]
                sleep = self._sleep(db, user, scope, now, b) if b.use_sleep else None
                if b.use_sleep and not sleep:
                    missing.append("sleep")
                if report:
                    label = f"Your note for “{goal}”" if goal else "Your words today"
                    observation = f"{label} — {report}"
                elif goal:
                    observation = f"Your selected goal is “{goal}”."
                else:
                    observation = sleep
                if b.wind_down:
                    exercise = "If you’d like, let your shoulders settle and take a few easy breaths. Stop whenever you like."
            return BedtimeReply(
                scope_id=scope,
                day=b.day,
                line=line,
                observation=observation,
                missing=missing,
                wind_down=exercise,
                closing="Good night.",
            )


def bedtime_router(service, current_user, errors):
    router = APIRouter(tags=["bedtime"], responses=errors(401, 404, 409, 410, 422, 503))

    @router.post("/v1/scopes/{scope_id}/bedtime", response_model=BedtimeReply)
    def start_bedtime(
        scope_id: UUID, body: BedtimeInput, request: Request, owner: str = Depends(current_user)
    ):
        try:
            return service.reflect(owner, str(scope_id), request.scope["ada.principal"], body)
        except (SQLAlchemyError, OSError):
            raise ServiceError(503, "bedtime_unavailable") from None

    return router
