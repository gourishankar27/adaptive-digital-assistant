"""Reviewable records. Data never enters the ordinary prompt, transcript or retrieval store."""

import base64
import re
from datetime import datetime, timezone
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ada import history_erase as removal
from ada.errors import ServiceError
from ada.evidence import validate_text
from ada.history_models import HistoryErasure, HistoryRecord
from ada.journal_contracts import Digest
from ada.private_sources import Access, Consent, PrivateSources, SourceWrite, check_revision
from ada.proposals import fingerprint
from ada.work_contracts import WorkInput

Source = Literal["notes", "objects", "people", "journal_index", "vocabulary", "projects"]
Title = Annotated[str, Field(min_length=1, max_length=120), AfterValidator(validate_text)]
Moment = Annotated[int, Field(ge=0, le=253402300799999, strict=True)]


ObjectEvent = Literal["seen", "corrected", "found", "camera_review"]
Sample = Annotated[str, Field(min_length=4096, max_length=4096, pattern="^[A-Za-z0-9+/]+$")]


class ObjectCrop(WorkInput):
    crop_rgb: Sample


MeetingEvent = Literal["conversation", "open", "resolved"]


class ReviewedNote(SourceWrite):
    feeling: int | None = Field(None, strict=True, ge=1, le=5)
    meeting_event: MeetingEvent | None = None
    object_event: ObjectEvent | None = None
    crop_rgb: Sample | None = None
    crop_consent: Literal["retain_encrypted"] | None = None
    record_id: UUID
    source: Source
    observed_at: Moment
    title: Title
    text: str = Field(min_length=1, max_length=4000)
    aliases: list[Title] = Field(default_factory=list, max_length=12)
    subject_ids: list[UUID] = Field(default_factory=list, max_length=12)
    parent_ids: list[UUID] = Field(default_factory=list, max_length=8)
    file_revision: Digest | None = None
    review: Literal["confirm"]

    @model_validator(mode="after")
    def explicit(self):
        validate_text(self.text)
        if self.feeling is not None and (
            self.source != "notes" or self.meeting_event or self.subject_ids or self.parent_ids
        ):
            raise ValueError("A feeling rating belongs to a separate owner report")
        if self.meeting_event and (
            self.source != "notes"
            or len(self.subject_ids) != 1
            or len(self.parent_ids) != int(self.meeting_event == "resolved")
        ):
            raise ValueError("Choose one person and one open commitment to resolve")
        if self.object_event is not None and self.source != "objects":
            raise ValueError("Only for object observations")
        if self.crop_rgb is not None or self.crop_consent is not None:
            if (
                self.object_event != "camera_review"
                or not self.crop_consent
                or not self.crop_rgb
                or len(base64.b64decode(self.crop_rgb, validate=True)) != 3072
            ):
                raise ValueError("Explicit crop approval required")
        links = self.subject_ids + self.parent_ids
        if self.source == "projects":
            day = datetime.fromtimestamp(self.observed_at // 1000, timezone.utc).date().isoformat()
            if (
                links
                or self.observed_at % 86400000
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}", self.title)
                or not re.fullmatch(
                    day
                    + r" UTC / 7 days / Local(?: \+ GitHub)? / [0-9]{1,3} commits / [0-9]{1,2} pulls / [0-9]{1,2} pushes / partial",
                    self.text,
                )
            ):
                raise ValueError("Check project aggregate")
        if (
            not self.text.strip()
            or not self.title.strip()
            or self.operation_id == self.record_id
            or self.record_id in links
            or len(set(links)) != len(links)
            or self.operation_id in links
            or (
                self.source == "vocabulary"
                and (
                    links
                    or len(self.title) > 48
                    or self.title.strip() != self.title
                    or not self.title[0].isalnum()
                    or any(not (c.isalnum() or c in " '-.") for c in self.title)
                )
            )
            or (self.aliases and self.source != "people")
            or (self.source == "people" and links)
            or (self.source == "journal_index") != (self.file_revision is not None)
            or (self.source == "journal_index" and len(self.parent_ids) != 1)
        ):
            raise ValueError("Check note fields")
        return self


