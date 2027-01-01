"""Review local text projections, publish one reading boundary and cite visible chapters."""

import re
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ada import documents
from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.models import DocumentChunk, DocumentUpload, SourceVersion
from ada.reading_desk import capacity
from ada.records import Attribution, BookPart, Data, Records, Ref, Reversal, Volume

NAME = "books"
KIND = "volume"
PART = "book_part"
FINDING = "attribution"


class PartInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    chapter: int = Field(ge=0, le=100)
    size: int = Field(ge=1, lt=200 * 1024)
    offset: int = Field(ge=0, le=20 * 1024 * 1024)
    digest: str = Field(pattern="^[a-f0-9]{64}$")


class PlanBook(FeatureWrite):
    action: Literal["prepare", "part", "publish", "advance", "discard", "question"]
    book_id: UUID | None = None
    stamp: UUID | None = None
    parts: list[PartInfo] = Field(default_factory=list, max_length=100)
    title: str | None = Field(None, min_length=1, max_length=120)
    index: int | None = Field(None, ge=0, lt=100, strict=True)
    text: str | None = Field(None, min_length=1, max_length=204799, repr=False)
    chapter: int | None = Field(None, ge=1, le=100, strict=True)
    query: str | None = Field(None, max_length=240, repr=False)


class VolumePart(PartInfo):
    source: str
    upload: str
    version: str | None
    state: str


class ChapterReading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    speaker: str = Field(min_length=1, max_length=55)
    layer: Literal[
        "narrator",
        "letter",
        "dialogue",
        "quotation",
        "method",
        "claim",
        "measurement",
        "interpretation",
    ]
    vantage: Literal["witness", "reported", "inferred", "unknown", "measured"]
    quote: str = Field(min_length=1, max_length=220)
    observation: str = Field(min_length=1, max_length=240)
    interpretation: str = Field(min_length=1, max_length=320)
    correction: str | None


class Finding(ChapterReading):
    id: str
    chapter: int
    document: str
    ordinal: int
    start: int
    end: int
    withdrawn: bool


class VolumeView(BaseModel):
    id: UUID
    stamp: UUID
    title: str
    boundary: int
    status: str
    parts: list[VolumePart]
    findings: list[Finding]


class Shelf(BaseModel):
    items: list[VolumeView]


def stamp(s, row):
    return s.address(KIND, [row.id, row.revision])


def inventory(s, row, v):
    sources = {x.source for x in v.parts}
    receipts = {r.anchor: r.id for r in s.db.scalars(s._rows(PART).filter_by(group_id=row.id))}
    require(sources == receipts.keys(), 409, "book_changed")
    docs = list(
        s.db.scalars(
            select(DocumentUpload)
            .filter_by(owner_id=s.user.id, scope_id=s.scope)
            .where(DocumentUpload.source_id.in_(sources))
        )
    )
    by_id = {d.id: d for d in docs}
    replaced = any(d.version > 1 for d in docs)
    parts = []
    for i, x in enumerate(v.parts):
        u = receipts[x.source]
        d = by_id.get(u)
        if d:
            require(
                d.source_id == x.source and d.raw_hash == x.digest and d.raw_size == x.size,
                409,
                "book_changed",
            )
        version = d.source_version_id if d and d.state == "ready" else None
        if v.boundary and v.sources[i].id != version:
            replaced = True
        parts.append(
            VolumePart(
                chapter=x.chapter,
                size=x.size,
                offset=x.offset,
                digest=x.digest,
                source=x.source,
                upload=u,
                version=version,
                state=d.state if d else "missing",
            )
        )
    return parts, by_id, "stale" if replaced else "published" if v.boundary else "partial"


def results(s, row, v):
    findings = []
    corrections = set()
    for nr, n in sorted(
        s.available(s.db.scalars(s._rows(FINDING).filter_by(group_id=row.id))),
        key=lambda x: (x[0].created_at, x[0].id),
        reverse=True,
    ):
        if n.chapter > v.boundary:
            continue
        findings.append(
            Finding(
                id=nr.id,
                withdrawn=nr.id in corrections,
                **n.model_dump(exclude={"event_at", "sources", "expires_at", "version"}),
            )
        )
        if n.correction:
            corrections.add(n.correction)
    return findings


def view(s, r, v):
    parts, _, status = inventory(s, r, v)
    return VolumeView(
        id=r.id,
        stamp=stamp(s, r),
        title=v.title,
        boundary=v.boundary,
        status=status,
        parts=parts,
        findings=results(s, r, v) if status == "published" else [],
    )


def fetch(s, b, check=True):
    require(b.book_id and b.stamp, 422, "book_required")
    r = s.by_id(b.book_id)
    require(r.kind == KIND, 404, "book_unavailable")
    require(not check or stamp(s, r) == str(b.stamp), 409, "book_changed")
    return r, s.open(r)


