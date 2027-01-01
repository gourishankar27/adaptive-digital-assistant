"""Reviewed deletion of real producers only. No chat, provider or export erasure by name."""

import hmac
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select

from ada import journal_files as files
from ada.errors import ServiceError
from ada.history import canonical
from ada.history_models import HistoryErasure
from ada.history_models import HistoryRecord as Record
from ada.journal_contracts import Digest
from ada.private_sources import current_sequence
from ada.work_contracts import WorkInput


class EraseRequest(WorkInput):
    operation_id: UUID
    source: Literal[
        "notes", "people", "journal_index", "objects", "vocabulary", "projects", "reports", "trials"
    ]
    target: Literal["person", "record", "expired", "source"]
    target_id: UUID | None = None
    expected_epoch: int = Field(ge=0, strict=True)
    expected_sequence: int = Field(ge=0, strict=True)
    include: list[UUID] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def check(self):
        if (
            (self.target in ("person", "record")) != (self.target_id is not None)
            or self.target == "person"
            and self.source != "people"
            or len(self.include) != len(set(self.include))
        ):
            raise ValueError("Invalid erase selection")
        return self


class Match(WorkInput):
    id: UUID
    source: str
    title: str
    explicit: bool


class ErasePlan(WorkInput):
    operation_id: UUID
    issued_at: int
    preview_hash: Digest
    affected: int
    aliases: list[str]
    matches: list[Match]
    ambiguous: list[Match]
    files: list[str]
    review_required: list[UUID]
    exclusions: list[str]


class EraseTap(WorkInput):
    change: EraseRequest
    issued_at: int = Field(ge=0, strict=True)
    preview_hash: Digest
    review: Literal["confirm"]


class Cleanup(WorkInput):
    operation_id: UUID
    sequence: int
    state: Literal["pending", "completed"]
    pending_files: int


def changed():
    raise ServiceError(409, "history_review_changed")


def rows(db, user, scope):
    return list(
        db.scalars(
            select(Record)
            .where(
                Record.owner_id == user.id,
                Record.scope_id == scope,
                Record.kind.in_(
                    (
                        "history_note",
                        "trial_record",
                        "history_receipt",
                        "journal_file",
                        "journal_op",
                        "source_grant",
                    )
                ),
            )
            .order_by(Record.id)
            .with_for_update()
        )
    )


def closure(notes, keys):
    result = set(keys)
    while True:
        more = {key for key, r in notes.items() if result.intersection(r["links"])}
        if not more - result:
            return result
        result.update(more)


def inventory(service, db, user, scope, body, issued):
    if user.data_epoch != body.expected_epoch:
        raise ServiceError(410, "history_erased")
    if current_sequence(db, user) != body.expected_sequence:
        changed()
    if db.get(HistoryErasure, (user.id, str(body.operation_id))):
        raise ServiceError(410, "history_erased")
    if db.get(Record, (user.id, str(body.operation_id))):
        raise ServiceError(409, "history_operation_reused")
    ordered = rows(db, user, scope)
    catalog = {r.id: r for r in ordered}
    notes = {
        r.id: service.history.read(db, user, scope, r)
        for r in ordered
        if r.kind in ("history_note", "trial_record")
    }
    grants = {
        r.id: service.history.read(db, user, scope, r)["enabled"] and not r.quarantined
        for r in ordered
        if r.kind == "source_grant"
    }
    key = str(body.target_id)
    select_source = {k for k, v in notes.items() if v["source"] == body.source}
    if body.target_id:
        if key not in select_source:
            raise ServiceError(404, "history_not_found")
        selected = {key}
    elif body.target == "expired":
        selected = {
            k
            for k in select_source
            if notes[k]["expires_at"] is not None and notes[k]["expires_at"] <= service.clock()
        }
    else:
        selected = select_source
    if not selected:
        raise ServiceError(404, "history_not_found")

    def visible(i):
        expires = notes[i]["expires_at"]
        return (
            not catalog[i].quarantined
            and grants.get(catalog[i].group_id, False)
            and (expires is None or expires > service.clock())
        )

    def match(i, explicit):
        r = notes[i]
        return Match(
            id=i,
            source=r["source"],
            title=r["title"] if visible(i) else "Hidden record",
            explicit=explicit,
        )

    selected = closure(notes, selected)
    aliases = []
    possible = set()
    mixed = set()
    if body.target == "person":
        if visible(key):
            aliases = [notes[key]["title"], *notes[key]["aliases"]]
            for i, entry in notes.items():
                if i in selected or entry["source"] == "people" or not visible(i):
                    continue
                text = (entry["title"] + " " + entry["text"]).casefold()
                if any(alias.casefold() in text for alias in aliases):
                    possible.add(i)
        mixed = {i for i in selected if set(notes[i]["subject_ids"]) - {key}}
    include = {str(i) for i in body.include}
    selected = closure(notes, selected | (include & possible))
    # A journal summary is a reference. Only erasing a named person with an
    # explicit reviewed relationship can also target its backing file.
    file_ids = set()
    if body.target == "person":
        for i in selected:
            if notes[i]["source"] == "journal_index" and (
                key in notes[i]["subject_ids"] or i in include
            ):
                file_ids.update(notes[i]["parent_ids"])
        selected = closure(notes, selected | file_ids)
        mixed.update(i for i in selected if i in notes and set(notes[i]["subject_ids"]) - {key})
    if include - (possible | mixed):
        changed()
    locators = []
    if file_ids:
        if (
            not service.journal.available("journal")
            or not service.grant(db, user, scope, "journal")[2].enabled
        ):
            changed()
        folder = service.journal.folder(user, scope)
        current, dups, _ = service.journal.catalog(db, user, scope, folder)
        for fid in sorted(file_ids):
            if fid not in catalog or fid in dups or fid not in current or not current[fid].reviewed:
                changed()
            item = current[fid]
            if any(r["links"].get(fid, item.revision) != item.revision for r in notes.values()):
                changed()
            locators.append(
                {
                    "id": fid,
                    "hash": item.revision,
                    "filename": item.filename,
                    "folder": files.digest(folder.as_posix().encode()),
                }
            )
    for row in ordered:
        if row.kind in ("journal_op", "history_receipt") and row.group_id in selected:
            if (
                row.kind == "journal_op"
                and service.history.read(db, user, scope, row)["receipt"]["state"] == "pending"
            ):
                changed()
            selected.add(row.id)
    erase = [r for r in ordered if r.id in selected]
    from ada.records import dependent_rows

    linked = dependent_rows(db, user, service.history, {("record", key) for key in selected})
    erase.extend(linked)
    identifiers = [
        (r.id, r.revision, files.digest(r.sealed))
        for r in ordered
        if r.id in selected or r.id in possible or r.kind == "source_grant"
    ]
    identifiers.extend((r.id, r.revision, files.digest(r.sealed)) for r in linked)
    payload = canonical(
        [
            "ada-erase-v1",
            user.id,
            scope,
            body.model_dump(mode="json"),
            issued,
            identifiers,
            locators,
        ]
    )
    token = hmac.digest(service.journal.signing_key, payload, "sha256").hex()
    return (
        ErasePlan(
            operation_id=body.operation_id,
            issued_at=issued,
            preview_hash=token,
            affected=len(erase),
            aliases=aliases,
            matches=[match(k, True) for k in sorted(selected.intersection(notes))],
            ambiguous=[match(k, False) for k in sorted(possible - selected)],
            review_required=sorted(mixed - include),
            files=[r["filename"] for r in locators],
            exclusions=[
                "Independent exports and external copies",
                "Original chat outside this store",
                "Unlinked files and unselected names",
                "Older archives and offline screens until retired or refreshed",
            ],
        ),
        erase,
        locators,
    )


