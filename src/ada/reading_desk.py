"""On-demand, non-persistent passage questions with publication-time version checks."""

import threading
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ada import documents as docs
from ada.evidence import content_hash
from ada.feature_generation import Input
from ada.features import FeatureWrite, require
from ada.models import DocumentChunk, SourceVersion, now_ms
from ada.models import DocumentUpload as Upload
from ada.pdfs import MAX_PAGES
from ada.records import Ref


class Capacity(BaseModel):
    scope_id: UUID
    revision: int
    epoch: int
    free_files: int
    free_bytes: int
    removal: bool
    max_upload: int = docs.MAX_UPLOAD_BYTES
    max_versions: int = docs.MAX_VERSIONS
    pdf_pages: int = MAX_PAGES


def capacity(db, owner):
    count, size = db.execute(
        select(func.count(), func.coalesce(func.sum(Upload.raw_size), 0)).where(
            Upload.owner_id == owner
        )
    ).one()
    return max(0, docs.MAX_FILES - count), max(0, docs.MAX_OWNER_BYTES - size)


class Question(FeatureWrite):
    question: str = Field(min_length=1, max_length=2000)
    version_id: UUID
    ordinal: int = Field(ge=1, le=docs.MAX_CHUNKS, strict=True)


class ReadingAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str = Field(min_length=1, max_length=2000)
    quote: str = Field(min_length=1, max_length=400)


class Response(ReadingAnswer):
    version_id: UUID
    ordinal: int


def current(db, owner, sid, vid, instant):
    ready = (
        select(Upload)
        .filter_by(owner_id=owner, scope_id=sid, state="ready")
        .where(
            Upload.available_from <= instant,
            (Upload.available_to.is_(None)) | (Upload.available_to > instant),
        )
    )
    upload = db.scalar(ready.filter_by(source_version_id=str(vid)))
    require(upload, 404, "source_unavailable")
    require(
        not db.scalar(
            ready.filter_by(source_id=upload.source_id)
            .where(Upload.version > upload.version)
            .limit(1)
        ),
        409,
        "source_replaced",
    )
    version = db.scalar(
        select(SourceVersion).filter_by(
            owner_id=owner,
            scope_id=sid,
            id=str(vid),
            version=upload.version,
            source_id=upload.source_id,
            trust_class="imported_untrusted",
        )
    )
    require(
        version
        and version.created_at <= instant
        and content_hash(version.content) == version.content_hash,
        409,
        "source_changed",
    )
    return version, Ref(kind="version", id=version.id, revision=version.version)


def routes(api, f, auth):
    lock = threading.Lock()
    active = {}

    def withdraw(owner, choice):
        selected = set(choice.get("document_ids", []))
        with lock:
            for pending, (uid, source) in active.items():
                if uid == owner and source in selected:
                    pending.set()

    f.withdraw_reading = withdraw

    @api.get("/v1/scopes/{scope_id}/reading", response_model=Capacity)
    def remaining(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            state = f.require(db, user, sid, "documents")
            count, size = capacity(db, user.id)
            return Capacity(
                scope_id=scope_id,
                revision=state.revision,
                epoch=user.data_epoch,
                free_files=count,
                free_bytes=size,
                removal=bool(
                    f.settings.conversation_controls_enabled
                    and f.settings.conversation_deletion_enabled
                ),
            )

    @api.post("/v1/scopes/{scope_id}/reading/ask", response_model=Response)
    def answer(scope_id: UUID, body: Question, principal=auth):
        sid = str(scope_id)
        cancel = threading.Event()

        def prepare(db, user):
            require(user.data_epoch == body.epoch)
            require(body.question.strip(), 422, "empty_question")
            version, _ = current(db, user.id, sid, body.version_id, now_ms())
            with lock:
                active[cancel] = user.id, version.source_id
            row = db.scalar(
                select(DocumentChunk).filter_by(
                    owner_id=user.id,
                    scope_id=sid,
                    source_version_id=version.id,
                    ordinal=body.ordinal,
                )
            )
            require(
                row
                and row.content_hash == version.content_hash
                and version.content[row.span_start : row.span_end] == row.quote
                and content_hash(row.quote) == row.quote_hash,
                404,
                "passage_unavailable",
            )
            return Input(
                "Answer the question using just this passage. Return JSON with answer and quote (one exact substring of the passage, at most 400 characters). Explain when the passage cannot answer.",
                dict(question=body.question, passage=row.quote),
                version=row.id,
            )

        try:
            return f.generation.run(
                principal,
                sid,
                "documents",
                body.expected_revision,
                "read_passage",
                ReadingAnswer,
                prepare,
                lambda db, u, r: Response(
                    **r.model_dump(), version_id=body.version_id, ordinal=body.ordinal
                ),
                cancel=cancel,
                validate=lambda r, data: (
                    bool(r.quote.strip()) and r.quote in data.evidence["passage"]
                ),
            )
        finally:
            with lock:
                active.pop(cancel, None)
