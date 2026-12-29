"""Explicit, private sessions. Acoustic similarity never authorizes a disclosure."""

import hmac
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ada.errors import ServiceError
from ada.history_models import HistoryRecord
from ada.private_sources import Access, Consent, PrivateSources, SourceWrite, check_revision
from ada.proposals import fingerprint
from ada.work_contracts import WorkInput

Channel = Literal["speaker", "energy", "tone", "clips"]


class Reviewed(SourceWrite):
    review: Literal["confirm"]
    record_id: UUID | None = None
    revision: int = Field(default=0, ge=0, strict=True)


class Comparison(Reviewed):
    action: Literal["enroll", "compare", "erase"]
    model: Literal["bands-v1"] = "bands-v1"
    route: Literal["builtin", "wired", "bluetooth"] | None = None
    sample: list[Annotated[int, Field(strict=True, ge=0, le=1000)]] | None = Field(
        None, min_length=16, max_length=16, repr=False
    )
    elapsed_ms: int = Field(default=0, ge=0, le=4000, strict=True)
    clean: StrictBool = False
    foreground: StrictBool
    unlocked: StrictBool
    private: StrictBool = False
    live: StrictBool = False
    os_checked: StrictBool


class ComparisonView(WorkInput):
    record_id: UUID | None = None
    revision: int = 0
    samples: int = 0
    sessions: int = 0
    similar: bool | None = None
    replay_risk: Literal[True] = True
    private_audio: Literal[False] = False
    reset_required: bool = False


def invalid():
    raise ServiceError(422, "personal_invalid")


def changed():
    raise ServiceError(409, "personal_changed")


def view(row, data, similar=None):
    if not row:
        return ComparisonView()
    return ComparisonView(
        record_id=row.id,
        revision=row.revision,
        samples=len(data["bands"]),
        sessions=len(set(data["sessions"])),
        similar=similar,
        reset_required=row.quarantined,
    )


def matches(samples, current):
    if current in samples:
        return False
    return (
        sum(
            sum(abs(x - y) for x, y in zip(sample, current, strict=True)) <= 180
            for sample in samples
        )
        * 3
        >= len(samples) * 2
    )


class Personal(PrivateSources):
    serialize_sqlite = True
    version = "ada-personal-v1"
    warning = "Explicit measurements only. Encrypted on this server. Turning off preserves records until separately erased."

    def available(self, source):
        if source == "clips":
            return self.settings.future_clips and bool(self.settings.speech_ingress_key)
        if source == "energy":
            return self.settings.energy_checkins
        if source == "tone":
            return self.settings.voice_mood and bool(self.settings.speech_ingress_key)
        return (
            source == "speaker"
            and self.settings.speaker_check
            and bool(self.settings.speech_ingress_key)
        )

    def active(self):
        return any(self.available(s) for s in ("speaker", "energy", "tone", "clips"))

    def access(self, owner, scope, p, source, body=None):
        if body and body.retention_days is not None:
            invalid()
        return super().access(owner, scope, p, source, body)

    def receipt(self, db, user, scope, body, source, group):
        if db.get(HistoryRecord, (user.id, str(body.operation_id))):
            raise ServiceError(409, "history_operation_reused")
        self.history.add(
            db,
            user,
            scope,
            body.operation_id,
            "personal_receipt",
            {"binding": fingerprint([source, scope, body.model_dump(mode="json")])},
            group=group,
        )

    def speaker(self, owner, scope, p, body=None):
        with self.locked(owner, scope, p, "speaker") as (db, user, a):
            row = db.scalar(
                select(HistoryRecord).filter_by(
                    owner_id=user.id, anchor=scope, kind="speaker_template"
                )
            )
            data = self.history.read(db, user, scope, row) if row else {"bands": [], "sessions": []}
            if body is None:
                return view(row, data)
            check_revision(a, body)
            if not (body.os_checked and body.foreground and body.unlocked):
                invalid()
            if (row.id if row else None) != (
                str(body.record_id) if body.record_id else None
            ) or body.revision != (row.revision if row else 0):
                changed()
            if body.action == "erase":
                if body.sample is not None or not row:
                    invalid()
                self.receipt(db, user, scope, body, "speaker", row.id)
                self.remove(db, user, [row])
                return view(None, {})
            if not (
                body.route
                and body.live
                and body.private
                and body.clean
                and 1600 <= body.elapsed_ms <= 3000
                and body.sample
                and 990 <= sum(body.sample) <= 1010
            ):
                invalid()
            if row and (
                row.quarantined or data["route"] != body.route or data["model"] != body.model
            ):
                changed()
            samples = data["bands"]
            if body.action == "compare":
                if len(samples) < 3 or len(set(data["sessions"])) < 2:
                    changed()
                return view(row, data, matches(samples, body.sample))
            if len(samples) >= 8 or body.sample in samples:
                changed()
            rid = row.id if row else str(uuid4())
            self.receipt(db, user, scope, body, "speaker", rid)
            data.update(route=body.route, model=body.model)
            samples.append(body.sample)
            data["sessions"].append(fingerprint([rid, p.session_id or p.credential_id]))
            if row:
                self.history.replace(db, user, scope, row, data)
            else:
                row = self.history.add(db, user, scope, rid, "speaker_template", data, anchor=scope)
            return view(row, data)

    def remove(self, db, user, rows):
        # Tombstone receipts too. A restored backup cannot reintroduce a sample binding.
        related = list(
            db.scalars(
                select(HistoryRecord).where(
                    HistoryRecord.owner_id == user.id,
                    HistoryRecord.kind == "personal_receipt",
                    HistoryRecord.group_id.in_([r.id for r in rows]),
                )
            )
        )
        self.history.erase(db, user, [*rows, *related])


