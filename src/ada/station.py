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

Action = Literal[
    "find",
    "search",
    "summary",
    "view",
    "calculator",
    "workspace",
    "measure",
    "project",
    "project_public",
]
TERM = {"completed", "declined", "failed", "unknown"}


class Operation(WorkInput):
    operation_id: UUID
    expected_epoch: int = Field(ge=0, strict=True)


class Enroll(Operation):
    folder_label: str = Field(
        default="Current enrolled folder",
        pattern=r"^[A-Za-z0-9_][A-Za-z0-9 _.\-]{0,95}$",
        repr=False,
    )
    helper_id: UUID = Field(repr=False)
    actions: list[Action] = Field(min_length=1, max_length=9)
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


class Pull(WorkInput):
    grant_id: UUID
    helper_id: UUID = Field(repr=False)
    private_display: StrictBool


class Task(WorkInput):
    operation_id: UUID
    action: Action
    stage: Literal["read", "inspect", "apply"]
    path: str | None = Field(default=None, repr=False)
    query: str | None = Field(default=None, repr=False)
    expires_at: int
    version: str | None = None


class Packet(WorkInput):
    job: Task | None = None


class Answer(Pull):
    operation_id: UUID
    stage: Literal["read", "inspect", "apply"]
    outcome: Literal["completed", "failed", "unknown"]
    lines: list[str] = Field(default_factory=list, max_length=12, repr=False)
    partial: StrictBool = False
    version: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def safe(self):
        if (
            any(not line.isprintable() or not 0 < len(line) <= 400 for line in self.lines)
            or sum(len(v.encode()) for v in self.lines) > 8192
        ):
            raise ValueError("Invalid station output")
        return self


class Preview(WorkInput):
    operation_id: UUID
    preview_id: UUID
    action: Action
    target: str = Field(repr=False)
    version: str
    effects: str
    expires_at: int


class Decision(Revoke):
    preview_id: UUID
    decision: Literal["approve", "decline"]
    method: Literal["tap"]
    foreground: StrictBool
    unlocked: StrictBool


class Check(Pull):
    operation_id: UUID
    version: str


EFFECTS = {
    "workspace": "Open the approved folder in the ADA workspace on Windows. List at most 12 safe filenames and open a blank scratch editor. No save, startup tasks or network access.",
    "calculator": "Start the enrolled Windows Calculator on the laptop, without arguments.",
    "view": "Show this text in an inert, read-only ADA window on the laptop.",
}


class Report(Status):
    preview: Preview | None = None
    lines: list[str] = Field(default_factory=list, repr=False)
    partial: bool = False


