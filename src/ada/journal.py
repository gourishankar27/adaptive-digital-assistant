"""Owner-only journal. Each commit binds a reviewed file and never calls chat."""

import difflib
import hmac
import io
import secrets
import zipfile
from pathlib import Path

from sqlalchemy import select

from ada import journal_files as files
from ada.errors import ServiceError
from ada.history import canonical
from ada.history_models import HistoryErasure, HistoryRecord
from ada.journal_contracts import VERSION, Cleaned, EntryHeader, Interrupted, Page, Receipt, Review
from ada.operations import seal
from ada.private_sources import PrivateSources, check_revision
from ada.proposals import fingerprint


def difference(old, new):
    return "\n".join(
        difflib.unified_diff(old.splitlines(), new.splitlines(), "current", "proposed", lineterm="")
    )


def header(entry):
    return EntryHeader.model_validate(entry.model_dump(exclude={"text"}))


def conflict():
    raise ServiceError(409, "journal_conflict")


def changed():
    raise ServiceError(409, "journal_review_changed")


def get(rows, key):
    items, dups, _ = rows
    if key in dups:
        conflict()
    if key not in items:
        raise ServiceError(404, "journal_not_found")
    return items[key]


def package(folder, selected, password):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as archive:
        for item in selected:
            data = files.read(folder / item.filename)
            if files.digest(data) != item.revision:
                conflict()
            archive.writestr(f"{item.day}-{item.entry_id}.md", data)
    data = out.getvalue()
    return seal(data, password.get_secret_value()) if password else data


