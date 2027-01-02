"""Redacted, scope-checked diagnostics. No automatic model call or repair."""

import re
import threading
import time
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.feature_generation import Input
from ada.features import FeatureWrite, require
from ada.host_security import HostError
from ada.models import Claim, Conversation, Request, RetrievalTrace, User, now_ms
from ada.nightly import State as NightlyState
from ada.nightly import status as nightly_status
from ada.operations import RecoveryError
from ada.records import AnswerTrace, Records, Ref
from ada.retrieval import (
    DocumentChunk,
    _base_query,
    _document_base_query,
    _valid_document,
    _valid_evidence,
    response_citations,
    response_document_citations,
)
from ada.schema import SCHEMA_HEAD

mark = time.perf_counter_ns


def elapsed_ms(start):
    return (mark() - start) // 1_000_000


def trace_grant(f, db, conversation):
    if not f or "trace" not in f.names:
        return None
    try:
        state = f.require(db, db.get(User, conversation.owner_id), conversation.scope_id, "trace")
        return state.revision
    except ServiceError:
        return None


def capture_answer(f, db, request, duration, first):
    if not f or "trace" not in f.names:
        return
    trace = db.get(RetrievalTrace, (request.owner_id, request.id))
    details = trace and trace.plan.get("stage_metrics")
    if not details or trace.plan.get("no_derivation"):
        return
    try:
        with db.begin_nested():
            user = db.get(User, request.owner_id)
            f.require(db, user, trace.scope_id, "trace", revision=details["grant"])
            store = Records(f.history, db, user, trace.scope_id)
            store.save(
                "answer_trace",
                AnswerTrace(
                    attempt=request.attempt,
                    capture_ms=details["capture"],
                    selection_ms=details["selection"],
                    provider_ms=duration,
                    first_ms=first,
                    shortened=bool(trace.budget.get("history_shortened")),
                    sources=[Ref(kind="request", id=request.id, revision=request.attempt)],
                ),
                anchor=request.id,
            )
    except (ServiceError, SQLAlchemyError, ValueError, KeyError, TypeError):
        # Optional metrics must not undo a completed answer.
        return


class Why(BaseModel):
    notes: list[str]
    legacy: bool
    capture_ms: int | None
    retrieval_ms: int
    selection_ms: int | None
    provider_ms: int | None
    first_ms: int | None
    response_ms: int | None
    optional_ms: int | None
    offered: list[str]
    cited: list[str]
    unknown: int
    hidden: int
    omitted: int
    history_omitted: int
    shortened: bool | None
    truncated: bool
    mode: str


def visible_label(db, owner, scope, item, now):
    label = item.get("label", "")
    if not re.fullmatch(r"[MD][0-9]{1,4}", label) or item.get("scope_id") != scope:
        return False
    if "claim_id" in item:
        found = db.execute(
            _base_query(owner, scope, now).where(
                Claim.id == item["claim_id"], Claim.status == "active"
            )
        ).first()
        return (
            found
            and found[1].id == item["evidence"]["source_version_id"]
            and found[1].content_hash == item["evidence"]["content_hash"]
            and _valid_evidence(*found, db=db)
        )
    if "chunk_id" in item:
        found = db.execute(
            _document_base_query(owner, scope, now).where(DocumentChunk.id == item["chunk_id"])
        ).first()
        return found and found[1].id == item["source_version_id"] and _valid_document(*found)
    return False


def explain(f, principal, scope, rid):
    with f.locked(principal, scope) as (db, user):
        f.require(db, user, scope, "trace")
        request = db.get(Request, (user.id, rid))
        trace = db.get(RetrievalTrace, (user.id, rid))
        conv = db.get(Conversation, request.conversation_id) if request else None
        require(
            request
            and request.status == "completed"
            and trace
            and trace.scope_id == scope
            and conv
            and conv.scope_id == scope
            and conv.owner_id == user.id
            and not trace.plan.get("no_derivation"),
            404,
            "trace_unavailable",
        )
        now = now_ms()
        store = Records(f.history, db, user, scope, instant=now)
        row = store.find("answer_trace", rid)
        try:
            detail = store.open(row) if row else None
        except ServiceError:
            detail = None
        selected = trace.selected + (trace.document_selected or [])
        citations, invalid = response_citations(request.response, trace)
        docs, other = response_document_citations(request.response, trace)
        marks = {x["label"] for x in citations + docs}
        offered = [x["label"] for x in selected if visible_label(db, user.id, scope, x, now)]
        extra = store.find("decision", rid) if f.initiative.enabled(db, user, scope) else None
        try:
            optional = (
                max(0, extra.created_at - request.finished_at)
                if extra and store.open(extra)
                else None
            )
        except ServiceError:
            optional = None
        from ada.inner_context import explain as used_notes

        return Why(
            notes=used_notes(f, db, conv, request),
            legacy=detail is None,
            capture_ms=detail.capture_ms if detail else None,
            retrieval_ms=trace.retrieval_ms,
            selection_ms=detail.selection_ms if detail else None,
            provider_ms=detail.provider_ms if detail else None,
            first_ms=detail.first_ms if detail else None,
            shortened=detail.shortened if detail else None,
            response_ms=max(0, request.finished_at - request.started_at)
            if request.finished_at
            else None,
            optional_ms=optional,
            offered=offered,
            cited=[s for s in offered if s in marks],
            hidden=len(selected) - len(offered),
            unknown=len(invalid) + len(other),
            mode=trace.plan.get("reason", "unknown"),
            history_omitted=trace.budget.get("history_pairs_omitted", 0),
            omitted=sum(
                x.get("decision") != "selected"
                for x in trace.candidates + (trace.document_candidates or [])
            ),
            truncated=bool(trace.budget.get("candidate_pool_truncated")),
        )


