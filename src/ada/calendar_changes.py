"""Versioned changes to one private primary event. No MCP write fallback."""

import json
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4, uuid5

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool

from ada.agent_provider import _agent_logging
from ada.connected import CHANGE, REMOVE, Bound, Enroll, Grant, actor, denied, invalid
from ada.errors import ServiceError
from ada.event_creation import Draft, Preview, interactive, schedule
from ada.google_account import GoogleError
from ada.history_models import HistoryRecord
from ada.temporary import Card, Turn
from ada.work_contracts import WorkInput

BASE = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
MOVE = "Move one private event on your primary calendar. You organize it. No guests, reminders or notifications. No conflict found at review. New conflicts may still arise."


class ChangeDraft(Draft):
    action: Literal["move", "delete"]
    new_start_local: str | None = Field(default=None, pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")


class ChangePreview(Preview):
    action: str
    new_start_local: str | None
    new_end_local: str | None


class Press(WorkInput):
    operation_id: UUID
    foreground: StrictBool
    unlocked: StrictBool
    method: Literal["tap"]


class ChangeTap(Press):
    preview_id: UUID


class Reconcile(Press):
    checked: StrictBool


class Interlock(WorkInput):
    operation_id: UUID | None = None
    state: Literal["clear", "check_calendar"] = "clear"


@dataclass(repr=False)
class Selection:
    preview: ChangePreview
    original: dict
    target: dict


class Race(Exception):
    pass


@contextmanager
def private_transport():
    """httpx logs the entire provider URL by default, including event IDs."""
    previous = getattr(_agent_logging, "active", False)
    _agent_logging.active = True
    try:
        yield
    finally:
        _agent_logging.active = previous


def transport(session, method, *, params, row=None, body=None):
    if session.purpose != CHANGE or time.monotonic() >= session.expires:
        denied()
    session.store.check(session.owner, CHANGE, session.key)
    headers = {
        "Authorization": "Bearer " + session.token,
        "Accept": "application/json",
        "Accept-Encoding": "identity",
    }
    url = BASE
    if row:
        headers["If-Match"] = row["etag"]
        url += "/" + row["id"]
    started = time.monotonic()
    with (
        private_transport(),
        httpx.Client(
            timeout=6, follow_redirects=False, trust_env=False, transport=session.store.transport
        ) as client,
        client.stream(method, url, params=params, headers=headers, json=body) as result,
    ):
        if result.status_code == 412:
            raise Race
        if result.status_code == 429 and method == "GET":
            raise ServiceError(429, "connected_quota")
        if method == "DELETE":
            if result.status_code != 204:
                raise ValueError
            return None
        if result.status_code != 200:
            raise ValueError
        buf = bytearray()
        for block in result.iter_bytes(16384):
            buf.extend(block)
            if len(buf) > 524288 or time.monotonic() - started > 10:
                raise ValueError
        parsed = json.loads(buf)
        if not isinstance(parsed, dict):
            raise ValueError
        return parsed


def valid(row, title, start, end):
    try:
        return (
            bool(re.fullmatch(r"[a-z0-9]{5,256}", row["id"]))
            and bool(re.fullmatch(r'"[A-Za-z0-9_+/=.-]{1,200}"', row["etag"]))
            and row["organizer"]["self"] is True
            and row["status"] == "confirmed"
            and row["visibility"] == "private"
            and row.get("eventType", "default") == "default"
            and row["summary"] == title
            and datetime.fromisoformat(row["start"]["dateTime"]) == start
            and datetime.fromisoformat(row["end"]["dateTime"]) == end
            and row["reminders"]["useDefault"] is False
            and not row["reminders"].get("overrides")
            and not any(
                row.get(k)
                for k in (
                    "attendees",
                    "attendeesOmitted",
                    "recurrence",
                    "recurringEventId",
                    "originalStartTime",
                    "attachments",
                    "conferenceData",
                    "hangoutLink",
                    "locked",
                    "privateCopy",
                    "description",
                    "location",
                    "extendedProperties",
                    "source",
                    "gadget",
                    "endTimeUnspecified",
                )
            )
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def select_event(service, b, p, session, target):
    def window(start, end):
        service.guard(b, p)
        data = transport(
            session,
            "GET",
            params=dict(
                timeMin=start.isoformat(),
                timeMax=end.isoformat(),
                singleEvents="true",
                maxResults=20,
            ),
        )
        rows = data.get("items")
        if (
            data.get("accessRole") != "owner"
            or data.get("nextPageToken")
            or not isinstance(rows, list)
            or len(rows) > 20
            or any(not isinstance(r, dict) or not r.get("id") for r in rows)
        ):
            denied()
        return rows

    found = window(b.start, b.end)
    choices = [r for r in found if r.get("summary") == b.query]
    if len(choices) != 1 or not valid(choices[0], b.query, b.start, b.end):
        denied()
    row = choices[0]
    if b.source == REMOVE:
        allowed = {
            "kind",
            "id",
            "etag",
            "status",
            "htmlLink",
            "created",
            "updated",
            "summary",
            "creator",
            "organizer",
            "start",
            "end",
            "visibility",
            "iCalUID",
            "sequence",
            "reminders",
            "eventType",
            "transparency",
        }
        if (
            set(row) - allowed
            or row.get("transparency", "opaque") != "opaque"
            or set(row["reminders"]) - {"useDefault", "overrides"}
        ):
            denied()
    if target:
        times = [datetime.fromisoformat(target[k]["dateTime"]) for k in ("start", "end")]
        if any(r != row for r in window(*times)):
            denied()
    service.guard(b, p)
    return row


def fence(service, owner, scope, p, *, start=None, end=None, review=None):
    """One durable owner gate. An abandoned dispatch stays uncertain across restarts."""
    with service.locked(owner, scope, p, CHANGE, require=False) as (db, user, _):
        uid = str(uuid5(UUID(owner), f"calendar-interlock:{user.data_epoch}"))
        row = db.get(HistoryRecord, (owner, uid))
        if row and row.kind != "calendar_interlock":
            denied()
        data = service.history.read(db, user, row.scope_id, row) if row else {}
        op = data.get("id")
        if start:
            if op:
                denied()
            data = {"id": str(start), "until": service.clock() + 120000, "scope": scope}
        elif end or review:
            if (
                not op
                or str(end or review) != op
                or scope != data["scope"]
                or review
                and service.clock() < data["until"]
            ):
                denied()
            data = {}
        else:
            if op and scope != data["scope"]:
                denied()
            return Interlock(operation_id=op, state="check_calendar") if op else Interlock()
        if row:
            service.history.replace(db, user, row.scope_id, row, data)
        else:
            service.history.add(db, user, scope, uid, "calendar_interlock", data)
        return Interlock()


def preview(manager, owner, scope, p, d):
    service = manager.service
    if fence(service, owner, scope, p).operation_id:
        denied()
    interactive(p)
    source = REMOVE if d.action == "delete" else CHANGE
    if source == REMOVE and d.new_start_local is not None:
        invalid()
    with service.locked(owner, scope, p, source) as (db, user, _):
        key, _, a = service.panel(db, user, scope, source)
        if user.data_epoch != d.expected_epoch:
            raise ServiceError(410, "connected_erased")
        if not a.enabled or a.account_id != d.account_id or a.revision != d.expected_revision:
            denied()
        now = service.clock()
        start, end, last = schedule(d, now)
        new_end = None
        target = {}
        if d.action == "move":
            if not d.new_start_local or d.new_start_local == d.start_local:
                invalid()
            other = Draft.model_validate(
                d.model_dump(exclude={"action", "new_start_local"})
                | dict(start_local=d.new_start_local)
            )
            first, final, new_end = schedule(other, now)
            target = {
                k: {"dateTime": v.isoformat(), "timeZone": d.timezone}
                for k, v in (("start", first), ("end", final))
            }
        b = Bound(
            owner,
            scope,
            actor(p),
            d.operation_id,
            d.account_id,
            user.data_epoch,
            a.revision,
            source,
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
    session = service.accounts.open(owner, CHANGE, b.account)
    row = select_event(service, b, p, session, target)
    card = ChangePreview(
        preview_id=uuid4(),
        operation_id=b.op,
        scope_id=scope,
        account_id=b.account,
        label=b.label,
        title=d.title,
        action=d.action,
        start_local=d.start_local,
        end_local=last,
        new_start_local=d.new_start_local,
        new_end_local=new_end,
        timezone=d.timezone,
        effects=MOVE
        if source == CHANGE
        else "Delete this entire private event from your primary calendar. You organize it. No guests, reminders or notifications. You may not be able to recover it.",
        expires_at=b.expires,
    )
    manager.remember(Turn(b, Selection(card, row, target), "inline", state="preview"))
    return card


def execute(session, job, b):
    if b.source == REMOVE and job.preview.action == "delete" and not job.target:
        transport(session, "DELETE", params={"sendUpdates": "none"}, row=job.original)
        return "deleted"
    if b.source != CHANGE or job.preview.action != "move":
        denied()
    result = transport(
        session, "PATCH", params={"sendUpdates": "none"}, row=job.original, body=job.target
    )
    start, end = [datetime.fromisoformat(job.target[k]["dateTime"]) for k in ("start", "end")]
    if (
        valid(result, b.query, start, end)
        and result["id"] == job.original["id"]
        and result["etag"] != job.original["etag"]
    ):
        return "moved"
    return "unknown"


ERRORS = (
    httpx.HTTPError,
    GoogleError,
    KeyError,
    ValueError,
    TypeError,
    RecursionError,
    OverflowError,
    AttributeError,
)


def confirm(manager, owner, scope, p, d):
    service = manager.service
    t = manager.find(owner, scope, p, d.operation_id)
    interactive(p)
    b = t.bound
    with manager.lock:
        manager.current(t)
        job = t.job
        if (
            not isinstance(job, Selection)
            or t.state != "preview"
            or job.preview.preview_id != d.preview_id
            or not d.unlocked
            or not d.foreground
        ):
            denied()
        t.state = "working"
    try:
        session = service.accounts.open(owner, CHANGE, b.account)
        if select_event(service, b, p, session, job.target) != job.original:
            denied()
        manager.current(t)
        fence(service, owner, scope, p, start=b.op)
        service.guard(b, p, "dispatching")
        manager.current(t)
        try:
            state = execute(session, job, b)
        except Race:
            state = "stale"
        except ERRORS:
            state = "unknown"
        service.guard(b, p, state)
        if state != "unknown":
            fence(service, owner, scope, p, end=b.op)
        return manager.card(t, state)
    finally:
        manager.drop(t)


def change_router(manager, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected/calendar",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 422, 429, 503),
    )
    s = manager.service

    @r.get("/change-access", response_model=Grant)
    def change_access(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return s.access(owner, str(scope_id), request.scope["ada.principal"], CHANGE)

    @r.put("/change-access", response_model=Grant)
    def set_change_access(
        scope_id: UUID, request: Request, body: Enroll, owner: str = Depends(current_user)
    ):
        return s.access(owner, str(scope_id), request.scope["ada.principal"], CHANGE, body)

    @r.get("/delete-access", response_model=Grant)
    def deletion_access(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return s.access(owner, str(scope_id), request.scope["ada.principal"], REMOVE)

    @r.put("/delete-access", response_model=Grant)
    def set_deletion_access(
        scope_id: UUID, request: Request, body: Enroll, owner: str = Depends(current_user)
    ):
        return s.access(owner, str(scope_id), request.scope["ada.principal"], REMOVE, body)

    @r.get("/interlock", response_model=Interlock)
    def change_status(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return fence(s, owner, str(scope_id), request.scope["ada.principal"])

    @r.post("/reconcile", response_model=Interlock)
    def reconcile_change(
        scope_id: UUID, request: Request, body: Reconcile, owner: str = Depends(current_user)
    ):
        p = request.scope["ada.principal"]
        interactive(p)
        if not body.foreground or not body.unlocked or not body.checked:
            denied()
        return fence(s, owner, str(scope_id), p, review=body.operation_id)

    @r.post("/change-preview", response_model=ChangePreview)
    def preview_change(
        scope_id: UUID, request: Request, body: ChangeDraft, owner: str = Depends(current_user)
    ):
        try:
            return preview(manager, owner, str(scope_id), request.scope["ada.principal"], body)
        except ERRORS + (Race,):
            raise ServiceError(503, "connected_unconfirmed") from None

    @r.post("/change-confirm", response_model=Card)
    def confirm_change(
        scope_id: UUID, request: Request, body: ChangeTap, owner: str = Depends(current_user)
    ):
        try:
            return confirm(manager, owner, str(scope_id), request.scope["ada.principal"], body)
        except ERRORS + (Race,):
            raise ServiceError(503, "connected_unconfirmed") from None

    return r
