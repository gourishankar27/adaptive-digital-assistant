"""Owner-wide outreach consent and short, session-local presence."""

from contextlib import contextmanager
from datetime import datetime
from threading import RLock
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool

from ada.connected import actor
from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.memory import owned_scope
from ada.private_sources import PrivateSources
from ada.proposals import fingerprint
from ada.schedule_time import zone
from ada.work_contracts import WorkInput

Mode = Literal["auto", "home", "work", "public"]
MINUTE = 60000


class Preferences(WorkInput):
    selected: Mode
    zone: str = Field(min_length=1, max_length=80)
    quiet_start: int = Field(ge=0, lt=1440, strict=True)
    quiet_end: int = Field(ge=0, lt=1440, strict=True)
    enabled: StrictBool
    paused: StrictBool
    speech: StrictBool
    notices: StrictBool


class Expected(WorkInput):
    expected_epoch: int = Field(ge=0, strict=True)
    expected_revision: int = Field(ge=0, strict=True)


class Change(Preferences, Expected):
    operation_id: UUID


class Focus(Expected):
    operation_id: UUID
    minutes: int = Field(strict=True, ge=0, le=180)
    allow_due: StrictBool = False


class TimedQuiet(Expected):
    operation_id: UUID
    minutes: int = Field(strict=True, ge=0, le=1440)


class QuietReceipt(WorkInput):
    until: int
    revision: int
    scope_id: UUID
    epoch: int


class ContextHint(Expected):
    operation_id: UUID
    observed_at: int = Field(strict=True, ge=0, json_schema_extra={"format": "int64"})
    mode: Literal["home", "work", "public", "clear"]
    evidence_count: int = Field(strict=True, ge=0, le=4)
    sustained_ms: int = Field(strict=True, ge=0, le=600000)
    interrupted: StrictBool

    @property
    def resolved(self):
        if self.interrupted or self.evidence_count < 2 or self.sustained_ms < 60000:
            return "public"
        return self.mode


class Presence(Expected):
    foreground: StrictBool
    unlocked: StrictBool
    safe_route: StrictBool
    private_space: StrictBool
    guests: StrictBool
    shared: StrictBool
    call: StrictBool
    focus: StrictBool

    @property
    def private(self):
        return (
            self.foreground
            and self.unlocked
            and self.safe_route
            and self.private_space
            and not (self.guests or self.shared or self.call or self.focus)
        )


class Panel(Preferences):
    scope_id: UUID
    effective: Mode
    reason: str
    epoch: int
    revision: int
    cause: str | None
    speech_allowed: bool
    focus_until: int = Field(default=0, json_schema_extra={"format": "int64"})
    focus_due: bool = False
    focus_suggestion: bool = False
    place_inbox: bool = False
    promise_offer: bool
    expires_at: int


def defaults():
    return dict(
        selected="auto",
        zone="UTC",
        quiet_start=1320,
        quiet_end=480,
        enabled=False,
        paused=True,
        speech=False,
        notices=False,
    )


def local(now, name):
    try:
        return datetime.fromtimestamp(now / 1000, zone(name))
    except (ValueError, OverflowError, OSError):
        raise ServiceError(422, "outreach_invalid") from None


def quiet(config, now):
    if config.get("quiet_until", 0) > now:
        return True
    here = local(now, config["zone"])
    minute = here.hour * 60 + here.minute
    a, b = config["quiet_start"], config["quiet_end"]
    return a <= minute < b if a < b else minute >= a or minute < b


def compare(user, revision, body):
    if body.expected_epoch != user.data_epoch:
        raise ServiceError(410, "history_erased")
    if body.expected_revision != revision:
        raise ServiceError(409, "outreach_changed")


def conflict():
    raise ServiceError(409, "outreach_conflict")


