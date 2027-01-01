"""Extend the existing frozen, authenticated removal review to spaces and imports."""

from hashlib import sha256

from sqlalchemy import select

from ada.chat_library import require
from ada.chat_models import ChatEntry, ChatRemoval
from ada.history_models import HistoryRecord
from ada.models import Conversation, DocumentUpload, Scope


def member(db, owner, source):
    from ada.chat_library import available

    if not available(db, False):
        return None
    return db.scalar(
        select(HistoryRecord).filter_by(owner_id=owner, kind="book_part", anchor=source)
    )


def book_group(db, owner, source):
    part = member(db, owner, source) if source else None
    if part is None:
        return []
    return list(
        db.scalars(
            select(HistoryRecord).filter_by(
                owner_id=owner, scope_id=part.scope_id, kind="book_part", group_id=part.group_id
            )
        )
    )


def book_removal(db, user, choice):
    group = book_group(db, user.id, choice.get("document_id"))
    if not group:
        return []
    manifest = db.get(HistoryRecord, (user.id, group[0].group_id))
    require(
        manifest and manifest.kind == "volume" and manifest.scope_id == group[0].scope_id,
        409,
        "book_changed",
    )
    return [manifest, *group]


def targets(db, owner, sid, document):
    """Compute membership server-side. Never trust a client-supplied list of children."""
    conversations = set()
    if sid:
        require(
            db.scalar(select(Scope.id).filter_by(owner_id=owner, id=sid)), 404, "scope_not_found"
        )
        for model in (Conversation, ChatEntry):
            conversations.update(
                db.scalars(select(model.id).filter_by(owner_id=owner, scope_id=sid))
            )
    query = select(DocumentUpload.source_id, DocumentUpload.id).filter_by(owner_id=owner)
    group = book_group(db, owner, document)
    members = {x.anchor for x in group} or {document}
    query = (
        query.filter_by(scope_id=sid) if sid else query.where(DocumentUpload.source_id.in_(members))
    )
    uploads = list(db.execute(query))
    require(sid or uploads, 404, "document_not_found")
    require(len(conversations) + len(uploads) <= 500, 422, "select_1_to_500")
    return dict(
        ids=sorted(conversations),
        space_id=sid,
        document_id=document,
        document_ids=sorted({r.source_id for r in uploads}),
        upload_ids=sorted(r.id for r in uploads),
    )


def check_import(db, owner, source_id, upload_id):
    # Replay protection also applies to clients that do not know about the library.
    from ada.chat_library import available

    if available(db, False):
        for choice in db.scalars(select(ChatRemoval.decisions).filter_by(owner_id=owner)):
            require(
                source_id not in choice.get("document_ids", ())
                and upload_id not in choice.get("upload_ids", ()),
                410,
                "private_content_deleted",
            )


def review_assets(db, owner, choice, rows, tables, picked, protected, blockers, refs):
    """Remove all versions together. A dependency outside the review always blocks."""
    sid = choice["space_id"]
    current = targets(db, owner, sid, choice["document_id"])
    require(all(choice.get(k) == v for k, v in current.items()), 409, "review_changed")
    documents = set(choice["document_ids"])

    def read(name, condition):
        table = tables[name]
        return [
            dict(r)
            for r in db.execute(
                select(table)
                .where(table.c.owner_id == owner, condition)
                .order_by(*table.primary_key.columns)
            ).mappings()
        ]

    scope = None
    if sid:
        from ada.records import POLICIES

        scope = next(r for r in rows["scopes"] if r["id"] == sid)
        picked["scopes"] = [scope]
        remaining = db.scalars(
            select(tables["history_records"].c.id).where(
                tables["history_records"].c.owner_id == owner,
                tables["history_records"].c.scope_id == sid,
                tables["history_records"].c.kind.not_in(POLICIES),
            )
        )
        if set(remaining) - {row.id for row in protected}:
            blockers.add("linked_history_records")
        if choice["keep"]:
            blockers.add("retained_memory_needs_space")

    uploads = read("document_uploads", tables["document_uploads"].c.source_id.in_(documents))
    if any(r["state"] == "processing" for r in uploads):
        blockers.add("active_import")
    for r in uploads:
        # The preview fingerprint binds exact bytes without copying them into the ledger.
        r["raw_bytes"] = sha256(r["raw_bytes"]).hexdigest()
    picked["document_uploads"] = uploads
    chunks = read("document_chunks", tables["document_chunks"].c.source_id.in_(documents))
    picked["document_chunks"] = chunks
    chunk_ids = {r["id"] for r in chunks}
    picked["document_search"] = read(
        "document_search", tables["document_search"].c.chunk_id.in_(chunk_ids)
    )
    versions = [r for r in rows["source_versions"] if r["source_id"] in documents]
    picked["source_versions"].extend(versions)
    picked["sources"].extend(r for r in rows["sources"] if r["id"] in documents)
    links = documents | chunk_ids | {r["id"] for r in versions} | set(choice["upload_ids"])
    if sid:
        links.add(sid)
    for name in ("chat_operations", "embedding_entries"):
        picked[name].extend(
            r for r in rows[name] if r not in picked[name] and links.intersection(refs(r))
        )
    for name, records in rows.items():
        if name == "scopes":
            continue
        marked = {id(r) for r in picked.get(name, ())}
        if any(id(r) not in marked and links.intersection(refs(r)) for r in records):
            blockers.add("linked_" + name)
    return dict(
        space={k: scope[k] for k in ("id", "name", "kind")} if scope else None,
        document_versions=[
            {k: r[k] for k in ("source_id", "filename", "version")} for r in uploads
        ],
    )
