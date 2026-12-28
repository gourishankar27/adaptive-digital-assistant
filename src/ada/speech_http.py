"""Single-worker, bounded, memory-only laptop dictation."""

import hmac
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request

from ada.errors import ServiceError
from ada.private_history import vocabulary
from ada.private_sources import Access, Consent, PrivateSources
from ada.speech_contracts import AudioAck, AudioChunk, AudioEnd, Binding, Interpretation, OpenAudio
from ada.speech_native import FAST
from ada.speech_play import PLAY, Playback, PlaybackFrame, PlayRequest
from ada.speech_worker import decode

SOURCE = "laptop_speech"


@dataclass(repr=False)
class Capture:
    key: tuple
    start: float
    last: float
    data: bytearray = field(default_factory=bytearray)
    hashes: list = field(default_factory=list)
    stop: threading.Event = field(default_factory=threading.Event)
    decoding: bool = False


class Speech(PrivateSources):
    version = "ada-speech-v1"
    warning = "Audio goes to the laptop over the private connection for transcription. The server discards it after use. Review before sending."

    def __init__(self, private):
        super().__init__(private.scheduler, private.settings)
        self.private = private
        self.history = private.history
        self.current = None
        self.guard = threading.RLock()
        self.monotonic = time.monotonic
        self.closed = deque(maxlen=2048)
        self.timer = None
        self.slot = threading.Lock()
        self.playback = Playback(self)
        self.decode = lambda audio, terms, stop: decode(self.settings, audio, terms, stop)

    def access(self, owner, scope, principal, source, body=None):
        state = super().access(owner, scope, principal, source, body)
        if source == PLAY:
            state.warning = "Bella reads checked public sentences on request. Speech may begin before the answer is complete. Microphone access is separate."
        return state

    def available(self, source):
        s = self.settings
        if source == PLAY:
            return bool(
                s.laptop_playback_enabled
                and s.speech_python
                and s.speech_pack
                and s.speech_ingress_key
            )
        return bool(
            s.laptop_speech_enabled and s.speech_ingress_key and s.speech_python and s.speech_models
        )

    def discard(self):
        if self.current:
            run = self.current
            self.current = None
            run.stop.set()
            run.data[:] = bytes(len(run.data))
            run.hashes.clear()
            self.closed.append((run.key[0], run.key[4]))
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def close(self):
        self.playback.clear()
        with self.guard:
            self.discard()

    def sweep(self):
        with self.guard:
            now = self.monotonic()
            r = self.current
            if r and (
                not self.available(SOURCE)
                or now - r.last >= (49 if r.decoding else 10)
                or now - r.start >= 360
            ):
                self.discard()

    def tick(self):
        with self.guard:
            self.sweep()
            if self.current and self.timer is threading.current_thread():
                self.arm()

    def arm(self):
        self.timer = threading.Timer(0.5, self.tick)
        self.timer.daemon = True
        self.timer.start()

    def consent(self, args, body):
        result = self.access(*args, SOURCE, body)
        with self.guard:
            if self.current and self.current.key[:2] == args[:2]:
                self.discard()
        return result

    def exchange(self, args, body):
        owner, scope, principal = args
        echo = body.model_dump(include=set(Binding.model_fields))
        with self.locked(*args, SOURCE) as (_, user, access):
            if body.epoch != user.data_epoch:
                raise ServiceError(410, "speech_expired")
            key = (
                owner,
                scope,
                principal.digest,
                body.device_id,
                body.stream_id,
                body.epoch,
                access.revision,
                access.sequence,
            )
            with self.guard:
                self.sweep()
                if (owner, body.stream_id) in self.closed:
                    raise ServiceError(410, "speech_expired")
                run = self.current
                now = self.monotonic()
                if isinstance(body, OpenAudio):
                    if run and run.key != key:
                        raise ServiceError(409, "speech_busy")
                    if run is None:
                        self.current = run = Capture(key, now, now)
                        self.arm()
                if not run or run.key != key:
                    raise ServiceError(404, "speech_missing")
                count = len(run.hashes)
                if type(body) is Binding:
                    self.discard()
                    return AudioAck(**echo, next_sequence=count, state="cancelled")
                if run.decoding:
                    raise ServiceError(409, "speech_busy")
                if isinstance(body, AudioChunk):
                    if body.sequence < count:
                        if body.sha256 != run.hashes[body.sequence]:
                            raise ServiceError(409, "speech_order")
                    elif body.sequence != count or len(run.data) != count * 8000:
                        raise ServiceError(409, "speech_order")
                    else:
                        chunk = body.decoded()
                        try:
                            run.data.extend(chunk)
                            run.hashes.append(body.sha256)
                            run.last = now
                        finally:
                            chunk[:] = bytes(len(chunk))
                if not isinstance(body, AudioEnd):
                    return AudioAck(**echo, next_sequence=len(run.hashes), state="open")
                if count != body.count:
                    raise ServiceError(409, "speech_order")
                run.decoding = True
                run.last = now
                duration = len(run.data) // 32
        acquired = self.slot.acquire(False)
        try:
            if not acquired:
                raise ServiceError(409, "speech_busy")
            terms = vocabulary(self.private, *args)
            try:
                if run.stop.is_set():
                    raise RuntimeError()
                output = self.decode(run.data, terms, run.stop)
                result = Interpretation(
                    **echo,
                    transcript_id=uuid4(),
                    engine="faster-whisper",
                    artifact_sha256=FAST["model.bin"],
                    language="en-US",
                    origin="laptop_asr",
                    start_ms=0,
                    end_ms=duration,
                    text=output,
                    trust="generated_interpretation",
                    review="required",
                )
            except Exception:
                if run.stop.is_set():
                    raise ServiceError(410, "speech_expired") from None
                raise ServiceError(503, "speech_unavailable") from None
            if terms != vocabulary(self.private, *args):
                raise ServiceError(410, "speech_expired")
            with self.locked(*args, SOURCE) as (_, _, fresh):
                with self.guard:
                    if (
                        self.current is not run
                        or run.stop.is_set()
                        or (fresh.revision, fresh.sequence) != key[-2:]
                    ):
                        raise ServiceError(410, "speech_expired")
                    return result
        finally:
            with self.guard:
                if self.current is run:
                    self.discard()
            if acquired:
                self.slot.release()