class Journal(PrivateSources):
    version = VERSION
    warning = files.WARNING

    def __init__(self, *args):
        super().__init__(*args)
        self.signing_key = secrets.token_bytes(32)

    def available(self, source):
        return source == "journal" and bool(self.settings.journal_root)

    def folder(self, user, scope, export=False):
        return files.folder(
            files.safe_root(self.settings.journal_root), user.id, user.data_epoch, scope, export
        )

    def catalog(self, db, user, scope, folder, *, within_budget=None):
        items, dups, invalid = (
            files.scan(folder, within_budget=within_budget) if within_budget else files.scan(folder)
        )
        for key, item in list(items.items()):
            if within_budget and not within_budget():
                raise ServiceError(503, "journal_scan_incomplete")
            if db.get(HistoryErasure, (user.id, key)):
                del items[key]
                continue
            current = db.get(HistoryRecord, (user.id, key))
            if current:
                if current.scope_id != scope or current.kind != "journal_file":
                    del items[key]
                    invalid += 1
                    continue
                data = self.history.read(db, user, scope, current)
                item.reviewed = not current.quarantined and data["hash"] == item.revision
        return items, dups, invalid

    def read(self, owner, scope, principal, action, body):
        with self.locked(owner, scope, principal, "journal") as (db, user, access):
            if action == "draft":
                cleaned = "\n".join(line.rstrip() for line in body.text.splitlines()).strip()
                if not cleaned:
                    raise ServiceError(422, "invalid_journal_text")
                return Cleaned(day=body.day, text=cleaned, diff=difference(body.text, cleaned))
            folder = self.folder(user, scope)
            rows = self.catalog(db, user, scope, folder)
            if action == "entry":
                return get(rows, str(body))
            if action == "preview":
                check_revision(access, body)
                return self.preview(db, user, scope, folder, rows, body, self.clock())
            subset = [
                header(r)
                for r in rows[0].values()
                if (not body.start or r.day >= body.start)
                and (not body.end or r.day <= body.end)
                and body.query.casefold() in r.text.casefold()
            ]
            subset.sort(key=lambda row: (row.day, row.entry_id), reverse=True)
            return Page(
                items=subset[body.offset : body.offset + 30],
                more=len(subset) > body.offset + 30,
                invalid=rows[2],
            )

    def preview(self, db, user, scope, folder, rows, body, issued):
        key = str(body.entry_id)
        old = ""
        selected = []
        mismatch = False
        content = ""
        overwrite = False
        if body.action == "export":
            selected = [header(get(rows, str(k))) for k in body.selection]
            name = f"{body.operation_id}." + ("ada" if body.protected else "zip")
            target = files.folder(folder.parents[3], user.id, user.data_epoch, scope, True) / name
            if target.exists():
                conflict()
        else:
            if db.get(HistoryErasure, (user.id, key)):
                raise ServiceError(410, "history_erased")
            if body.action == "create":
                target = folder / f"{body.day}-{key}.md"
                if (
                    key in rows[0]
                    or key in rows[1]
                    or target.exists()
                    or db.get(HistoryRecord, (user.id, key))
                ):
                    conflict()
            else:
                current = get(rows, key)
                selected = [header(current)]
                target = folder / current.filename
                raw = files.read(target)
                if files.digest(raw) != current.revision:
                    conflict()
                old = raw.decode()
                mismatch = body.expected_hash != current.revision
                overwrite = True
                if body.action == "delete":
                    self.check_links(db, user, scope, key)
            content = old if body.action == "delete" else files.render(body).decode()
        values = dict(
            operation_id=body.operation_id,
            destination=target.as_posix(),
            content=content,
            files=selected,
            overwrite=overwrite,
            warning=self.warning,
            conflict=mismatch,
            diff=difference(old, "" if body.action == "delete" else content),
            issued_at=issued,
        )
        sample = Review(**values, preview_hash="0" * 64)
        payload = canonical(
            [VERSION, user.id, scope, body.model_dump(mode="json"), sample.model_dump(mode="json")]
        )
        return sample.model_copy(
            update={"preview_hash": hmac.digest(self.signing_key, payload, "sha256").hex()}
        )

    def check_links(self, db, user, scope, key):
        links = db.scalar(
            select(HistoryRecord.id)
            .where(
                HistoryRecord.owner_id == user.id,
                HistoryRecord.group_id == key,
                HistoryRecord.kind.not_in(["journal_file", "journal_op"]),
            )
            .limit(1)
        )
        if links:
            raise ServiceError(409, "journal_dependencies")
        for note in db.scalars(
            select(HistoryRecord).where(
                HistoryRecord.owner_id == user.id,
                HistoryRecord.scope_id == scope,
                HistoryRecord.kind == "history_note",
            )
        ):
            if key in self.history.read(db, user, scope, note)["links"]:
                raise ServiceError(409, "journal_dependencies")

    def prior(self, db, user, scope, key, binding=None):
        row = db.get(HistoryRecord, (user.id, key))
        if not row:
            if db.get(HistoryErasure, (user.id, key)):
                raise ServiceError(410, "history_erased")
            return None, None
        if row.kind != "journal_op" or row.scope_id != scope or row.quarantined:
            raise ServiceError(409, "journal_operation_reused")
        data = self.history.read(db, user, scope, row)
        if binding and data["binding"] != binding:
            raise ServiceError(409, "journal_operation_reused")
        return row, data

    def finish(self, db, user, scope, row, data):
        receipt = Receipt.model_validate(data["receipt"])
        if receipt.state != "pending":
            return receipt
        folder = self.folder(user, scope, receipt.action == "export")
        if data["root"] != files.digest(folder.as_posix().encode()):
            changed()
        target = folder / receipt.filename
        if target.parent != folder:
            changed()
        before = folder / ("." + row.id + ".previous")
        if before.exists() or (folder / ("." + row.id + ".part")).exists():
            return receipt
        if receipt.action == "delete":
            if target.exists():
                return receipt
        elif (
            not target.exists()
            or files.digest(files.read(target, 5 * 1024 * 1024)) != receipt.revision
        ):
            return receipt
        key = str(receipt.entry_id)
        if receipt.entry_id:
            existing = db.get(HistoryRecord, (user.id, key))
            if existing and (existing.kind != "journal_file" or existing.scope_id != scope):
                conflict()
            if receipt.action == "delete":
                self.check_links(db, user, scope, key)
                operations = list(
                    db.scalars(
                        select(HistoryRecord).where(
                            HistoryRecord.owner_id == user.id,
                            HistoryRecord.scope_id == scope,
                            HistoryRecord.group_id == key,
                            HistoryRecord.kind == "journal_op",
                            HistoryRecord.id != row.id,
                        )
                    )
                )
                self.history.erase(db, user, operations)
                if existing:
                    self.history.erase(db, user, [existing])
                else:
                    from ada.private_sources import current_sequence

                    db.add(
                        HistoryErasure(
                            owner_id=user.id,
                            id=key,
                            sequence=current_sequence(db, user) + 1,
                            deleted_at=self.clock(),
                        )
                    )
                    db.flush()
            else:
                reference = {"hash": receipt.revision, "operation": row.id}
                if (
                    data.get("day_account")
                    or existing
                    and self.history.read(db, user, scope, existing).get("day_account")
                ):
                    reference["day_account"] = True
                if existing:
                    self.history.replace(db, user, scope, existing, reference, reconfirm=True)
                else:
                    self.history.add(db, user, scope, key, "journal_file", reference)
        receipt.state = "completed"
        data["receipt"] = receipt.model_dump(mode="json")
        self.history.replace(db, user, scope, row, data)
        return receipt

    def receipt(self, owner, scope, principal, key):
        with self.locked(owner, scope, principal, "journal") as (db, user, _):
            row, data = self.prior(db, user, scope, key)
            if not row:
                raise ServiceError(404, "journal_not_found")
            return self.finish(db, user, scope, row, data)

    def confirm(self, owner, scope, principal, body, *, day_check=None):
        value = body.change
        key = str(value.operation_id)
        binding = fingerprint(
            [owner, scope, value.model_dump(mode="json"), body.preview_hash, body.issued_at]
        )
        with self.locked(owner, scope, principal, "journal") as (db, user, access):
            prior, data = self.prior(db, user, scope, key, binding)
            if prior:
                result = self.finish(db, user, scope, prior, data)
                if result.state == "cancelled":
                    changed()
                if result.state == "completed":
                    return result
            check_revision(access, value)
            folder = self.folder(user, scope)
            plan = self.validate(db, user, scope, folder, body)
            if day_check:
                day_check(db, user, plan)
            target = Path(plan.destination)
            if value.action == "export":
                payload = package(folder, plan.files, body.passphrase)
            else:
                payload = None if value.action == "delete" else plan.content.encode()
            receipt = Receipt(
                operation_id=key,
                action=value.action,
                entry_id=value.entry_id,
                state="pending",
                filename=target.name,
                revision=files.digest(payload) if payload is not None else None,
            )
            data = {
                "binding": binding,
                "day_account": bool(day_check),
                "before": value.expected_hash,
                "receipt": receipt.model_dump(mode="json"),
                "root": files.digest(target.parent.as_posix().encode()),
            }
            if prior:
                self.history.replace(db, user, scope, prior, data)
            else:
                self.history.add(
                    db,
                    user,
                    scope,
                    key,
                    "journal_op",
                    data,
                    group=str(value.entry_id) if value.entry_id else key,
                )
        # Reserve the exact operation durably before touching a file. Revalidate under the owner lock.
        with self.locked(owner, scope, principal, "journal") as (db, user, access):
            row, data = self.prior(db, user, scope, key, binding)
            if not row:
                changed()
            if data["receipt"]["state"] == "cancelled":
                changed()
            if data["receipt"]["state"] == "completed":
                return Receipt.model_validate(data["receipt"])
            check_revision(access, value)
            current = self.validate(db, user, scope, self.folder(user, scope), body)
            if day_check:
                day_check(db, user, current)
            if data["receipt"]["revision"] != receipt.revision:
                conflict()
            files.install(target, payload, value.expected_hash, key)
            return self.finish(db, user, scope, row, data)

    def validate(self, db, user, scope, folder, body):
        if not 0 <= self.clock() - body.issued_at <= 120000:
            changed()
        rows = self.catalog(db, user, scope, folder)
        review = self.preview(db, user, scope, folder, rows, body.change, body.issued_at)
        if review.conflict or not hmac.compare_digest(review.preview_hash, body.preview_hash):
            changed()
        return review

    def repair_plan(self, user, scope, access, row, data, issued):
        info = Receipt.model_validate(data["receipt"])
        folder = self.folder(user, scope, info.action == "export")
        if data["root"] != files.digest(folder.as_posix().encode()):
            changed()
        target = folder / info.filename
        before = folder / ("." + row.id + ".previous")
        part = folder / ("." + row.id + ".part")
        if target.parent != folder:
            changed()
        hashes = [
            files.digest(files.read(f, 5 * 1024 * 1024)) if f.exists() else None
            for f in (target, before, part)
        ]
        actual, old, staged = hashes
        blocked = (
            old is not None
            and old != data["before"]
            or staged is not None
            and staged != info.revision
            or actual is not None
            and actual not in (info.revision, data["before"])
            or old is not None
            and actual is not None
            and actual != info.revision
        )
        if blocked:
            description = (
                "Unrecognized files. Inspect the protected folder directly. No automatic changes."
            )
        elif old and not actual:
            description = "Restore the previous file and discard the staged replacement."
        elif actual == info.revision:
            description = "Verify completed operation and remove matching temporary copies."
        else:
            description = "Cancel this pending operation and discard any matching staged copy."
        values = [
            user.id,
            user.data_epoch,
            scope,
            access.revision,
            access.sequence,
            row.id,
            row.revision,
            issued,
            hashes,
        ]
        token = hmac.digest(self.signing_key, canonical(values), "sha256").hex()
        plan = Interrupted(
            operation_id=row.id,
            filename=info.filename,
            destination=target.as_posix(),
            action=info.action,
            description=description,
            issued_at=issued,
            preview_hash=token,
            blocked=bool(blocked),
        )
        return plan, (target, before, part), hashes

    def pending(self, owner, scope, principal):
        with self.locked(owner, scope, principal, "journal") as (db, user, access):
            results = []
            for row in db.scalars(
                select(HistoryRecord).where(
                    HistoryRecord.kind == "journal_op",
                    HistoryRecord.owner_id == owner,
                    HistoryRecord.scope_id == scope,
                    HistoryRecord.quarantined.is_(False),
                )
            ):
                data = self.history.read(db, user, scope, row)
                if data["receipt"]["state"] == "pending":
                    results.append(
                        self.repair_plan(user, scope, access, row, data, self.clock())[0]
                    )
                    if len(results) == 20:
                        break
            return results

    def recover(self, owner, scope, principal, body):
        with self.locked(owner, scope, principal, "journal") as (db, user, access):
            row, data = self.prior(db, user, scope, str(body.operation_id))
            if not row or data["receipt"]["state"] != "pending":
                changed()
            plan, paths, hashes = self.repair_plan(user, scope, access, row, data, body.issued_at)
            if (
                plan.blocked
                or not 0 <= self.clock() - plan.issued_at <= 120000
                or not hmac.compare_digest(plan.preview_hash, body.preview_hash)
            ):
                changed()
            target, before, part = paths
            actual, old, stage = hashes
            if stage:
                part.unlink()
            if old:
                if not actual:
                    files._publish(before, target)
                    actual = old
                else:
                    before.unlink()
            if actual == data["receipt"]["revision"]:
                return self.finish(db, user, scope, row, data)
            data["receipt"]["state"] = "cancelled"
            self.history.replace(db, user, scope, row, data)
            return Receipt.model_validate(data["receipt"])