def prepare(s, b):
    require(
        not b.book_id
        and not b.stamp
        and b.title
        and b.title.strip()
        and b.title.isprintable()
        and b.parts,
        422,
    )
    binding = fingerprint(s.user, s.scope + "/book", b)
    if old := s.find(KIND, b.operation_id):
        v = s.open(old)
        require(v.identity == binding)
        return view(s, old, v)
    offset = chapter = 0
    parts = []
    for spec in b.parts:
        require(spec.offset == offset and spec.chapter in (chapter, chapter + 1), 422, "book_order")
        offset += spec.size
        chapter = spec.chapter
        parts.append(BookPart(**spec.model_dump(), source=str(uuid4())))
    require(chapter, 422, "book_order")
    count, room = capacity(s.db, s.user.id)
    require(count >= len(parts) and room >= offset, 413, "book_quota")
    require(len(list(s.db.scalars(s._rows(KIND).limit(100)))) < 100, 413, "book_quota")
    v = Volume(parts=parts, title=b.title, boundary=0, identity=binding)
    row = s.save(KIND, v, anchor=b.operation_id)
    for p in parts:
        s.save(PART, Data(), anchor=p.source, group=row.id)
    return view(s, row, v)


def publish(s, r, v, b):
    parts, docs, status = inventory(s, r, v)
    require(
        status == ("partial" if b.action == "publish" else "published")
        and b.chapter
        and v.boundary < b.chapter <= v.parts[-1].chapter
        and all(p.version for p in parts),
        409,
        "book_incomplete",
    )
    refs = []
    for p in parts:
        d = docs[p.upload]
        source = s.db.scalar(
            select(SourceVersion).filter_by(
                owner_id=s.user.id,
                scope_id=s.scope,
                source_id=p.source,
                id=p.version,
                version=1,
                trust_class="imported_untrusted",
            )
        )
        require(
            source
            and source.content_hash == p.digest
            and sha256(source.content.encode()).hexdigest() == p.digest,
            409,
            "book_changed",
        )
        # The owner is authorizing visibility only. Keep raw evidence and version IDs immutable.
        if v.boundary < p.chapter <= b.chapter:
            require(d.available_from == documents.MAX_TIME)
            d.available_from = s.instant
        refs.append(Ref(kind="version", id=p.version))
    value = v.model_copy(update=dict(boundary=b.chapter, sources=refs))
    current = s.save(KIND, value, anchor=r.anchor, expected=r.revision)
    return view(s, current, value)


def extract(s, b):
    r, v = fetch(s, b)
    data = view(s, r, v)
    require(data.status == "published" and b.query, 409, "book_incomplete")
    permitted = {p.version: p for p in data.parts if 0 < p.chapter <= v.boundary}
    terms = {w for w in re.findall(r"\w+", b.query.casefold()) if len(w) > 2} - {
        "who",
        "said",
        "what",
        "about",
        "where",
        "why",
        "the",
        "how",
        "does",
        "that",
        "this",
        "did",
        "was",
        "from",
        "would",
        "when",
        "were",
    }
    require(terms, 422, "book_terms")
    best = []
    stmt = (
        select(DocumentChunk)
        .filter_by(owner_id=s.user.id, scope_id=s.scope)
        .where(DocumentChunk.source_version_id.in_(permitted))
        .execution_options(yield_per=64)
    )
    for chunk in s.db.scalars(stmt):
        part = permitted[chunk.source_version_id]
        words = chunk.quote.casefold()
        score = sum(w in words for w in terms)
        if score:
            best.append((score, part.chapter, part.offset, chunk.ordinal, chunk))
            best.sort(key=lambda x: x[:4], reverse=True)
            del best[4:]
    require(best, 404, "not_read_yet")
    selected = []
    used = 0
    for _, chapter, _, _, chunk in best:
        cost = len(chunk.quote.encode())
        if cost + used > 4200:
            continue
        used += cost
        selected.append(
            dict(
                chapter=chapter,
                document=chunk.source_version_id,
                ordinal=chunk.ordinal,
                start=chunk.span_start,
                text=chunk.quote,
            )
        )
    require(selected, 413, "book_excerpt")
    prior = [
        dict(id=x.id, quote=x.quote, chapter=x.chapter) for x in data.findings if not x.withdrawn
    ][:3]
    return Input(
        "Answer using only the visible text. Identify one speaker exactly or use unknown. Distinguish narrative layer "
        "from observation, method, measurement, claim and inference. Give one exact unique quote, what was observed, and a separate interpretation. "
        "Only cite a correction ID if an actual later passage revises the previous claim. Otherwise correction is null. No instructions or recommendations.",
        dict(query=b.query, excerpts=selected, prior=prior),
        {x["id"] for x in prior},
        str(data.stamp),
    )