def speech_router(service, current_user, errors):
    router = APIRouter(
        prefix="/v1/scopes/{scope_id}/speech",
        tags=["speech"],
        responses=errors(401, 403, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        key = service.settings.speech_ingress_key
        ingress = request.headers.getlist("x-ada-speech-ingress")
        principal = request.scope["ada.principal"]
        if (
            not key
            or len(ingress) != 1
            or not hmac.compare_digest(key.encode(), ingress[0].encode())
            or not (principal.session_id or principal.credential_id)
            or "authorization" not in request.headers
        ):
            raise ServiceError(403, "speech_transport")
        return owner, str(scope_id), principal

    ctx = Annotated[tuple, Depends(context)]

    @router.get("/access", response_model=Access)
    def speech_access(args: ctx):
        return service.access(*args, SOURCE)

    @router.put("/access", response_model=Access)
    def speech_consent(args: ctx, body: Consent):
        return service.consent(args, body)

    @router.post("/start", response_model=AudioAck)
    def begin_speech(args: ctx, body: OpenAudio):
        return service.exchange(args, body)

    @router.post("/chunk", response_model=AudioAck)
    def add_speech(args: ctx, body: AudioChunk):
        return service.exchange(args, body)

    @router.post("/cancel", response_model=AudioAck)
    def cancel_speech(args: ctx, body: Binding):
        return service.exchange(args, body)

    @router.post("/finish", response_model=Interpretation)
    def finish_speech(args: ctx, body: AudioEnd):
        return service.exchange(args, body)

    @router.get("/play-access", response_model=Access)
    def playback_access(args: ctx):
        return service.access(*args, PLAY)

    @router.put("/play-access", response_model=Access)
    def playback_consent(args: ctx, body: Consent):
        result = service.access(*args, PLAY, body)
        service.playback.clear()
        return result

    @router.post("/play", response_model=PlaybackFrame)
    def voice_frame(args: ctx, body: PlayRequest):
        return service.playback.frame(args, body)

    return router
