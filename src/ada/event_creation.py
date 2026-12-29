"""One active personal-event preview per authenticated interactive session."""

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool

from ada.connected import CREATE, Bound, Enroll, Grant, Operation, actor, denied, instant, invalid
from ada.errors import ServiceError
from ada.temporary import Card, Turn
from ada.work_contracts import WorkInput

EFFECTS = "Add one private event to the primary calendar. No guests, notifications, reminders, conference, files or recurrence."


class Draft(Operation):
    title: str = Field(min_length=1, max_length=120, repr=False)
    start_local: str = Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")
    timezone: str = Field(min_length=1, max_length=80)
    minutes: int = Field(strict=True, ge=1, le=720)


class Preview(WorkInput):
    preview_id: UUID
    operation_id: UUID
    scope_id: UUID
    account_id: UUID
    label: str = Field(repr=False)
    title: str = Field(repr=False)
    start_local: str
    end_local: str
    timezone: str
    effects: str
    expires_at: int


class Confirm(WorkInput):
    operation_id: UUID
    preview_id: UUID
    unlocked: StrictBool
    foreground: StrictBool
    method: Literal["tap", "spoken"]
    response: Literal["yes"] | None = None


def interactive(p):
    if not (p.session_id or p.credential_id):
        denied()


def schedule(draft, now):
    if draft.title.strip() != draft.title or not draft.title.isprintable():
        invalid()
    try:
        first = datetime.fromisoformat(draft.start_local)
        duration = timedelta(minutes=draft.minutes)
        last = first + duration
        start = instant(first, draft.timezone)
        end = instant(last, draft.timezone)
        if end - start != duration or not now < start.timestamp() * 1000 < now + 367 * 86400000:
            invalid()
        return start, end, last.isoformat(timespec="minutes")
    except (ValueError, OverflowError, OSError):
        invalid()


def verify_created(b, data):
    try:

        def timestamp(key):
            t = datetime.fromisoformat(data[key]["dateTime"])
            if t.tzinfo is None:
                raise ValueError
            return t.astimezone(timezone.utc)

        return bool(
            isinstance(data["id"], str)
            and data["id"]
            and data["organizer"]["self"] is True
            and data["summary"] == b.query
            and data.get("status", "confirmed") == "confirmed"
            and timestamp("start") == b.start
            and timestamp("end") == b.end
            and data["visibility"] == "private"
            and data.get("notificationLevel", "NONE") == "NONE"
            and data["useDefaultReminders"] is False
            and not any(
                data.get(k)
                for k in (
                    "attendees",
                    "recurrence",
                    "recurringEventId",
                    "attachments",
                    "conferenceData",
                    "googleMeetUrl",
                    "overrideReminders",
                    "hangoutLink",
                )
            )
        )
    except (ValueError, KeyError, TypeError, OverflowError):
        return False


class Creation(Turn):
    dispatched = False
    verified = False

    def arguments(self):
        v = self.job
        return "create_event", dict(
            summary=v.title,
            startTime=v.start_local + ":00",
            endTime=v.end_local + ":00",
            timeZone=v.timezone,
            notificationLevel="NONE",
            addGoogleMeetUrl=False,
            useDefaultReminders=False,
            visibility="private",
        )

    def dispatch(self, manager, p, choice):
        manager.service.guard(self.bound, p, "dispatching" if not choice else "responding")
        self.dispatched = True

    def accept(self, data):
        self.verified = verify_created(self.bound, data)
        return False

    def finish(self, manager, p):
        state = "created" if self.verified else "unknown"
        manager.service.guard(self.bound, p, state)
        return manager.card(self, state)


def preview(manager, owner, scope, p, d):
    interactive(p)
    service = manager.service
    with service.locked(owner, scope, p, CREATE) as (db, user, _):
        key, _, a = service.panel(db, user, scope, CREATE)
        if user.data_epoch != d.expected_epoch:
            raise ServiceError(410, "connected_erased")
        if not a.enabled or a.account_id != d.account_id or a.revision != d.expected_revision:
            denied()
        now = service.clock()
        start, end, last = schedule(d, now)
        b = Bound(
            owner,
            scope,
            actor(p),
            d.operation_id,
            d.account_id,
            user.data_epoch,
            a.revision,
            CREATE,
            "preview",
            now,
            min(now + 60000, a.expires_at),
            a.label,
            d.timezone,
            start,
            end,
            d.title,
        )
        service.reserve(db, user, key, b)
        v = Preview(
            preview_id=uuid4(),
            operation_id=d.operation_id,
            scope_id=scope,
            account_id=d.account_id,
            label=a.label,
            title=d.title,
            start_local=d.start_local,
            end_local=last,
            timezone=d.timezone,
            effects=EFFECTS,
            expires_at=b.expires,
        )
    manager.remember(Creation(b, v, "inline", state="preview"))
    return v


def confirm(manager, owner, scope, p, body):
    t = manager.find(owner, scope, p, body.operation_id)
    interactive(p)
    a = manager.service.guard(t.bound, p)
    with manager.lock:
        manager.current(t)
        if (
            not isinstance(t, Creation)
            or t.state != "preview"
            or t.job.preview_id != body.preview_id
            or not body.foreground
            or not body.unlocked
            or body.method == "tap"
            and body.response is not None
            or body.method == "spoken"
            and (not a.voice or body.response != "yes" or manager.service.settings.speaker_check)
        ):
            denied()
        t.state = "working"
    return manager.run(t, p)


def creation_router(manager, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected/calendar",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 413, 422, 429, 503),
    )

    @r.get("/create-access", response_model=Grant)
    def get_create_access(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return manager.service.access(owner, str(scope_id), request.scope["ada.principal"], CREATE)

    @r.put("/create-access", response_model=Grant)
    def set_create_access(
        scope_id: UUID, request: Request, body: Enroll, owner: str = Depends(current_user)
    ):
        return manager.service.access(
            owner, str(scope_id), request.scope["ada.principal"], CREATE, body
        )

    @r.post("/preview", response_model=Preview)
    def preview_event(
        scope_id: UUID, request: Request, body: Draft, owner: str = Depends(current_user)
    ):
        return preview(manager, owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/confirm", response_model=Card)
    def confirm_event(
        scope_id: UUID, request: Request, body: Confirm, owner: str = Depends(current_user)
    ):
        return confirm(manager, owner, str(scope_id), request.scope["ada.principal"], body)

    return r