Component = Literal[
    "server",
    "authentication",
    "schema",
    "model",
    "background",
    "reminders",
    "voice",
    "gpu",
    "memory",
    "disk",
    "backup",
    "protocol",
]
Code = Literal[
    "ready",
    "unavailable",
    "unknown",
    "limited",
    "paused",
    "configured",
    "busy",
    "timeout",
    "stale",
    "off",
    "fixture",
    "fixture_pass",
]


class Check(BaseModel):
    component: Component
    code: Code
    observed_at: int
    nightly: NightlyState | None = None


class Probe(FeatureWrite):
    scope_id: UUID


class Ready(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ready: bool


class Health:
    def __init__(self, f):
        self.f = f
        self.voice = None
        self._mutex = threading.Lock()
        self._expires = 0
        self._readings = {}
        self._observed = 0

    def read(self):
        from ada.host_health import resources

        return resources(Path.cwd())

    def resources(self):
        with self._mutex:
            if time.monotonic() >= self._expires:
                self._readings = self.read()
                self._observed = now_ms()
                self._expires = time.monotonic() + 15
            return self._readings, self._observed

    def inspect(self, principal, scope, component):
        f = self.f
        with f.locked(principal, scope) as (db, user):
            state = f.require(db, user, scope, "trace")
            if component == "schema":
                try:
                    current = db.scalar(text("SELECT version_num FROM alembic_version"))
                    return Check(
                        component=component,
                        code="ready" if current == SCHEMA_HEAD else "unavailable",
                        observed_at=now_ms(),
                    )
                except SQLAlchemyError:
                    raise ServiceError(503, "schema_unavailable") from None
        observed = now_ms()
        code = "unknown"
        nightly = None
        try:
            if component in ("server", "authentication", "protocol"):
                code = "ready"
            elif component == "background":
                code = "paused" if state.pause_background else "configured"
            elif component == "reminders":
                code = "configured" if f.settings.scheduler_enabled else "off"
            elif component == "voice":
                if self.voice and self.voice.available():
                    code = "ready" if self.voice.state() == "ready" else "configured"
                else:
                    code = "unavailable"
            elif component == "model":
                with f.chat.capacity._cond:
                    busy = f.chat.capacity._value == 0
                code = (
                    "busy" if busy else "fixture" if f.settings.provider == "fake" else "configured"
                )
            elif component in ("disk", "memory", "gpu"):
                data, observed = self.resources()
                field, minimum = {
                    "disk": ("disk_free_bytes", 2**30),
                    "memory": ("memory_available_percent", 10),
                    "gpu": ("gpu_utilization", 0),
                }[component]
                value = data.get(field)
                if value is not None:
                    code = (
                        "limited"
                        if value < minimum or (component == "gpu" and value > 90)
                        else "ready"
                    )
            elif component == "backup" and any(
                t.feature == "backup_state" and t.effective for t in state.features
            ):
                folder = f.settings.feature_backup_root
                nightly = NightlyState()
                if folder:
                    root = Path(folder)
                    if not root.is_absolute() or root.drive.startswith(chr(92) * 2):
                        raise ValueError
                    nightly = nightly_status(root)
                code = {
                    "verified": "ready",
                    "running": "busy",
                    "missing": "unavailable",
                    "unknown": "unknown",
                }.get(nightly.code, "stale")
            elif component == "backup" and f.settings.feature_backup_root:
                from ada.host_health import backup_state

                root = Path(f.settings.feature_backup_root)
                if root.is_absolute() and not root.drive.startswith("\\\\"):
                    code = {"current": "ready", "stale": "stale", "missing": "unavailable"}.get(
                        backup_state(root, 24)["state"], "unknown"
                    )
        except (OSError, ValueError, RuntimeError, TypeError, RecoveryError, HostError):
            if nightly:
                nightly = NightlyState(code="unknown")
            code = "unknown"
        with f.locked(principal, scope) as (db, user):
            f.require(db, user, scope, "trace", revision=state.revision)
            require(user.data_epoch == state.epoch)
        return Check(component=component, code=code, observed_at=observed, nightly=nightly)


def diagnostic_routes(api, f, auth):
    @api.get("/v1/requests/{request_id}/why", response_model=Why)
    def why(request_id: UUID, scope_id: UUID, principal=auth):
        return explain(f, principal, str(scope_id), str(request_id))

    @api.get("/v1/me/checkup", response_model=Check, response_model_exclude_none=True)
    def checkup(scope_id: UUID, component: Component = "server", principal=auth):
        return f.health.inspect(principal, str(scope_id), component)

    @api.post("/v1/me/checkup/model", response_model=Check)
    def probe(body: Probe, principal=auth):
        scope = str(body.scope_id)

        def prepare(db, user):
            require(body.epoch == user.data_epoch)
            return Input("This is a synthetic readiness test. Return ready true.", {})

        with f.locked(principal, scope) as (db, user):
            f.require(db, user, scope, "trace", revision=body.expected_revision)
            require(user.data_epoch == body.epoch)
        try:
            return f.generation.run(
                principal,
                scope,
                "trace",
                body.expected_revision,
                "diagnostic",
                Ready,
                prepare,
                lambda db, user, result: Check(
                    component="model",
                    code="fixture_pass" if f.settings.provider == "fake" else "ready",
                    observed_at=now_ms(),
                ),
                validate=lambda result, packet: result.ready,
                timeout=5,
                cap=128,
            )
        except ServiceError as exc:
            if exc.status < 500:
                raise
            code = {"provider_timeout": "timeout", "generation_capacity_busy": "busy"}.get(
                exc.code, "unavailable"
            )
            return Check(component="model", code=code, observed_at=now_ms())
