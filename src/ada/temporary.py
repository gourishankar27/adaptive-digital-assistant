"""One-shot, non-replayable connected replies. Only opaque receipts survive restart."""

import json
import re
from dataclasses import dataclass
from threading import RLock, Timer
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import Field, StrictBool

from ada.connected import Bound, CalendarPages, Direct, actor, denied
from ada.errors import ServiceError
from ada.google_account import GoogleError
from ada.work_contracts import WorkInput
from ada.workspace import Pending

INTENT = re.compile(
    r"\b(?:gmail|google\s+drive|calendar|inbox|my\s+(?:e-?mails?|meetings?|appointments?|schedule)|what do i have (?:today|tomorrow)|when is my next (?:meeting|appointment))\b",
    re.I,
)


class ReadRequest(Direct):
    delivery: Literal["inline", "stream"] = "inline"


class Prompt(WorkInput):
    challenge_id: UUID
    title: str = Field(repr=False)
    message: str = Field(repr=False)


class Decision(WorkInput):
    challenge_id: UUID
    choice: Literal["allow_once", "deny_once"]
    unlocked: StrictBool
    foreground: StrictBool


class Card(WorkInput):
    scope_id: UUID
    operation_id: UUID
    account_id: UUID
    state: str
    label: str = Field(repr=False)
    timezone: str
    observed_at: int
    expires_at: int
    lines: list[str] = Field(default_factory=list, repr=False)
    partial: bool = False
    challenge: Prompt | None = None


@dataclass(repr=False)
class Turn:
    bound: Bound
    job: object
    delivery: str
    session: object = None
    challenge: Pending | None = None
    state: str = "working"
    card: Card | None = None
    timer: Timer | None = None

    def release(self):
        self.job = self.session = self.challenge = self.card = None
        if self.timer:
            self.timer.cancel()

    def dispatch(self, manager, p, choice):
        manager.service.guard(self.bound, p)

    def arguments(self):
        return "list_events", self.job.arguments()

    def accept(self, data):
        return self.job.accept(data)

    def finish(self, manager, p):
        b = self.bound
        state = "partial" if self.job.partial else "read"
        manager.service.guard(b, p, state if self.job.owned else "read_limited")
        lines = self.job.lines or ["No matching events in the returned data."]
        return manager.card(self, state, lines=lines, partial=self.job.partial)


def expired():
    raise ServiceError(410, "temporary_expired")


