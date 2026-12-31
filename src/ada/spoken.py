"""A wake turn grants a conversational response only. No ASR material becomes evidence."""

import re
import threading
import time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ada.errors import ServiceError
from ada.evidence import content_hash, public_source_version, record_source, validate_text
from ada.memory import SourceVersionOutput, owned_scope
from ada.models import Conversation, SourceVersion
from ada.models import Request as Chat
from ada.proposals import fingerprint
from ada.stream_contracts import StreamStatus
from ada.work_contracts import WorkInput

# Each speech model is accepted only under its own name.
MODELS = {
    "sherpa.zipformer.en.v1": "3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3",
    "sherpa.parakeet.tdt.v2": "b6678f0e972a038eb45f0f891c3a6be4a810131570e1d4b4702112a7b5aacfbb",
}


class WakeLease(WorkInput):
    lease_id: UUID
    device_id: UUID
    data_epoch: int = Field(strict=True, ge=0)


class WakeHold(WakeLease):
    ttl_ms: int


class Spoken(WakeLease):
    version: Literal["ada-hands-free-v1"]
    origin: Literal["android_wake", "windows_wake"]
    request_id: UUID
    scope_id: UUID
    transcript_id: UUID
    engine_id: Literal["sherpa.zipformer.en.v1", "sherpa.parakeet.tdt.v2"]
    engine_version: Literal["1.13.8"]
    model_sha256: Literal[
        "3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3",
        "b6678f0e972a038eb45f0f891c3a6be4a810131570e1d4b4702112a7b5aacfbb",
    ]
    duration_ms: int = Field(strict=True, ge=1, le=60000)
    language: Literal["en-US"]
    content: str = Field(min_length=1, max_length=4000, repr=False)
    transcript: str = Field(min_length=1, max_length=4000, repr=False)

    @model_validator(mode="after")
    def exact(self):
        validate_text(self.transcript)
        if (
            not self.content.strip()
            or len(self.content.split()) < 2
            or re.search(
                r"\b(?:e-?mails?|inbox|gmail|calendar|meetings?|appointments?|schedule|send|delete|approve|confirm|stop|cancel|purchase)\b",
                self.content,
                re.I,
            )
            or self.content != self.transcript
            or self.transcript_id != self.request_id
            or MODELS[self.engine_id] != self.model_sha256
        ):
            raise ValueError("complete spoken input required")
        return self


class Endorsement(WorkInput):
    operation_id: UUID
    source_version_id: UUID
    expected_hash: str = Field(pattern="^[a-f0-9]{64}$")
    data_epoch: int = Field(strict=True, ge=0)
    review: Literal["confirm"]


def conflict():
    raise ServiceError(409, "wake_lease_required")