def personal_router(service, current_user, errors):
    router = APIRouter(
        tags=["personal"],
        prefix="/v1/scopes/{scope_id}",
        responses=errors(401, 403, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        p = request.scope["ada.principal"]

        def invoke(method, *args):
            try:
                return method(owner, str(scope_id), p, *args)
            except (SQLAlchemyError, OSError):
                raise ServiceError(503, "history_unavailable") from None

        return invoke

    run = Annotated[object, Depends(context)]

    def speech(request: Request, call: run):
        key = service.settings.speech_ingress_key
        header = request.headers.getlist("x-ada-speech-ingress")
        p = request.scope["ada.principal"]
        if not (
            key
            and len(header) == 1
            and hmac.compare_digest(key.encode(), header[0].encode())
            and (p.session_id or p.credential_id)
            and "authorization" in request.headers
        ):
            raise ServiceError(403, "speech_transport")
        return call

    secure = Annotated[object, Depends(speech)]

    @router.get("/personal/{source}/access", response_model=Access)
    def personal_access(source: Channel, call: run):
        return call(service.access, source)

    @router.put("/personal/{source}/access", response_model=Access)
    def personal_consent(source: Channel, body: Consent, call: run):
        return call(service.access, source, body)

    @router.get("/personal/speaker", response_model=ComparisonView)
    def speaker_status(call: run):
        return call(service.speaker)

    @router.post("/speech/personal/speaker", response_model=ComparisonView)
    def speaker_check(body: Comparison, call: secure):
        return call(service.speaker, body)

    from ada.energy import EnergyInput, EnergyPage, check_in

    @router.get("/personal/energy/{source}", response_model=EnergyPage)
    def energy_page(source: Literal["energy", "tone"], call: run):
        return call(check_in, service, source)

    @router.post("/personal/energy", response_model=EnergyPage)
    def energy_report(body: EnergyInput, call: run):
        return call(check_in, service, "energy", body)

    @router.post("/speech/personal/tone", response_model=EnergyPage)
    def tone_sample(body: EnergyInput, call: secure):
        return call(check_in, service, "tone", body)

    from ada.clips import ClipAction, ClipPage, clips

    @router.get("/personal/clips", response_model=ClipPage)
    def clip_listing(call: run):
        return call(clips, service)

    @router.post("/speech/personal/clips", response_model=ClipPage)
    def private_clip(body: ClipAction, call: secure):
        return call(clips, service, body)

    return router