class Temporary:
    def __init__(self, service):
        self.service = service
        self.turns = {}
        self.lock = RLock()

    def clear(self):
        with self.lock:
            for t in self.turns.values():
                t.release()
            self.turns.clear()

    def drop(self, t):
        with self.lock:
            k = (t.bound.owner, t.bound.op)
            if self.turns.get(k) is t:
                del self.turns[k]
                t.release()

    def remember(self, t):
        b = t.bound
        with self.lock:
            if t.state == "preview":
                for prior in list(self.turns.values()):
                    if (
                        prior.state == "preview"
                        and prior.bound.owner == b.owner
                        and prior.bound.actor == b.actor
                    ):
                        self.drop(prior)
            if len(self.turns) >= 32:
                raise ServiceError(429, "temporary_capacity")
            self.turns[b.owner, b.op] = t
            t.timer = Timer(max(0, (b.expires - self.service.clock()) / 1000), self.drop, args=(t,))
            t.timer.daemon = True
            t.timer.start()

    def current(self, t):
        b = t.bound
        with self.lock:
            if (
                self.turns.get((b.owner, b.op)) is not t
                or not b.issued <= self.service.clock() < b.expires
            ):
                self.drop(t)
                expired()
            if t.state == "revoked":
                denied()

    def find(self, owner, scope, p, op, *, dismiss=False):
        with self.lock:
            t = self.turns.get((owner, op))
            if not t or t.bound.scope != scope or t.bound.actor != actor(p):
                expired()
            self.current(t)
        if not dismiss:
            try:
                self.service.guard(t.bound, p)
            except Exception:
                self.drop(t)
                raise
        return t

    def card(self, t, state, **values):
        b = t.bound
        return Card(
            scope_id=b.scope,
            operation_id=b.op,
            account_id=b.account,
            state=state,
            label=b.label,
            timezone=b.zone_name,
            observed_at=self.service.clock(),
            expires_at=b.expires,
            **values,
        )

    def start(self, owner, scope, p, body):
        b = self.service.issue(owner, scope, p, body)
        t = Turn(b, CalendarPages(b), body.delivery)
        self.remember(t)
        return self.run(t, p)

    def answer(self, t, p, body):
        with self.lock:
            self.current(t)
            if (
                not body.unlocked
                or not body.foreground
                or t.state != "approval"
                or not t.challenge
                or t.challenge.id != body.challenge_id
            ):
                denied()
            t.state = "working"
        return self.run(t, p, body.choice)

    def run(self, t, p, choice=None):
        try:
            return self._run(t, p, choice)
        except GoogleError as exc:
            self.drop(t)
            if choice == "deny_once":
                return self.card(t, "denied")
            if getattr(t, "dispatched", False):
                return self.card(t, "unknown")
            if exc.code == "google_rate_limited":
                raise ServiceError(429, "connected_quota") from None
            raise ServiceError(503, "connected_unconfirmed") from None
        except Exception:
            self.drop(t)
            raise

    def _run(self, t, p, choice):
        b = t.bound

        def check():
            self.current(t)
            self.service.guard(b, p)
            self.current(t)

        check()
        if not t.session:
            client = self.service.accounts.open(b.owner, b.source, b.account)
            with self.lock:
                self.current(t)
                t.session = client
        while True:
            check()
            with self.lock:
                self.current(t)
                name, arguments = t.arguments()
                session, pending = t.session, t.challenge

            def before_effect():
                self.current(t)
                t.dispatch(self, p, choice)
                self.current(t)

            result = session.call(name, arguments, pending, choice, authorize_effect=before_effect)
            check()
            with self.lock:
                self.current(t)
                t.challenge = None
                if choice == "deny_once":
                    self.drop(t)
                    return self.card(t, "denied")
                choice = None
                if isinstance(result, Pending):
                    t.challenge = result
                    t.state = "approval"
                    return self.card(
                        t,
                        "approval",
                        challenge=Prompt(
                            challenge_id=result.id, title=result.title, message=result.message
                        ),
                    )
                if not t.accept(result):
                    break
        with self.lock:
            self.current(t)
            card = t.finish(self, p)
            t.session = t.job = None
            self.current(t)
            if t.delivery == "stream":
                t.card = card
                t.state = "ready"
                return self.card(t, t.state)
            self.drop(t)
            return card

    def deliver(self, t, p):
        self.service.guard(t.bound, p)
        with self.lock:
            self.current(t)
            if t.state != "ready" or not t.card:
                expired()
            card = t.card
            self.drop(t)
            return card


def temporary_router(manager, current_user, errors):
    r = APIRouter(
        prefix="/v1/scopes/{scope_id}/connected",
        tags=["connected"],
        responses=errors(401, 404, 409, 410, 413, 422, 429, 503),
    )

    @r.post("/calendar/read", response_model=Card)
    def read_calendar(
        scope_id: UUID, request: Request, body: ReadRequest, owner: str = Depends(current_user)
    ):
        return manager.start(owner, str(scope_id), request.scope["ada.principal"], body)

    @r.get("/turns/{operation_id}", response_model=Card)
    def temporary_status(
        scope_id: UUID, operation_id: UUID, request: Request, owner: str = Depends(current_user)
    ):
        t = manager.find(owner, str(scope_id), request.scope["ada.principal"], operation_id)
        return manager.card(t, t.state)

    @r.post("/turns/{operation_id}/answer", response_model=Card)
    def provider_decision(
        scope_id: UUID,
        operation_id: UUID,
        request: Request,
        body: Decision,
        owner: str = Depends(current_user),
    ):
        p = request.scope["ada.principal"]
        t = manager.find(owner, str(scope_id), p, operation_id)
        return manager.answer(t, p, body)

    @r.post("/turns/{operation_id}/dismiss", response_model=Card)
    def dismiss_temporary(
        scope_id: UUID, operation_id: UUID, request: Request, owner: str = Depends(current_user)
    ):
        t = manager.find(
            owner, str(scope_id), request.scope["ada.principal"], operation_id, dismiss=True
        )
        manager.drop(t)
        return manager.card(t, "dismissed")

    @r.get(
        "/turns/{operation_id}/stream",
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
    )
    def stream_temporary(
        scope_id: UUID, operation_id: UUID, request: Request, owner: str = Depends(current_user)
    ):
        p = request.scope["ada.principal"]
        t = manager.find(owner, str(scope_id), p, operation_id)
        card = manager.deliver(t, p)

        def stream():
            try:
                manager.service.guard(t.bound, p)
                yield "event: card\ndata: " + json.dumps(card.model_dump(mode="json")) + "\n\n"
            except ServiceError:
                yield "event: expired\ndata: {}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    return r