class HandsFree:
    def __init__(self, streaming, scheduler, settings):
        self.stream = streaming
        self.scheduler = scheduler
        self.sessions = streaming.sessions
        self.settings = settings
        self.lock = threading.RLock()
        self.clock = lambda: int(time.monotonic() * 1000)
        self.leases = {}

    def check(self, db, owner, principal, scope, body):
        if not self.settings.hands_free_enabled:
            raise ServiceError(409, "hands_free_disabled")
        if not (principal.credential_id or principal.session_id):
            raise ServiceError(403, "device_session_required")
        user = self.scheduler._owner(db, owner, principal)
        if body.data_epoch != user.data_epoch:
            raise ServiceError(410, "content_epoch_changed")
        owned_scope(db, owner, scope, lock=True)

    def hold(self, owner, principal, scope, body, *, claim=None):
        with self.lock:
            now = self.clock()
            self.leases = {k: v for k, v in self.leases.items() if v[1] > now}
            key = (principal.digest, scope, body.device_id, body.lease_id, body.data_epoch)
            current = self.leases.get(owner)
            if current:
                if current[0] != key or claim is not None and current[2] not in (None, claim):
                    conflict()
                if claim is not None:
                    self.leases[owner] = (key, min(current[1], now + 7000), claim)
                ttl = current[1] - now
            elif claim is not None:
                conflict()
            else:
                ttl = 70000
                self.leases[owner] = (key, now + ttl, None)
            return WakeHold(
                lease_id=body.lease_id,
                device_id=body.device_id,
                data_epoch=body.data_epoch,
                ttl_ms=ttl,
            )

    def lease(self, owner, principal, scope, body):
        with self.sessions.begin() as db:
            self.check(db, owner, principal, scope, body)
            return self.hold(owner, principal, scope, body)

    def submit(self, owner, principal, cid, body):
        rid, scope = str(body.request_id), str(body.scope_id)
        data = body.model_dump(mode="json", exclude={"content", "transcript"})
        data["text_hash"] = content_hash(body.transcript)
        binding = fingerprint(["spoken_unreviewed", owner, cid, data])
        with self.sessions.begin() as db:
            self.check(db, owner, principal, scope, body)
            if not db.scalar(
                select(Conversation.id).where(
                    Conversation.id == cid,
                    Conversation.scope_id == scope,
                    Conversation.owner_id == owner,
                )
            ):
                raise ServiceError(404, "conversation_not_found")
            old = db.get(Chat, (owner, rid))
            if old is not None and old.spoken_input != data:
                raise ServiceError(409, "idempotency_key_reused")
            if old is None or old.status == "failed":
                self.hold(owner, principal, scope, body, claim=rid)

        def register(db, request):
            self.check(db, owner, principal, scope, body)
            self.hold(owner, principal, scope, body, claim=rid)
            if request.spoken_input != data:
                conflict()

        return self.stream.submit(
            owner,
            cid,
            rid,
            body.content,
            input_binding=binding,
            register=register,
            use_memory=False,
            use_documents=False,
            spoken_input=data,
        )

    def endorse(self, owner, principal, scope, body):
        key = str(body.operation_id)
        original = str(body.source_version_id)
        try:
            with self.sessions.begin() as db:
                self.check(db, owner, principal, scope, body)
                source = db.get(SourceVersion, original)
                if not source or source.owner_id != owner or source.scope_id != scope:
                    raise ServiceError(404, "source_version_not_found")
                if (
                    source.trust_class != "spoken_unreviewed"
                    or source.content_hash != body.expected_hash
                    or content_hash(source.content) != body.expected_hash
                ):
                    raise ServiceError(409, "spoken_source_changed")
                old = db.get(SourceVersion, key)
                if old:
                    if (
                        old.owner_id != owner
                        or old.scope_id != scope
                        or old.endorses_id != original
                        or old.content_hash != source.content_hash
                        or old.trust_class != "user_explicit"
                    ):
                        raise ServiceError(409, "source_id_reused")
                    return public_source_version(old)
                reviewed = record_source(
                    db,
                    owner=owner,
                    scope_id=scope,
                    kind="user_note",
                    source_id=key,
                    content=source.content,
                    endorses_id=original,
                )
                return public_source_version(reviewed)
        except IntegrityError:
            raise ServiceError(409, "source_conflict") from None


def spoken_router(service, current_user, errors):
    router = APIRouter(
        prefix="/v1", tags=["hands-free"], responses=errors(401, 403, 404, 409, 410, 413, 422, 503)
    )

    def who(request: Request, owner: str = Depends(current_user)):
        return owner, request.scope["ada.principal"]

    args = Annotated[tuple, Depends(who)]

    @router.post("/scopes/{scope_id}/wake-lease", response_model=WakeHold)
    def lease(scope_id: UUID, body: WakeLease, ctx: args):
        return service.lease(*ctx, str(scope_id), body)

    @router.post(
        "/conversations/{conversation_id}/hands-free", status_code=202, response_model=StreamStatus
    )
    def spoken_turn(conversation_id: UUID, body: Spoken, ctx: args):
        return service.submit(*ctx, str(conversation_id), body)

    @router.post("/scopes/{scope_id}/spoken-endorsements", response_model=SourceVersionOutput)
    def endorse(scope_id: UUID, body: Endorsement, ctx: args):
        return service.endorse(*ctx, str(scope_id), body)

    return router