class Observation(WorkInput):
    feeling: int | None = None
    meeting_event: MeetingEvent | None = None
    object_event: ObjectEvent | None = None
    has_crop: bool = False
    record_id: UUID
    source: Source
    observed_at: Moment
    title: str
    text: str
    aliases: list[str]
    subject_ids: list[UUID]
    parent_ids: list[UUID]
    reviewed: Literal[True] = True
    expires_at: int | None
    uncertainty: str | None = None
    revision: int


class ObjectLookup(WorkInput):
    query: Title

    @model_validator(mode="after")
    def has_term(self):
        if not self.query.strip():
            raise ValueError("Enter an object label")
        return self


class LabelChoice(WorkInput):
    record_id: UUID
    title: str
    observed_at: int


class LastSeen(WorkInput):
    choices: list[LabelChoice] = []
    latest: Observation | None = None


class HistoryQuery(WorkInput):
    source: Source
    start: Moment = 0
    end: Moment | None = None
    query: str = Field(default="", max_length=160)
    offset: int = Field(default=0, ge=0, strict=True)


class HistoryPage(WorkInput):
    items: list[Observation]
    next_offset: int | None = None


def dependency():
    raise ServiceError(409, "history_dependency_changed")


class PrivateHistory(PrivateSources):
    def __init__(self, scheduler, settings, journal):
        super().__init__(scheduler, settings)
        self.journal = journal
        self.history = journal.history

    def available(self, source):
        return self.settings.private_history_enabled and (
            source != "journal_index" or self.journal.available("journal")
        )

    def file(self, db, user, scope, key, revision):
        if (
            not self.journal.available("journal")
            or not self.grant(db, user, scope, "journal")[2].enabled
        ):
            dependency()
        folder = self.journal.folder(user, scope)
        entry = self.journal.catalog(db, user, scope, folder)[0].get(key)
        row = db.get(HistoryRecord, (user.id, key))
        if row and self.history.read(db, user, scope, row).get("day_account"):
            dependency()
        if not entry or not entry.reviewed or entry.revision != revision:
            dependency()

    def resolve(self, db, user, scope, key, cache):
        if key in cache:
            return cache[key]
        if len(cache) >= 256:
            dependency()
        row = db.get(HistoryRecord, (user.id, key))
        if not row or row.kind != "history_note" or row.scope_id != scope or row.quarantined:
            raise ServiceError(404, "history_not_found")
        permission = db.get(HistoryRecord, (user.id, row.group_id))
        if (
            not permission
            or permission.kind != "source_grant"
            or permission.scope_id != scope
            or permission.quarantined
        ):
            dependency()
        grant = self.history.read(db, user, scope, permission)
        if not grant["enabled"] or not self.available(grant["source"]):
            dependency()
        data = self.history.read(db, user, scope, row)
        if (
            data["source"] != grant["source"]
            or data["expires_at"] is not None
            and data["expires_at"] <= self.clock()
        ):
            dependency()
        depth = 0
        for link, revision in data["links"].items():
            if data["source"] == "journal_index" and link in data["parent_ids"]:
                self.file(db, user, scope, link, revision)
            else:
                original, level = self.resolve(db, user, scope, link, cache)
                if original.revision != revision:
                    dependency()
                depth = max(depth, level + 1)
        obs = Observation(
            revision=row.revision,
            **{k: v for k, v in data.items() if k in Observation.model_fields},
        )
        cache[key] = (obs, depth)
        return cache[key]

    def save(self, owner, scope, principal, body):
        with self.locked(owner, scope, principal, body.source) as (db, user, access):
            check_revision(access, body)
            key, op = str(body.record_id), str(body.operation_id)
            if body.source == "projects":
                day = body.text.split()[0]
                stable = UUID(
                    bytes=sha256(
                        f"ada-project-v1/{scope}/{body.title.lower()}/{day}".encode()
                    ).digest()[:16]
                )
                if stable != body.record_id:
                    raise ServiceError(409, "history_operation_reused")
            if body.observed_at > self.clock():
                raise ServiceError(422, "history_future_observation")
            if (body.meeting_event or body.feeling is not None) and (
                not self.settings.life_enabled or not self.grant(db, user, scope, "life")[2].enabled
            ):
                raise ServiceError(409, "source_disabled")
            if body.crop_rgb:
                self.crop_access(principal)
            payload = body.model_dump(mode="json")
            for k in ("feeling", "meeting_event", "object_event", "crop_rgb", "crop_consent"):
                if payload[k] is None:
                    del payload[k]
            digest = fingerprint([owner, scope, payload])
            old = db.get(HistoryRecord, (owner, op))
            if old:
                if (
                    old.kind != "history_receipt"
                    or old.group_id != key
                    or old.scope_id != scope
                    or old.quarantined
                    or self.history.read(db, user, scope, old)["binding"] != digest
                ):
                    raise ServiceError(409, "history_operation_reused")
                return self.resolve(db, user, scope, key, {})[0]
            if db.get(HistoryRecord, (owner, key)):
                raise ServiceError(409, "history_operation_reused")
            if db.get(HistoryErasure, (owner, key)):
                raise ServiceError(410, "history_erased")
            links, cache = {}, {}
            for link in body.subject_ids + body.parent_ids:
                if body.source == "journal_index" and link in body.parent_ids:
                    self.file(db, user, scope, str(link), body.file_revision)
                    links[str(link)] = body.file_revision
                else:
                    ref, depth = self.resolve(db, user, scope, str(link), cache)
                    if (link in body.subject_ids and ref.source != "people") or depth >= 4:
                        dependency()
                    if (
                        body.meeting_event == "resolved"
                        and link in body.parent_ids
                        and (
                            ref.source != "notes"
                            or ref.meeting_event != "open"
                            or ref.subject_ids != body.subject_ids
                            or ref.observed_at > body.observed_at
                        )
                    ):
                        dependency()
                    links[str(link)] = ref.revision
            until = (
                self.clock() + 86400000 * access.retention_days if access.retention_days else None
            )
            data = body.model_dump(mode="json", include=set(Observation.model_fields))
            if body.crop_rgb:
                data.update(has_crop=True, crop_rgb=body.crop_rgb, crop_consent=body.crop_consent)
            data.update(
                expires_at=until,
                links=links,
                uncertainty="Last recorded place only. The object may have moved."
                if body.source == "objects"
                else None,
            )
            group = self.grant(db, user, scope, body.source)[0]
            self.history.add(db, user, scope, key, "history_note", data, group=group)
            self.history.add(db, user, scope, op, "history_receipt", {"binding": digest}, group=key)
            return self.resolve(db, user, scope, key, {})[0]

    def crop_access(self, principal):
        if not self.settings.one_shot:
            raise ServiceError(409, "source_disabled")
        if not (principal.session_id or principal.credential_id):
            raise ServiceError(403, "frame_device")

    def crop(self, owner, scope, principal, key):
        with self.locked(owner, scope, principal, "objects") as (db, user, _):
            self.crop_access(principal)
            obj, _ = self.resolve(db, user, scope, key, {})
            if obj.source != "objects" or not obj.has_crop:
                raise ServiceError(404, "history_not_found")
            data = self.history.read(db, user, scope, db.get(HistoryRecord, (user.id, key)))
            return ObjectCrop(crop_rgb=data["crop_rgb"])

    def records(self, db, user, scope, source, limit):
        group = self.grant(db, user, scope, source)[0]
        ids = list(
            db.scalars(
                select(HistoryRecord.id)
                .where(
                    HistoryRecord.owner_id == user.id,
                    HistoryRecord.scope_id == scope,
                    HistoryRecord.kind == "history_note",
                    HistoryRecord.group_id == group,
                    HistoryRecord.quarantined.is_(False),
                )
                .limit(limit + 1)
            )
        )
        if len(ids) > limit:
            raise ServiceError(409, "object_limit" if source == "objects" else "history_limit")
        for key in ids:
            try:
                item, _ = self.resolve(db, user, scope, key, {})
            except ServiceError as error:
                if error.code in (
                    "history_dependency_changed",
                    "history_not_found",
                    "history_erased",
                ):
                    continue
                raise
            if item.source == source and item.observed_at <= self.clock():
                yield item

    def find(self, owner, scope, principal, body):
        with self.locked(owner, scope, principal, "objects") as (db, user, _):
            recent = {}
            for item in self.records(db, user, scope, "objects", 512):
                title = " ".join(item.title.casefold().split())
                if " ".join(body.query.casefold().split()) not in title:
                    continue
                if title not in recent or item.observed_at > recent[title][0].observed_at:
                    recent[title] = [item]
                elif item.observed_at == recent[title][0].observed_at:
                    recent[title].append(item)
            matching = sorted(
                (x for values in recent.values() for x in values),
                key=lambda x: (-x.observed_at, x.record_id),
            )
            if len(matching) == 1:
                return LastSeen(latest=matching[0])
            return LastSeen(
                choices=[
                    LabelChoice(record_id=x.record_id, title=x.title, observed_at=x.observed_at)
                    for x in matching
                ]
            )

    def search(self, owner, scope, principal, body):
        with self.locked(owner, scope, principal, body.source) as (db, user, access):
            group = self.grant(db, user, scope, body.source)[0]
            ids = list(
                db.scalars(
                    select(HistoryRecord.id)
                    .where(
                        HistoryRecord.owner_id == owner,
                        HistoryRecord.scope_id == scope,
                        HistoryRecord.kind == "history_note",
                        HistoryRecord.group_id == group,
                        HistoryRecord.quarantined.is_(False),
                    )
                    .order_by(HistoryRecord.created_at.desc(), HistoryRecord.id.desc())
                    .limit(65)
                    .offset(body.offset)
                )
            )
            items = []
            for key in ids[:64]:
                try:
                    record, _ = self.resolve(db, user, scope, key, {})
                except ServiceError as error:
                    if error.code not in (
                        "history_dependency_changed",
                        "history_not_found",
                        "history_erased",
                    ):
                        raise
                    continue
                if record.observed_at < body.start or record.observed_at > (
                    body.end if body.end is not None else self.clock()
                ):
                    continue
                if (
                    body.query.casefold()
                    in " ".join([record.title, record.text, *record.aliases]).casefold()
                ):
                    items.append(record)
            items.sort(key=lambda note: note.observed_at, reverse=True)
            return HistoryPage(items=items, next_offset=body.offset + 64 if len(ids) > 64 else None)


