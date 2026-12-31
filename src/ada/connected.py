"""Freeze direct, typed requests before consulting any connected service."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool

from ada.calendar_tools import clean
from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.private_sources import Access, Consent, PrivateSources, check_revision
from ada.proposals import fingerprint
from ada.schedule_time import DAY, zone
from ada.work_contracts import WorkInput

VERSION = "ada-connected-v1"
READ = "calendar"
CREATE = "calendar_create"
CHANGE = "calendar_change"
REMOVE = "calendar_delete"


class Account(WorkInput):
    account_id: UUID
    purpose: str
    label: str = Field(max_length=64, min_length=1, repr=False)


class NoAccounts:
    def list(self, owner):
        return []


class Enroll(Consent):
    account_id: UUID
    days: int = Field(default=7, ge=1, le=31, strict=True)
    voice: StrictBool = False
    expires_at: int = Field(ge=0, strict=True, json_schema_extra={"format": "int64"})


class Grant(Access):
    account_id: UUID | None = None
    days: int = 7
    voice: bool = False
    expires_at: int = Field(default=0, json_schema_extra={"format": "int64"})
    label: str | None = Field(default=None, repr=False)
    checked: bool = False


class Operation(WorkInput):
    operation_id: UUID
    expected_epoch: int = Field(ge=0, strict=True)
    expected_revision: int = Field(ge=1, strict=True)
    account_id: UUID


class Direct(Operation):
    origin: Literal["typed", "voice"]
    day: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    timezone: str = Field(min_length=1, max_length=80)
    days: int = Field(default=1, strict=True, ge=1, le=31)
    query: str | None = Field(default=None, repr=False, min_length=1, max_length=96)


@dataclass(frozen=True, repr=False)
class Bound:
    owner: str
    scope: str
    actor: str
    op: UUID
    account: UUID
    epoch: int
    revision: int
    source: str
    origin: str
    issued: int
    expires: int
    label: str
    zone_name: str
    start: datetime
    end: datetime
    query: str | None = None


def denied():
    raise ServiceError(409, "connected_request_changed")


def invalid():
    raise ServiceError(422, "connected_request_unclear")


def instant(day, name):
    """Require an unambiguous local wall time including at midnight."""
    try:
        tz = zone(name)
        choices = set()
        for fold in (0, 1):
            utc = day.replace(fold=fold, tzinfo=tz).astimezone(timezone.utc)
            if utc.astimezone(tz).replace(tzinfo=None) == day:
                choices.add(utc)
        if len(choices) != 1:
            invalid()
        return choices.pop()
    except (ValueError, OverflowError, OSError):
        invalid()


def window(b, now, days):
    try:
        today = datetime.fromtimestamp(now / 1000, zone(b.timezone)).date()
        first = date.fromisoformat(b.day)
        last = first + timedelta(days=b.days)
        if b.days > days or (first - today).days < -366 or (last - today).days > 367:
            denied()
        if b.query and (b.query != b.query.strip() or not b.query.isprintable()):
            invalid()
        return instant(datetime.combine(first, datetime.min.time()), b.timezone), instant(
            datetime.combine(last, datetime.min.time()), b.timezone
        )
    except (ValueError, OverflowError):
        invalid()


def actor(principal):
    if not principal:
        raise ServiceError(401, "invalid_token")
    return principal.session_id or principal.credential_id or principal.digest


class Connected(PrivateSources):
    version = VERSION
    warning = "Temporary primary calendar reads only. Dates, time zone and any search words go to the selected account. ADA records a content-free receipt."

    def __init__(self, scheduler, settings):
        super().__init__(scheduler, settings)
        self.accounts = NoAccounts()
        if settings.connected_enabled and settings.workspace_root:
            from ada.workspace import Workspace

            self.accounts = Workspace(settings.workspace_root)

    def available(self, source):
        return self.settings.connected_enabled and (
            source == READ
            or source == "gmail"
            and self.settings.gmail_enabled
            or self.settings.calendar_creation_enabled
            and (
                source == CREATE
                or (
                    source == CHANGE or source == REMOVE and self.settings.calendar_deletion_enabled
                )
                and self.settings.calendar_changes_enabled
            )
        )

    def list_accounts(self, owner, scope, p):
        with self.locked(owner, scope, p, READ, require=False):
            return [a for a in self.accounts.list(owner) if self.available(a.purpose)]

    def account(self, owner, key, source):
        if source == REMOVE:
            source = CHANGE
        return next(
            (a for a in self.accounts.list(owner) if a.account_id == key and a.purpose == source),
            None,
        )

    def same_subject(self, owner, read_id, write_id, purpose=CREATE):
        from ada.google_account import GoogleError

        try:
            first = self.accounts.check(owner, READ, read_id)
            second = self.accounts.check(owner, purpose, write_id)
            return first["subject"] == second["subject"]
        except (GoogleError, AttributeError, KeyError):
            return False

    def panel(self, db, user, scope, source):
        key, row, access = self.grant(db, user, scope, source)
        data = self.history.read(db, user, scope, row) if row else {}
        key_id = UUID(data["account_id"]) if row else None
        match = self.account(user.id, key_id, source) if key_id else None
        until = data.get("expires_at", 0)
        enabled = bool(access.enabled and match and self.clock() < until)
        if source == "gmail":
            access.warning = "Read-only Gmail. Send the subject words, sender and time range you ask for to Google. Up to three inbox message excerpts, on screen only. Content-free receipts."
        if source == REMOVE:
            access.warning = "Delete one reviewed private event per tap. Recovery is not guaranteed. Separate from rescheduling."
            if enabled:
                change = self.panel(db, user, scope, CHANGE)[2]
                enabled = bool(
                    change.checked
                    and change.account_id == key_id
                    and change.revision == data.get("change_revision")
                )
                until = min(until, change.expires_at)
        if source == CHANGE:
            access.warning = "Separate primary calendar permission to check times and reschedule one private event per tap. No spoken changes."
            if enabled:
                _, _, creation = self.panel(db, user, scope, CREATE)
                enabled = bool(
                    creation.checked
                    and creation.revision == data.get("creation_revision")
                    and self.same_subject(
                        user.id, self.panel(db, user, scope, READ)[2].account_id, key_id, CHANGE
                    )
                )
                until = min(until, creation.expires_at)
        if source == CREATE:
            access.warning = "Allow separate event creation on the enrolled primary calendar only. Every event needs one fresh confirmation."
            if enabled:
                _, _, read = self.panel(db, user, scope, READ)
                enabled = bool(
                    read.checked
                    and read.revision == data.get("read_revision")
                    and self.same_subject(user.id, read.account_id, key_id)
                )
                until = min(until, read.expires_at)
        marker = db.get(HistoryRecord, (user.id, str(uuid5(UUID(key), f"read:{access.revision}"))))
        accepted = bool(
            enabled
            and marker
            and marker.kind == "connected_check"
            and marker.group_id == key
            and not marker.quarantined
            and self.history.read(db, user, scope, marker).get("accepted")
        )
        return (
            key,
            row,
            Grant(
                **(access.model_dump() | dict(enabled=enabled)),
                account_id=key_id,
                days=data.get("days", 7),
                voice=data.get("voice", False),
                expires_at=until,
                label=match.label if match else None,
                checked=accepted,
            ),
        )

    def access(self, owner, scope, p, source=READ, body=None):
        with self.locked(owner, scope, p, source, require=False) as (db, user, _):
            key, row, access = self.panel(db, user, scope, source)
            if body is None:
                return access
            op = str(body.operation_id)
            data = body.model_dump(mode="json")
            digest = fingerprint([source, scope, data])
            receipt = db.get(HistoryRecord, (owner, op))
            if receipt:
                if (
                    receipt.scope_id != scope
                    or receipt.group_id != key
                    or receipt.kind != "source_receipt"
                    or receipt.quarantined
                    or body.operation_id != access.last_operation
                    or self.history.read(db, user, scope, receipt)["binding"] != digest
                ):
                    denied()
                return access
            check_revision(access, body)
            now = self.clock()
            if body.retention_days is not None:
                invalid()
            if body.enabled:
                if not now < body.expires_at <= now + 366 * DAY:
                    invalid()
                if not self.account(owner, body.account_id, source):
                    raise ServiceError(404, "connected_account_unknown")
                if source == CREATE:
                    _, _, read = self.panel(db, user, scope, READ)
                    if not read.checked or not self.same_subject(
                        owner, read.account_id, body.account_id
                    ):
                        denied()
                    data["read_revision"] = read.revision
                if source == CHANGE:
                    _, _, creation = self.panel(db, user, scope, CREATE)
                    read = self.panel(db, user, scope, READ)[2]
                    if (
                        body.voice
                        or not creation.checked
                        or not self.same_subject(owner, read.account_id, body.account_id, CHANGE)
                    ):
                        denied()
                    data["creation_revision"] = creation.revision
                if source == REMOVE:
                    change = self.panel(db, user, scope, CHANGE)[2]
                    if body.voice or not change.checked or change.account_id != body.account_id:
                        denied()
                    data["change_revision"] = change.revision
            elif access.account_id != body.account_id:
                denied()
            data.update(operation=op, source=source)
            if row:
                self.history.replace(db, user, scope, row, data, reconfirm=True)
            else:
                self.history.add(db, user, scope, key, "source_grant", data)
            self.history.add(db, user, scope, op, "source_receipt", dict(binding=digest), group=key)
            return self.panel(db, user, scope, source)[2]

    def issue(self, owner, scope, p, b, source=READ):
        if source not in {READ, "gmail"}:
            denied()
        with self.locked(owner, scope, p, source) as (db, user, _):
            key, _, grant = self.panel(db, user, scope, source)
            if b.expected_epoch != user.data_epoch:
                raise ServiceError(410, "connected_erased")
            if (
                not grant.enabled
                or b.account_id != grant.account_id
                or b.expected_revision != grant.revision
                or b.origin == "voice"
                and not grant.voice
            ):
                denied()
            now = self.clock()
            start, end = window(b, now, grant.days)
            bound = Bound(
                owner,
                scope,
                actor(p),
                b.operation_id,
                b.account_id,
                user.data_epoch,
                grant.revision,
                source,
                b.origin,
                now,
                min(grant.expires_at, now + 120000),
                grant.label,
                b.timezone,
                start,
                end,
                b.query,
            )
            self.reserve(db, user, key, bound)
            return bound

    def reserve(self, db, user, key, b):
        op = str(b.op)
        if db.get(HistoryRecord, (b.owner, op)):
            denied()
        self.history.add(
            db,
            user,
            b.scope,
            op,
            "connected_receipt",
            dict(state="reserved", expires=b.expires, origin=b.origin),
            group=key,
            at=b.issued,
        )

    def guard(self, b, p, state=None):
        if actor(p) != b.actor:
            denied()
        with self.locked(b.owner, b.scope, p, b.source) as (db, user, _):
            key, _, a = self.panel(db, user, b.scope, b.source)
            if not b.issued <= self.clock() < b.expires:
                raise ServiceError(410, "connected_expired")
            if (
                b.epoch != user.data_epoch
                or not a.enabled
                or b.account != a.account_id
                or b.revision != a.revision
                or b.origin == "voice"
                and not a.voice
            ):
                denied()
            receipt = db.get(HistoryRecord, (b.owner, str(b.op)))
            if (
                not receipt
                or receipt.scope_id != b.scope
                or receipt.quarantined
                or receipt.group_id != key
                or receipt.kind != "connected_receipt"
            ):
                denied()
            if state:
                data = self.history.read(db, user, b.scope, receipt)
                self.history.replace(db, user, b.scope, receipt, data | dict(state=state))
                if (b.source, state) in {
                    (READ, "read"),
                    (CREATE, "created"),
                    (CHANGE, "moved"),
                } and not a.checked:
                    self.history.add(
                        db,
                        user,
                        b.scope,
                        str(uuid5(UUID(key), f"read:{a.revision}")),
                        "connected_check",
                        dict(accepted=True),
                        group=key,
                    )
            return a


@dataclass(repr=False)
class CalendarPages:
    bound: Bound
    lines: list[str] = field(default_factory=list)
    partial: bool = False
    cursor: str | None = None
    count: int = 0
    done: bool = False
    owned: bool = True
    seen: set[str] = field(default_factory=set)

    def arguments(self):
        if self.done:
            denied()
        b = self.bound
        tz = zone(b.zone_name)

        def local(t):
            return t.astimezone(tz).replace(tzinfo=None).isoformat()

        args = {
            "startTime": local(b.start),
            "endTime": local(b.end),
            "timeZone": b.zone_name,
            "pageSize": 10,
            "orderBy": "startTime",
        }
        if b.query:
            args["fullText"] = b.query
        if self.cursor:
            args["pageToken"] = self.cursor
        return args

    def line(self, row):
        tz = zone(self.bound.zone_name)

        def time(item):
            if "dateTime" in item:
                t = datetime.fromisoformat(item["dateTime"])
                if t.tzinfo is None:
                    raise ValueError
                return t.astimezone(timezone.utc), t.astimezone(tz).isoformat(timespec="minutes")
            d = date.fromisoformat(item["date"])
            return instant(
                datetime.combine(d, datetime.min.time()), self.bound.zone_name
            ), d.isoformat()

        key = row["id"]
        if not isinstance(key, str) or not 1 <= len(key) <= 1024 or key in self.seen:
            raise ValueError
        self.seen.add(key)
        start, left = time(row["start"])
        end, right = time(row["end"])
        # A zero-length entry is valid in Google Calendar and must not hide the whole day.
        early = end <= self.bound.start and start < self.bound.start
        if end < start or start >= self.bound.end or early:
            raise ValueError
        title = " ".join((clean(row.get("summary"), 120) or "(untitled)").split())
        status = row.get("status", "confirmed")
        if status not in {"confirmed", "tentative", "cancelled"}:
            raise ValueError
        return f"{left} to {right} · {status} · {title}"

    def accept(self, data):
        if self.done:
            denied()
        try:
            # An empty list may be left out of the reply. Accept that only from a calendar.
            rows = data.get("events", []) if data.get("accessRole") else data["events"]
            self.owned = self.owned and data.get("accessRole") == "owner"
            cursor = data.get("nextPageToken") or None
            if not isinstance(rows, list) or len(rows) > 10:
                raise ValueError
            if cursor and (
                not re.fullmatch(r"[a-zA-Z0-9_+=.-]{1,2048}", cursor) or cursor == self.cursor
            ):
                raise ValueError
            self.lines.extend(self.line(row) for row in rows)
            self.count += 1
            self.cursor = cursor
            self.done = not cursor or self.count >= 2
            self.partial = bool(self.done and cursor)
            return not self.done
        except (KeyError, ValueError, TypeError, OverflowError, AttributeError):
            raise ServiceError(503, "connected_result_invalid") from None


def connected_router(service, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 413, 422, 429, 503),
    )

    @r.get("/accounts", response_model=list[Account])
    def connected_accounts(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return service.list_accounts(owner, str(scope_id), request.scope["ada.principal"])

    @r.get("/calendar/access", response_model=Grant)
    def calendar_access(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return service.access(owner, str(scope_id), request.scope["ada.principal"])

    @r.put("/calendar/access", response_model=Grant)
    def set_calendar_access(
        scope_id: UUID, request: Request, body: Enroll, owner: str = Depends(current_user)
    ):
        return service.access(owner, str(scope_id), request.scope["ada.principal"], READ, body)

    return r