def preview(service, owner, scope, principal, body):
    with service.locked(owner, scope, principal, body.source, require=False) as (db, user, _):
        return inventory(service, db, user, scope, body, service.clock())[0]


def erase(service, owner, scope, principal, body):
    change = body.change
    with service.locked(owner, scope, principal, change.source, require=False) as (db, user, _):
        plan, records, locators = inventory(service, db, user, scope, change, body.issued_at)
        if (
            not 0 <= service.clock() - body.issued_at <= 120000
            or plan.review_required
            or not hmac.compare_digest(plan.preview_hash, body.preview_hash)
        ):
            changed()
        service.history.erase(db, user, records)
        service.history.add(
            db, user, scope, str(change.operation_id), "history_cleanup", {"files": locators}
        )
    return cleanup(service, owner, scope, principal, str(change.operation_id))


def remove_file(folder, locator):
    if files.digest(folder.as_posix().encode()) != locator["folder"]:
        changed()
    path = folder / locator["filename"]
    if path.parent != folder:
        changed()
    retired = folder / ("." + locator["id"] + ".removing")
    if retired.exists():
        if path.exists() or files.digest(files.read(retired)) != locator["hash"]:
            changed()
        retired.unlink()
    if not path.exists():
        found, dups, invalid = files.scan(folder)
        if locator["id"] in found or locator["id"] in dups or invalid:
            changed()
        return
    if files.digest(files.read(path)) != locator["hash"]:
        changed()
    files._publish(path, retired)
    if files.digest(files.read(retired)) != locator["hash"]:
        if not path.exists():
            files._publish(retired, path)
        changed()
    retired.unlink()


def pending(service, owner, scope, principal):
    with service.locked(owner, scope, principal, "notes", require=False) as (db, user, _):
        return [
            Cleanup(
                operation_id=r.id,
                sequence=current_sequence(db, user),
                state="pending",
                pending_files=len(service.history.read(db, user, scope, r)["files"]),
            )
            for r in db.scalars(
                select(Record).where(
                    Record.owner_id == owner,
                    Record.scope_id == scope,
                    Record.kind == "history_cleanup",
                )
            )
        ]


def cleanup(service, owner, scope, principal, key):
    with service.locked(owner, scope, principal, "notes", require=False) as (db, user, _):
        row = db.get(Record, (owner, key))
        if not row or row.scope_id != scope or row.kind != "history_cleanup" or row.quarantined:
            raise ServiceError(404, "history_not_found")
        data = service.history.read(db, user, scope, row)
        remaining = []
        for job in data["files"]:
            try:
                if not service.journal.available("journal"):
                    changed()
                remove_file(service.journal.folder(user, scope), job)
            except (OSError, ServiceError):
                remaining.append(job)
        if remaining:
            service.history.replace(db, user, scope, row, {"files": remaining})
        else:
            service.history.erase(db, user, [row])
        return Cleanup(
            operation_id=key,
            sequence=current_sequence(db, user),
            state="pending" if remaining else "completed",
            pending_files=len(remaining),
        )