def history_router(service, current_user, errors):
    router = APIRouter(
        tags=["private-history"],
        prefix="/v1/scopes/{scope_id}/history",
        responses=errors(401, 404, 409, 410, 413, 422, 503),
    )

    def context(scope_id: UUID, request: Request, owner: str = Depends(current_user)):
        def invoke(method, *args):
            try:
                return method(owner, str(scope_id), request.scope["ada.principal"], *args)
            except (SQLAlchemyError, OSError):
                raise ServiceError(503, "history_unavailable") from None

        return invoke

    run = Annotated[object, Depends(context)]

    @router.get("/sources/{source}", response_model=Access)
    def history_access(source: Source, call: run):
        return call(service.access, source)

    @router.put("/sources/{source}", response_model=Access)
    def history_consent(source: Source, body: Consent, call: run):
        return call(service.access, source, body)

    @router.post("/notes", response_model=Observation)
    def save_note(body: ReviewedNote, call: run):
        return call(service.save, body)

    @router.post("/objects/find", response_model=LastSeen)
    def find_object(body: ObjectLookup, call: run):
        return call(service.find, body)

    @router.get("/objects/{record_id}/crop", response_model=ObjectCrop)
    def object_crop(record_id: UUID, call: run):
        return call(service.crop, str(record_id))

    @router.post("/search", response_model=HistoryPage)
    def search_history(body: HistoryQuery, call: run):
        return call(service.search, body)

    @router.post("/erase-preview", response_model=removal.ErasePlan)
    def preview_history_erase(body: removal.EraseRequest, call: run):
        return call(lambda *args: removal.preview(service, *args), body)

    @router.post("/erase", response_model=removal.Cleanup)
    def confirm_history_erase(body: removal.EraseTap, call: run):
        return call(lambda *args: removal.erase(service, *args), body)

    @router.get("/cleanup", response_model=list[removal.Cleanup])
    def pending_history_cleanup(call: run):
        return call(lambda *args: removal.pending(service, *args))

    @router.post("/cleanup/{operation_id}", response_model=removal.Cleanup)
    def retry_history_cleanup(operation_id: UUID, call: run):
        return call(lambda *args: removal.cleanup(service, *args), str(operation_id))

    return router


def vocabulary(service, owner, scope, principal):
    """No automatic names from any other source, even if related notes are enabled."""
    try:
        page = service.search(owner, scope, principal, HistoryQuery(source="vocabulary"))
    except ServiceError as error:
        if error.code == "source_disabled":
            return []
        raise
    return list(dict.fromkeys(x.title for x in page.items))[:32]