@dataclass(repr=False)
class Job:
    source: Principal
    request: Direct
    expires: int
    state: str = "requested"
    lines: list[str] = field(default_factory=list)
    partial: bool = False
    stage: str | None = None
    preview: Preview | None = None
    digest: str = ""
    used: bool = False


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
    folder_label: str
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
        return (
            {"find", "search", "summary", "view", "calculator", "workspace"}
            | ({"measure"} if self.settings.station_measure else set())
            | ({"project"} if self.settings.station_projects else set())
            | (
                {"project_public"}
                if self.settings.station_projects and self.settings.station_github
                else set()
            )
        )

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
                        b.folder_label,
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

    def receipt(self, db, u, scope, p, op):
        row = db.get(HistoryRecord, (u.id, str(op)))
        if row and row.kind == "station_receipt" and row.scope_id == scope and not row.quarantined:
            data = self.history.read(db, u, scope, row)
            if data["session"] == fingerprint([scope, actor(p)]) and data["state"] not in {
                "enrolled",
                "revoked",
            }:
                return row, data
        raise ServiceError(404, "station_missing")

    def change(self, db, u, scope, j, state):
        row, data = self.receipt(db, u, scope, j.source, j.request.operation_id)
        if data["state"] in TERM:
            deny("station_conflict")
        self.history.replace(db, u, scope, row, data | dict(state=state))
        j.state = state

    def helper(self, s, p, b):
        if not s or s.id != b.grant_id or s.helper != b.helper_id or actor(s.principal) != actor(p):
            deny()
        s.seen = self.clock()
        s.private = b.private_display and s.private

    def pull(self, owner, scope, p, b):
        with self.gate(owner, scope, p) as (db, u, s):
            self.helper(s, p, b)
            for op, j in s.jobs.items():
                if j.state not in ("requested", "approved"):
                    continue
                try:
                    self.scheduler._owner(db, owner, j.source)
                except ServiceError:
                    self.change(db, u, scope, j, "declined")
                    continue
                req = j.request
                if req.action not in self.enabled() or req.action not in s.actions:
                    self.change(db, u, scope, j, "declined")
                    continue
                if j.state == "approved":
                    if not self.acceptable(s, j):
                        self.change(db, u, scope, j, "declined")
                        continue
                    j.stage = "apply"
                else:
                    j.stage = "inspect" if req.action in EFFECTS else "read"
                self.change(db, u, scope, j, "executing")
                return Packet(
                    job=Task(
                        operation_id=op,
                        stage=j.stage,
                        action=req.action,
                        path=req.path,
                        query=req.query,
                        version=j.preview.version if j.preview else None,
                        expires_at=min(j.expires, j.preview.expires_at) if j.preview else j.expires,
                    )
                )
            return Packet()

    def answer(self, owner, scope, p, b):
        with self.gate(owner, scope, p) as (db, u, s):
            self.helper(s, p, b)
            j = s.jobs.get(b.operation_id)
            if not j or j.state != "executing" or b.stage != j.stage:
                deny("station_changed")
            self.scheduler._owner(db, owner, j.source)
            if j.request.action not in self.enabled():
                deny()
            next_state = b.outcome
            if j.stage != "read" and b.lines:
                deny()
            if b.outcome == "completed":
                if j.stage == "inspect":
                    if not b.version:
                        deny()
                    a = j.request.action
                    j.preview = Preview(
                        operation_id=b.operation_id,
                        preview_id=uuid4(),
                        action=a,
                        target=j.request.path
                        or ("Windows Calculator" if a == "calculator" else s.folder_label),
                        version=b.version,
                        effects=EFFECTS[a],
                        expires_at=min(j.expires, self.clock() + 60000),
                    )
                    j.digest = self.binding(j)
                    next_state = "preview" if classify(a, s.private) == "review" else "approved"
                elif j.stage == "apply":
                    if not j.used:
                        deny()
                else:
                    j.lines, j.partial = b.lines, b.partial
            self.change(db, u, scope, j, next_state)
            return Status(
                scope_id=scope, operation_id=b.operation_id, state=j.state, expires_at=j.expires
            )

    @staticmethod
    def binding(j):
        return fingerprint(
            [actor(j.source), j.request.model_dump(mode="json"), j.preview.model_dump(mode="json")]
        )

    def acceptable(self, s, j):
        return bool(
            j.preview
            and not j.used
            and self.clock() < j.preview.expires_at
            and j.digest == self.binding(j)
            and j.request.action in self.enabled()
            and j.request.action in s.actions
            and (s.private or j.request.action == "calculator")
        )

    def decision(self, owner, scope, p, b):
        with self.gate(owner, scope, p) as (db, u, s):
            self.receipt(db, u, scope, p, b.operation_id)
            j = s.jobs.get(b.operation_id) if s else None
            if (
                not j
                or s.id != b.grant_id
                or j.state != "preview"
                or not j.preview
                or j.preview.preview_id != b.preview_id
            ):
                deny("station_changed")
            if self.clock() >= j.preview.expires_at:
                expired()
            if not b.foreground or not b.unlocked:
                deny()
            if b.decision == "approve" and (
                not self.acceptable(s, j) or not self.display(scope, u, s).online
            ):
                deny("station_changed")
            self.change(db, u, scope, j, "approved" if b.decision == "approve" else "declined")
            return Status(
                operation_id=b.operation_id, scope_id=scope, state=j.state, expires_at=j.expires
            )

    def checkpoint(self, owner, scope, p, b):
        with self.gate(owner, scope, p) as (db, u, s):
            self.helper(s, p, b)
            j = s.jobs.get(b.operation_id)
            if (
                not j
                or j.stage != "apply"
                or j.state != "executing"
                or not self.acceptable(s, j)
                or b.version != j.preview.version
            ):
                deny("station_changed")
            self.scheduler._owner(db, owner, j.source)
            self.change(db, u, scope, j, "executing")
            j.used = True
            return Status(
                operation_id=b.operation_id,
                scope_id=scope,
                state=j.state,
                expires_at=j.preview.expires_at,
            )

    def status(self, owner, scope, p, op, dismiss=False):
        with self.gate(owner, scope, p) as (db, u, s):
            row, data = self.receipt(db, u, scope, p, op)
            j = s.jobs.get(op) if s else None
            lines, partial = [], False
            state = data["state"]
            if j is None and state not in TERM:
                state = "unknown"
                self.history.replace(db, u, scope, row, data | dict(state=state))
            if j:
                if state in ("preview", "approved") and self.clock() >= j.preview.expires_at:
                    state = "declined"
                    self.change(db, u, scope, j, state)
                if dismiss and state not in TERM:
                    state = "unknown" if state == "executing" else "declined"
                    self.change(db, u, scope, j, state)
                if state in TERM:
                    if not dismiss and state == "completed":
                        lines, partial = j.lines, j.partial
                    s.jobs.pop(op, None)
            return Report(
                scope_id=scope,
                operation_id=op,
                state=state,
                expires_at=data["expires"],
                preview=j.preview if j and state == "preview" else None,
                lines=lines,
                partial=partial,
            )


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

    @r.post("/next", response_model=Packet)
    def station_next(
        scope_id: UUID, request: Request, body: Pull, owner: str = Depends(current_user)
    ):
        return service.pull(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/answer", response_model=Status)
    def station_answer(
        scope_id: UUID, request: Request, body: Answer, owner: str = Depends(current_user)
    ):
        return service.answer(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.get("/operations/{operation_id}", response_model=Report)
    def station_result(
        scope_id: UUID, operation_id: UUID, request: Request, owner: str = Depends(current_user)
    ):
        return service.status(owner, str(scope_id), request.scope["ada.principal"], operation_id)

    @r.post("/operations/{operation_id}/dismiss", response_model=Report)
    def station_cancel(
        scope_id: UUID, operation_id: UUID, request: Request, owner: str = Depends(current_user)
    ):
        return service.status(
            owner, str(scope_id), request.scope["ada.principal"], operation_id, True
        )

    @r.post("/decision", response_model=Status)
    def station_decide(
        scope_id: UUID, request: Request, body: Decision, owner: str = Depends(current_user)
    ):
        return service.decision(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/check", response_model=Status)
    def station_check(
        scope_id: UUID, request: Request, body: Check, owner: str = Depends(current_user)
    ):
        return service.checkpoint(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
