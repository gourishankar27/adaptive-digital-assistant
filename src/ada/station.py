"""Authenticated local action broker. No Windows I/O in the API process."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import RLock, Timer
from typing import Literal
from uuid import UUID, uuid4
from weakref import ref

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool, model_validator

from ada.connected import actor
from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.memory import owned_scope
from ada.private_sources import PrivateSources
from ada.proposals import fingerprint
from ada.security import Principal
from ada.station_policy import classify, valid_request
from ada.station_policy import valid_path as valid_path
from ada.work_contracts import WorkInput

Action = Literal["find", "search", "summary", "view", "calculator", "workspace", "measure"]
TERM = {"completed", "declined", "failed", "unknown"}


class Operation(WorkInput):
    operation_id: UUID
    expected_epoch: int = Field(ge=0, strict=True)


class Enroll(Operation):
    helper_id: UUID = Field(repr=False)
    actions: list[Action] = Field(min_length=1, max_length=7)
    private_display: StrictBool
    review: Literal["confirm"]


class Grant(WorkInput):
    scope_id: UUID
    epoch: int
    grant_id: UUID | None = None
    actions: list[Action] = []
    private_display: bool = False
    expires_at: int = 0
    online: bool = False


class Revoke(WorkInput):
    operation_id: UUID
    grant_id: UUID


class Direct(Operation):
    grant_id: UUID
    action: Action
    path: str | None = Field(default=None, repr=False)
    query: str | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def shape(self):
        if not valid_request(self.action, self.path, self.query):
            raise ValueError("Invalid Windows action")
        return self


class Status(WorkInput):
    operation_id: UUID
    scope_id: UUID
    state: Literal[
        "requested",
        "approved",
        "executing",
        "completed",
        "declined",
        "failed",
        "unknown",
        "preview",
    ]
    expires_at: int


@dataclass(repr=False)
class Job:
    source: Principal
    request: Direct
    expires: int
    state: str = "requested"
    lines: list[str] = field(default_factory=list)
    partial: bool = False


@dataclass(repr=False)
class Station:
    principal: Principal
    id: UUID
    helper: UUID
    epoch: int
    issued: int
    seen: int
    expires: int
    actions: tuple
    private: bool
    jobs: dict = field(default_factory=dict)


def deny(code="station_denied"):
    raise ServiceError(409, code)


def expired():
    raise ServiceError(410, "station_expired")


class Broker(PrivateSources):
    def __init__(self, scheduler, settings):
        super().__init__(scheduler, settings)
        self.lock = RLock()
        self.live = {}

    def enabled(self):
        return {"find", "search", "summary"}

    def sweep(self):
        now = self.clock()
        for key, s in list(self.live.items()):
            if not s.issued <= now < s.expires:
                self.live.pop(key)
            else:
                for op, j in list(s.jobs.items()):
                    if j.expires <= now:
                        s.jobs.pop(op)

    def forget(self, reference, op):
        with self.lock:
            if s := reference():
                s.jobs.pop(op, None)

    @contextmanager
    def gate(self, owner, scope, p):
        with self.lock, self.sessions.begin() as db:
            u = self.scheduler._owner(db, owner, p)
            owned_scope(db, owner, scope, lock=True)
            if not self.settings.station_enabled:
                self.live.clear()
                deny("station_disabled")
            if not (p.session_id or p.credential_id):
                deny()
            self.sweep()
            s = self.live.get((owner, scope))
            if s:
                try:
                    self.scheduler._owner(db, owner, s.principal)
                except ServiceError:
                    self.live.pop((owner, scope), None)
                    s = None
            yield db, u, s

    def claim(self, db, u, scope, p, op, state, expires):
        if db.get(HistoryRecord, (u.id, str(op))):
            deny("station_conflict")
        self.history.add(
            db,
            u,
            scope,
            op,
            "station_receipt",
            dict(session=fingerprint([scope, actor(p)]), state=state, expires=expires),
        )

    def display(self, scope, u, s):
        if not s:
            return Grant(scope_id=scope, epoch=u.data_epoch)
        return Grant(
            scope_id=scope,
            epoch=u.data_epoch,
            grant_id=s.id,
            actions=sorted(set(s.actions) & self.enabled()),
            private_display=s.private,
            expires_at=s.expires,
            online=0 <= self.clock() - s.seen < 15000,
        )

    def grant(self, owner, scope, p, b=None):
        with self.lock:
            with self.gate(owner, scope, p) as (db, u, s):
                now = self.clock()
                if isinstance(b, Enroll):
                    if b.expected_epoch != u.data_epoch:
                        expired()
                    if (
                        not p.session_id
                        or len(set(b.actions)) != len(b.actions)
                        or not set(b.actions) <= self.enabled()
                    ):
                        deny()
                    if s:
                        deny("station_conflict")
                    s = Station(
                        p,
                        uuid4(),
                        b.helper_id,
                        u.data_epoch,
                        now,
                        now,
                        now + 1800000,
                        tuple(b.actions),
                        b.private_display,
                    )
                    self.claim(db, u, scope, p, b.operation_id, "enrolled", s.expires)
                elif isinstance(b, Revoke):
                    if not s or s.id != b.grant_id:
                        deny("station_changed")
                    self.claim(db, u, scope, p, b.operation_id, "revoked", now)
                    s = None
                result = self.display(scope, u, s)
            if b is not None:
                if s:
                    self.live[owner, scope] = s
                else:
                    self.live.pop((owner, scope), None)
            return result

    def submit(self, owner, scope, p, b):
        with self.lock:
            with self.gate(owner, scope, p) as (db, u, s):
                if u.data_epoch != b.expected_epoch:
                    expired()
                if not s or not self.display(scope, u, s).online:
                    deny("station_offline")
                if (
                    b.grant_id != s.id
                    or b.action not in s.actions
                    or b.action not in self.enabled()
                ):
                    deny()
                risk = classify(b.action, s.private)
                if risk == "deny":
                    deny()
                if len(s.jobs) >= 8:
                    raise ServiceError(429, "station_capacity")
                op = b.operation_id
                j = Job(p, b, min(self.clock() + 90000, s.expires))
                self.claim(db, u, scope, p, op, j.state, j.expires)
            s.jobs[op] = j
            timer = Timer(90, self.forget, args=(ref(s), op))
            timer.daemon = True
            timer.start()
            return Status(scope_id=scope, operation_id=op, state=j.state, expires_at=j.expires)


def station_router(service, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/station",
        tags=["station"],
        responses=errors(401, 404, 409, 410, 413, 422, 429, 503),
    )

    @r.get("/grant", response_model=Grant)
    def station_state(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return service.grant(owner, str(scope_id), request.scope["ada.principal"])

    @r.put("/grant", response_model=Grant)
    def station_grant(
        scope_id: UUID, request: Request, body: Enroll, owner: str = Depends(current_user)
    ):
        return service.grant(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/revoke", response_model=Grant)
    def station_revoke(
        scope_id: UUID, request: Request, body: Revoke, owner: str = Depends(current_user)
    ):
        return service.grant(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/request", response_model=Status)
    def station_action(
        scope_id: UUID, request: Request, body: Direct, owner: str = Depends(current_user)
    ):
        return service.submit(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