class Modes(PrivateSources):
    def __init__(self, scheduler, settings):
        super().__init__(scheduler, settings)
        self.lock = RLock()
        self.live = {}
        self.contexts = {}
        self.recent_hints = {}

    @contextmanager
    def authority(self, owner, scope, p):
        actor(p)
        with self.lock, self.sessions.begin() as db:
            u = self.scheduler._owner(db, owner, p)
            owned_scope(db, owner, scope, lock=True)
            if not self.settings.outreach_enabled:
                self.live.clear()
                self.contexts.clear()
                self.recent_hints.clear()
                raise ServiceError(409, "outreach_disabled")
            k = str(uuid5(UUID(owner), f"ada:mode:{u.data_epoch}"))
            row = db.get(HistoryRecord, (owner, k))
            cfg = defaults()
            if row:
                if row.kind != "mode_control":
                    conflict()
                owned_scope(db, owner, row.scope_id, lock=True)
                cfg = self.history.read(db, u, row.scope_id, row)
                if row.quarantined:
                    cfg.update(
                        enabled=False, paused=True, speech=False, notices=False, cause="restore"
                    )
            self.prune(db, u, row.revision if row else 0)
            yield db, u, k, row, cfg

    def prune(self, db, user, revision):
        now = self.clock()
        self.recent_hints = {k: v for k, v in self.recent_hints.items() if v > now}
        for key, (hint, principal, scope) in list(self.contexts.items()):
            if (
                not self.settings.outreach_context
                or not hint.observed_at - 5000 <= now < hint.observed_at + 30000
                or key[0] == user.id
                and (key[1] != user.data_epoch or hint.expected_revision != revision)
            ):
                self.contexts.pop(key)
            elif key[0] == user.id:
                try:
                    self.scheduler._owner(db, user.id, principal)
                except ServiceError as e:
                    if e.status != 401:
                        raise
                    self.contexts.pop(key)

    def active(self, owner, now):
        return [
            hint
            for k, (hint, _, _) in self.contexts.items()
            if k[0] == owner
            and hint.mode != "clear"
            and hint.observed_at - 5000 <= now < hint.observed_at + 30000
        ]

    def effective(self, owner, cfg, now):
        choice = cfg["selected"]
        if choice == "auto":
            votes = {hint.resolved for hint in self.active(owner, now)}
            if len(votes) == 1 and "public" not in votes:
                return votes.pop(), "phone signals agree"
            return "public", "uncertain"
        return choice, "manual"

    def panel(self, user, scope, p, revision, cfg):
        now = self.clock()
        effective, reason = self.effective(user.id, cfg, now)
        ident = (user.id, user.data_epoch, actor(p))
        self.live = {k: v for k, v in self.live.items() if v[0] <= now < v[0] + 15000}
        lease = self.live.get(ident)
        until = cfg.get("focus_until", 0)
        focused = until > now
        allowed = bool(
            not focused
            and effective == "home"
            and all(v.resolved == "home" for v in self.active(user.id, now))
            and (
                cfg["selected"] != "auto"
                or ident in self.contexts
                and self.contexts[ident][0].resolved == "home"
            )
            and cfg["enabled"]
            and cfg["speech"]
            and not cfg["paused"]
            and not quiet(cfg, now)
            and lease
            and lease[1].expected_revision == revision
            and lease[1].private
            and all(
                k[:2] != ident[:2]
                or k == ident
                or (v[1].expected_revision == revision and v[1].private)
                for k, v in self.live.items()
            )
        )
        return Panel(
            **{key: cfg[key] for key in Preferences.model_fields},
            scope_id=scope,
            epoch=user.data_epoch,
            revision=revision,
            effective=effective,
            reason=reason,
            cause=cfg.get("cause"),
            speech_allowed=allowed,
            focus_until=until if focused else 0,
            focus_suggestion=bool(
                self.settings.outreach_focus
                and not focused
                and cfg["enabled"]
                and not cfg["paused"]
                and not quiet(cfg, now)
                and effective in ("home", "work")
                and 0 <= cfg.get("holds", {}).get("work", 0) <= now
                and all(not h.interrupted for h in self.active(user.id, now))
            ),
            focus_due=focused and cfg.get("focus_due", False),
            place_inbox=bool(
                not focused
                and self.settings.outreach_context
                and cfg["enabled"]
                and not cfg["paused"]
                and effective != "work"
                and not quiet(cfg, now)
                and 0 <= cfg.get("holds", {}).get("place", 0) <= now
                and ident in self.contexts
                and self.contexts[ident][0].mode != "clear"
                and all(not h.interrupted and h.mode != "work" for h in self.active(user.id, now))
            ),
            promise_offer=not focused
            and cfg["enabled"]
            and not cfg["paused"]
            and 0 <= cfg.get("holds", {}).get("promise", 0) <= now,
            expires_at=lease[0] + 15000 if allowed else 0,
        )

    def mode(self, owner, scope, p, body=None):
        with self.authority(owner, scope, p) as (db, user, key, row, cfg):
            revision = row.revision if row else 0
            if isinstance(body, (Change, Focus, TimedQuiet)):
                now = self.clock()
                if isinstance(body, (Focus, TimedQuiet)):
                    if isinstance(body, Focus) and not self.settings.outreach_focus:
                        raise ServiceError(409, "outreach_disabled")
                    if row and row.quarantined:
                        conflict()
                else:
                    local(now, body.zone)
                op = str(body.operation_id)
                binding = fingerprint([owner, scope, actor(p), body.model_dump(mode="json")])
                receipt = db.get(HistoryRecord, (owner, op))
                if receipt:
                    if (
                        receipt.kind != "mode_receipt"
                        or receipt.quarantined
                        or receipt.scope_id != scope
                        or cfg.get("op") != op
                        or self.history.read(db, user, scope, receipt)["binding"] != binding
                    ):
                        conflict()
                else:
                    compare(user, revision, body)
                    if isinstance(body, TimedQuiet):
                        values = cfg.copy()
                        cfg["quiet_until"] = now + body.minutes * MINUTE if body.minutes else 0
                    elif isinstance(body, Focus):
                        cfg.update(
                            focus_until=now + body.minutes * MINUTE if body.minutes else 0,
                            focus_due=bool(body.minutes and body.allow_due),
                        )
                        values = cfg.copy()
                    else:
                        values = body.model_dump(include=set(Preferences.model_fields))
                    cfg = values | {
                        "quiet_until": cfg.get("quiet_until", 0),
                        "focus_until": cfg.get("focus_until", 0),
                        "focus_due": cfg.get("focus_due", False),
                        "op": op,
                        "since": now
                        if cfg["paused"] or not cfg["enabled"]
                        else cfg.get("since", now),
                        "holds": cfg.get("holds", {}),
                        "resumed": cfg.get("resumed", {}),
                    }
                    if row:
                        self.history.replace(db, user, row.scope_id, row, cfg, reconfirm=True)
                    else:
                        self.history.add(db, user, scope, key, "mode_control", cfg)
                    self.history.add(
                        db, user, scope, op, "mode_receipt", {"binding": binding}, group=key
                    )
                    revision += 1
                    if (
                        isinstance(body, Focus)
                        and body.minutes
                        and (patterns := db.info.get("patterns"))
                    ):
                        patterns.capture(db, user, scope, "focus", op, key)
                    self.live = {k: v for k, v in self.live.items() if k[0] != owner}
                    self.contexts = {k: v for k, v in self.contexts.items() if k[0] != owner}
                if isinstance(body, TimedQuiet):
                    return QuietReceipt(
                        until=cfg.get("quiet_until", 0),
                        revision=revision,
                        scope_id=scope,
                        epoch=user.data_epoch,
                    )
            elif isinstance(body, ContextHint):
                if not self.settings.outreach_context:
                    raise ServiceError(409, "outreach_disabled")
                compare(user, revision, body)
                now = self.clock()
                ident = owner, user.data_epoch, actor(p)
                if not -5000 <= now - body.observed_at <= 10000:
                    conflict()
                prev = self.contexts.get(ident)
                if prev:
                    old, _, area = prev
                    if old.operation_id == body.operation_id:
                        if old != body or area != scope:
                            conflict()
                        return self.panel(user, scope, p, revision, cfg)
                    if old.observed_at >= body.observed_at:
                        conflict()
                if (
                    (len(self.contexts) >= 128 and not prev)
                    or (owner, body.operation_id) in self.recent_hints
                    or len(self.recent_hints) >= 4096
                ):
                    conflict()
                self.recent_hints[owner, body.operation_id] = now + 60000
                self.contexts[ident] = (body, p, scope)
                if body.resolved != "home":
                    self.live.pop(ident, None)
            elif isinstance(body, Presence):
                compare(user, revision, body)
                self.live[owner, user.data_epoch, actor(p)] = self.clock(), body
            return self.panel(user, scope, p, revision, cfg)


def mode_router(service, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/outreach",
        tags=["outreach"],
        responses=errors(401, 404, 409, 410, 422, 429, 503),
    )

    @r.get("/mode", response_model=Panel)
    def get_mode(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        return service.mode(owner, str(scope_id), request.scope["ada.principal"])

    @r.put("/mode", response_model=Panel)
    def change_mode(
        scope_id: UUID, request: Request, body: Change, owner: str = Depends(current_user)
    ):
        return service.mode(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/quiet", response_model=QuietReceipt)
    def timed_quiet(
        scope_id: UUID, request: Request, body: TimedQuiet, owner: str = Depends(current_user)
    ):
        return service.mode(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/focus", response_model=Panel)
    def focus_window(
        scope_id: UUID, request: Request, body: Focus, owner: str = Depends(current_user)
    ):
        return service.mode(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/context", response_model=Panel)
    def suggest_mode(
        scope_id: UUID, request: Request, body: ContextHint, owner: str = Depends(current_user)
    ):
        return service.mode(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.post("/presence", response_model=Panel)
    def presence(
        scope_id: UUID, request: Request, body: Presence, owner: str = Depends(current_user)
    ):
        return service.mode(owner, str(scope_id), request.scope["ada.principal"], body)

    return r