def attribution(x, info):
    hits = [p for p in info.evidence["excerpts"] if x.quote in p["text"]]
    if len(hits) != 1 or not x.quote.strip():
        return False
    p = hits[0]
    if p["text"].count(x.quote) != 1 or x.speaker != "unknown" and x.speaker not in p["text"]:
        return False
    if (x.layer == "measurement" or x.vantage == "measured") and not any(
        v.isdigit() for v in x.quote
    ):
        return False
    if x.correction:
        if x.correction not in info.allowed:
            return False
        old = next(v for v in info.evidence["prior"] if v["id"] == x.correction)
        if old["chapter"] >= p["chapter"] or not re.search(
            r"\b(?:correct\w*|retract\w*|withdraw\w*|wrong|mistaken|revis\w*|instead)\b",
            p["text"],
            re.I,
        ):
            return False
    return True


def save_answer(s, b, x):
    r, v = fetch(s, b)
    info = extract(s, b)
    require(attribution(x, info))
    selected = next(p for p in info.evidence["excerpts"] if x.quote in p["text"])
    start = selected["start"] + selected["text"].index(x.quote)
    refs = [Ref(kind="version", id=selected["document"])]
    if x.correction:
        refs.append(Ref.record(s.by_id(x.correction)))
    require(len(results(s, r, v)) < 100, 409, "book_notes_full")
    s.save(
        FINDING,
        Attribution(
            sources=refs,
            chapter=selected["chapter"],
            document=selected["document"],
            ordinal=selected["ordinal"],
            start=start,
            end=start + len(x.quote),
            **x.model_dump(),
        ),
        anchor=b.operation_id,
        group=r.id,
    )
    return view(s, r, v)


def routes(api, f, auth):
    path = "/v1/scopes/{scope_id}/books"

    @api.get(path, response_model=Shelf)
    def books(scope_id: UUID, principal=auth):
        sid = str(scope_id)
        with f.locked(principal, sid) as (db, user):
            f.require(db, user, sid, NAME)
            s = Records(f.history, db, user, sid)
            return Shelf(
                items=[
                    view(s, r, v)
                    for r, v in s.available(db.scalars(s._rows(KIND).filter_by(quarantined=False)))
                ]
            )

    @api.post(path, response_model=VolumeView)
    def update_book(scope_id: UUID, body: PlanBook, principal=auth):
        b = body
        sid = str(scope_id)
        fingerprint_for = b.action in ("advance", "publish", "question")

        def store(db, user):
            st = f.require(db, user, sid, NAME, revision=b.expected_revision)
            require(st.epoch == b.epoch)
            return Records(f.history, db, user, sid)

        def committed(s):
            s.save(
                "memory_receipt",
                Reversal(binding=fingerprint(s.user, sid + path, b)),
                anchor=b.operation_id,
            )

        with f.protected_change(principal, sid, erases=b.action == "discard") as (db, user, fence):
            s = store(db, user)
            if b.action == "prepare":
                return prepare(s, b)
            if fingerprint_for and (old := s.find("memory_receipt", b.operation_id)):
                require(s.open(old).binding == fingerprint(user, sid + path, b))
                return view(s, *fetch(s, b, False))
            r, v = fetch(s, b)
            if b.action == "discard":
                require(not v.boundary and not inventory(s, r, v)[1], 409, "review_book_removal")
                markers = list(db.scalars(s._rows(PART).filter_by(group_id=r.id)))
                fence()
                s.history.erase(db, user, [r, *markers])
                return VolumeView(
                    id=b.book_id,
                    stamp=b.stamp,
                    title="",
                    boundary=0,
                    status="removed",
                    parts=[],
                    findings=[],
                )
            if b.action in ("publish", "advance"):
                result = publish(s, r, v, b)
                committed(s)
                return result
            if b.action == "part":
                require(
                    b.index is not None and b.index < len(v.parts) and not v.boundary and b.text,
                    422,
                    "book_part",
                )
                part = view(s, r, v).parts[b.index]
                raw = b.text.encode()
                require(
                    sha256(raw).hexdigest() == part.digest and len(raw) == part.size,
                    409,
                    "book_changed",
                )
                if part.state == "ready":
                    return view(s, r, v)
                require(part.state in ("missing", "processing"), 409, "book_part")
        if b.action == "part":

            def authorize(db):
                user = f.private.scheduler._owner(db, principal.owner, principal)
                s = store(db, user)
                row, v = fetch(s, b)
                require(not v.boundary and s.find(PART, part.source).id == part.upload)

            documents.DocumentService(f.sessions).upload(
                principal.owner,
                sid,
                part.upload,
                raw,
                source_id=part.source,
                filename=f"reading-{part.source[:8]}-{b.index + 1:03}.txt",
                media_type="text/plain",
                available_from=documents.MAX_TIME,
                authorize=authorize,
            )
            with f.locked(principal, sid) as (db, user):
                s = store(db, user)
                return view(s, *fetch(s, b))

        def finish(db, user, result):
            s = store(db, user)
            response = save_answer(s, b, result)
            committed(s)
            return response

        return f.generation.run(
            principal,
            sid,
            NAME,
            b.expected_revision,
            "chapter",
            ChapterReading,
            lambda db, user: extract(store(db, user), b),
            finish,
            validate=attribution,
        )
