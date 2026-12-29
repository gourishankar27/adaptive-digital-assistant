"""One-use, owner-session bound image inspection. No persistent content or model authority."""

import base64
import hashlib
import struct
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.memory import owned_scope
from ada.speech_worker import supervise
from ada.work_contracts import WorkInput


class Opening(WorkInput):
    processor: Literal["pixels", "asu"] = "pixels"
    device_id: UUID
    expected_epoch: int = Field(ge=0, strict=True)
    source: Literal["camera", "selected_png"]
    media_type: Literal["application/vnd.ada.rgb8"]
    width: int = Field(ge=16, le=320, strict=True)
    height: int = Field(ge=16, le=320, strict=True)
    sha256: str = Field(pattern="^[a-f0-9]{64}$", repr=False)
    foreground: StrictBool
    unlocked: StrictBool
    reviewed: StrictBool


class Binding(WorkInput):
    device_id: UUID
    capture_id: UUID


class Ticket(Binding):
    ttl_ms: int = 30000


class Frame(Binding):
    foreground: StrictBool
    unlocked: StrictBool
    question: str = Field(min_length=1, max_length=300, repr=False)
    rgb: str = Field(min_length=1, max_length=221184, repr=False)


class Inspection(WorkInput):
    capture_id: UUID
    answer: str = Field(min_length=1, max_length=1200, repr=False)
    basis: Literal["pixels", "asu"] = "pixels"
    uncertain: Literal[True] = True


@dataclass(repr=False)
class Active:
    key: tuple
    meta: Opening
    ticket: Ticket
    end: float
    stop: threading.Event = field(default_factory=threading.Event)
    started: bool = False


def invalid():
    raise ServiceError(422, "frame_invalid")


def expired():
    raise ServiceError(410, "frame_expired")


def busy():
    raise ServiceError(409, "frame_busy")


def inspect(pixels, meta, question, stop):
    info = supervise(
        [sys.executable, "-I", "-S", str(Path(__file__).with_name("frame_worker.py"))],
        struct.pack(">HH", meta.width, meta.height) + pixels,
        stop,
        timeout=4,
        limit=512,
    )
    mean = info["channels"]
    color = (
        ["red", "green", "blue"][mean.index(max(mean))] if max(mean) - min(mean) > 25 else "neutral"
    )
    level = sum(mean) // 3
    bright = "dark" if level < 60 else "bright" if level > 190 else "mid-brightness"
    side = info["contrast"]
    location = (
        "Brighter on the left."
        if side > 25
        else "Brighter on the right."
        if side < -25
        else "The halves have similar brightness."
    )
    return (
        f"Pixel check only · {meta.width} × {meta.height}. Overall {color}, {bright}. {location} "
        "I cannot verify objects, positions or words. You can describe what you see."
    )


class Frames:
    def __init__(self, scheduler, settings, capacity=None):
        self.scheduler = scheduler
        self.settings = settings
        self.lock = threading.RLock()
        self.current = None
        self.monotonic = time.monotonic
        self.inspect = inspect
        self.capacity = capacity
        self.vision = None
        if settings.provider == "asu":
            from ada.asu import AsuVision

            self.vision = AsuVision(settings)

    @property
    def protocol(self):
        if not self.settings.one_shot:
            return "disabled"
        return "ada-frame-asu-v1" if self.vision else "ada-frame-v1"

    def check(self, owner, scope, p, epoch=None):
        with self.scheduler.sessions.begin() as db:
            u = self.scheduler._owner(db, owner, p)
            owned_scope(db, owner, scope)
            if not (p.session_id or p.credential_id):
                raise ServiceError(403, "frame_device")
            if not self.settings.one_shot:
                raise ServiceError(409, "frame_disabled")
            if epoch is not None and u.data_epoch != epoch:
                expired()
            return owner, scope, p.digest, u.data_epoch

    def clear(self, run):
        run.stop.set()
        if self.current is run:
            self.current = None

    def exchange(self, owner, scope, p, b):
        key = self.check(owner, scope, p, getattr(b, "expected_epoch", None))
        with self.lock:
            now = self.monotonic()
            run = self.current
            if run and now >= run.end:
                self.clear(run)
                run = None
            if isinstance(b, Opening):
                if b.processor != ("asu" if self.vision else "pixels"):
                    raise ServiceError(409, "frame_processor_changed")
                if not (b.foreground and b.unlocked and b.reviewed and b.width * b.height <= 55296):
                    invalid()
                if run:
                    busy()
                ticket = Ticket(device_id=b.device_id, capture_id=uuid4())
                self.current = Active(key, b, ticket, now + 30)
                return ticket
            if (
                not run
                or key != run.key
                or run.ticket.capture_id != b.capture_id
                or b.device_id != run.ticket.device_id
            ):
                raise ServiceError(404, "frame_missing")
            if not isinstance(b, Frame):
                self.clear(run)
                return b
            if run.started:
                busy()
            run.started = True
        pixels = bytearray()
        try:
            if not (
                b.foreground and b.unlocked and b.question.isprintable() and b.question.strip()
            ):
                invalid()
            try:
                pixels.extend(base64.b64decode(b.rgb, validate=True))
            except ValueError:
                invalid()
            if (
                len(pixels) != 3 * run.meta.width * run.meta.height
                or hashlib.sha256(pixels).hexdigest() != run.meta.sha256
                or base64.b64encode(pixels).decode() != b.rgb
            ):
                invalid()
            try:
                if run.meta.processor == "asu":
                    if not self.vision or not self.capacity.acquire(blocking=False):
                        raise ServiceError(503, "frame_unavailable")
                    try:
                        if run.stop.is_set() or self.monotonic() >= run.end:
                            expired()
                        result = self.vision.inspect(pixels, run.meta, b.question, run.stop)
                    finally:
                        self.capacity.release()
                else:
                    result = self.inspect(pixels, run.meta, b.question, run.stop)
                if not isinstance(result, str) or not result.strip() or len(result) > 1200:
                    raise ValueError()
            except ServiceError:
                raise
            except Exception:
                if run.stop.is_set():
                    expired()
                raise ServiceError(503, "frame_unavailable") from None
            if self.check(owner, scope, p) != key:
                expired()
            with self.lock:
                if self.current is not run or self.monotonic() >= run.end:
                    expired()
                self.clear(run)
            return Inspection(capture_id=b.capture_id, answer=result, basis=run.meta.processor)
        finally:
            pixels[:] = bytes(len(pixels))
            with self.lock:
                self.clear(run)


def frame_router(service, current_user, errors):
    router = APIRouter(
        tags=["vision"],
        prefix="/v1/scopes/{scope_id}/vision",
        responses=errors(401, 403, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        def call(b):
            try:
                return service.exchange(owner, str(scope_id), request.scope["ada.principal"], b)
            except SQLAlchemyError:
                raise ServiceError(503, "frame_unavailable") from None

        return call

    run = Annotated[object, Depends(context)]

    @router.post("/open", response_model=Ticket)
    def open_frame(body: Opening, call: run):
        return call(body)

    @router.post("/frame", response_model=Inspection)
    def inspect_frame(body: Frame, call: run):
        return call(body)

    @router.post("/cancel", response_model=Binding)
    def cancel_frame(body: Binding, call: run):
        return call(body)

    return router
