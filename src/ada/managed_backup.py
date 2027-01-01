"""Streaming managed archive. Never extracts a client or archive supplied pathname."""

import hashlib
import hmac
import json
import os
import secrets
import struct
from pathlib import Path
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select

from ada import journal_files as files
from ada.errors import ServiceError
from ada.history import canonical, check_ledger, decode
from ada.history_models import HistoryKey, HistoryRecord
from ada.operations import RecoveryError, seal, unseal

MAGIC = b"ADA-MANAGED-10\n"
FORMAT = "ada-postgres-backup-v10"
BLOCK = 4 * 1024 * 1024
MAX_INDEX = 48 * 1024 * 1024
MAX_DUMP = 64 * 1024**3
MAX_FILES = 100000
END = b"ADA-END!"
U32 = struct.Struct(">I")


def reject():
    raise RecoveryError("Invalid managed artifact, file inventory or unsafe destination")


def file_hash(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def managed(path):
    with Path(path).open("rb") as f:
        return f.read(len(MAGIC)) == MAGIC


def validate_member(name):
    if name == "database.dump":
        return None
    try:
        owner, epoch, scope, kind, key = name.split("/")
        if (
            str(UUID(owner)) != owner
            or str(UUID(scope)) != scope
            or not 0 <= int(epoch) < 2**63
            or str(int(epoch)) != epoch
            or kind != "entries"
            or str(UUID(key[:-3])) + ".md" != key
        ):
            reject()
        return owner, int(epoch), scope, key[:-3]
    except (ValueError, TypeError, AttributeError):
        reject()


def exact(f, length):
    result = f.read(length)
    if len(result) != length:
        reject()
    return result


def unique(values):
    out = {}
    for k, v in values:
        if k in out:
            reject()
        out[k] = v
    return out


def check_manifest(m):
    if (
        not isinstance(m, dict)
        or m["format"] != ("ada-postgres-backup-v12" if m["head"] == "0025" else FORMAT)
        or m["head"] not in ("0023", "0024", "0025")
        or type(m["snapshot_at"]) is not int
        or not isinstance(m["tables"], dict)
        or not isinstance(m["history_keys"], str)
        or not m["history_keys"]
        or not isinstance(m["members"], list)
        or not 1 <= len(m["members"]) <= MAX_FILES + 1
    ):
        reject()
    seen = set()
    for i, rec in enumerate(m["members"]):
        identity = validate_member(rec["path"])
        if (identity is None) != (i == 0) or (identity and (identity[0], identity[3]) in seen):
            reject()
        if identity:
            seen.add((identity[0], identity[3]))
        if (
            set(rec) != {"path", "size", "chunks", "sha256"}
            or type(rec["size"]) is not int
            or not 0 < rec["size"] <= (files.LIMIT if identity else MAX_DUMP)
            or type(rec["chunks"]) is not int
            or rec["chunks"] != (rec["size"] + BLOCK - 1) // BLOCK
            or len(rec["sha256"]) != 64
        ):
            reject()
    if m["dump_sha256"] != m["members"][0]["sha256"]:
        reject()


class Writer:
    def __init__(self, path, password):
        self.path = Path(path)
        if self.path.exists() or os.path.lexists(self.path):
            reject()
        self.stage = self.path.with_name("." + uuid4().hex + ".incomplete")
        self.key = secrets.token_bytes(32)
        self.aead = AESGCM(self.key)
        self.password = password
        self.members = []
        self.names = set()
        self.wrapped = seal(MAGIC + self.key, password)
        self.prefix = MAGIC + U32.pack(len(self.wrapped)) + self.wrapped

    def __enter__(self):
        files.plain(self.path.parent)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = self.stage.open("xb")
        self.stream.write(self.prefix)
        return self

    def __exit__(self, *args):
        self.stream.close()
        self.stage.unlink(missing_ok=True)

    def _box(self, raw, domain):
        nonce = secrets.token_bytes(12)
        return nonce + self.aead.encrypt(nonce, raw, self.prefix + canonical(domain))

    def member(self, path, chunks):
        if path in self.names or len(self.names) > MAX_FILES:
            reject()
        validate_member(path)
        self.names.add(path)
        sha = hashlib.sha256()
        size = 0
        count = 0
        buffer = bytearray()

        def send():
            nonlocal count
            self.stream.write(self._box(bytes(buffer), [path, count]))
            count += 1
            buffer.clear()

        for chunk in chunks:
            view = memoryview(chunk)
            size += len(view)
            if size > (MAX_DUMP if path == "database.dump" else files.LIMIT):
                reject()
            sha.update(view)
            while view:
                take = min(len(view), BLOCK - len(buffer))
                buffer.extend(view[:take])
                view = view[take:]
                if len(buffer) == BLOCK:
                    send()
        if buffer:
            send()
        if not size:
            reject()
        self.members.append(dict(path=path, size=size, chunks=count, sha256=sha.hexdigest()))

    def close(self, info):
        manifest = info | dict(
            format="ada-postgres-backup-v12" if info["head"] == "0025" else FORMAT,
            members=self.members,
            dump_sha256=self.members[0]["sha256"],
        )
        check_manifest(manifest)
        footer = self._box(canonical(manifest), ["index"])
        if len(footer) > MAX_INDEX:
            reject()
        self.stream.write(footer + U32.pack(len(footer)) + END)
        self.stream.flush()
        os.fsync(self.stream.fileno())
        self.stream.close()
        Bundle(self.stage, self.password)
        files._publish(self.stage, self.path)


class Bundle:
    def __init__(self, path, password):
        self.path = Path(path)
        try:
            if self.path.is_symlink():
                reject()
            info = files.guard(self.path)
            with self.path.open("rb") as stream:
                if exact(stream, len(MAGIC)) != MAGIC:
                    reject()
                n = U32.unpack(exact(stream, 4))[0]
                if not 1 <= n <= 4096:
                    reject()
                wrapped = exact(stream, n)
                self.prefix = MAGIC + U32.pack(n) + wrapped
                raw = unseal(wrapped, password)
                if not raw.startswith(MAGIC) or len(raw) != len(MAGIC) + 32:
                    reject()
                self.aead = AESGCM(raw[-32:])
                if info.st_size < len(self.prefix) + 12:
                    reject()
                stream.seek(-12, 2)
                length = U32.unpack(exact(stream, 4))[0]
                if exact(stream, 8) != END or not 28 <= length <= MAX_INDEX:
                    reject()
                self.end = info.st_size - length - 12
                if self.end <= len(self.prefix):
                    reject()
                stream.seek(self.end)
                footer = exact(stream, length)
                self.manifest = json.loads(self._open(footer, ["index"]), object_pairs_hook=unique)
                check_manifest(self.manifest)
                self.offsets = {}
                offset = len(self.prefix)
                for record in self.manifest["members"]:
                    self.offsets[record["path"]] = offset
                    offset += record["size"] + record["chunks"] * 28
                if offset != self.end:
                    reject()
                for record in self.manifest["members"]:
                    for _ in self.blocks(record):
                        pass
            self.sha = file_hash(self.path)
        except (
            OSError,
            ValueError,
            IndexError,
            TypeError,
            KeyError,
            ServiceError,
            InvalidTag,
            OverflowError,
            struct.error,
        ):
            reject()

    def _open(self, data, domain):
        try:
            return self.aead.decrypt(data[:12], data[12:], self.prefix + canonical(domain))
        except (InvalidTag, ValueError):
            reject()

    def blocks(self, record):
        remaining = record["size"]
        name = record["path"]
        sha = hashlib.sha256()
        with self.path.open("rb") as stream:
            stream.seek(self.offsets[name])
            for idx in range(record["chunks"]):
                data = self._open(exact(stream, min(BLOCK, remaining) + 28), [name, idx])
                remaining -= len(data)
                sha.update(data)
                yield data
        if remaining or sha.hexdigest() != record["sha256"]:
            reject()

    def dump(self):
        return self.blocks(self.manifest["members"][0])

    def validate_floor(self, ledger, floor):
        if not ledger or not floor:
            raise RecoveryError("Independent current erasure ledger required")
        check_ledger(ledger, self.manifest["deletion_ledger"])
        check_ledger(ledger, floor)
        if ledger.get("created_at", 0) < self.manifest["snapshot_at"]:
            raise RecoveryError("Post-snapshot ledger required")
        for category in ("jobs", "requests"):
            have = {canonical(row) for row in ledger[category]}
            for source in (floor, self.manifest["deletion_ledger"]):
                if any(canonical(row) not in have for row in source[category]):
                    raise RecoveryError("Incomplete deletion ledger")

    def restore_files(self, conn, target, ledger, store):
        try:
            expected = references(conn, store, restoring=True)
            denied = {(r["owner_id"], r["id"]) for r in ledger["history"]}
            epochs = {r["id"]: r["data_epoch"] for r in ledger["owners"]}
            if target is None:
                if expected or len(self.manifest["members"]) > 1:
                    reject()
                return
            target = empty_target(target)
            for member in self.manifest["members"][1:]:
                owner, epoch, scope, key = validate_member(member["path"])
                if epoch < epochs.get(owner, 0) or (owner, key) in denied:
                    continue
                if expected.pop((owner, epoch, scope, key), None) != member["sha256"]:
                    reject()
                folder = files.folder(target, owner, epoch, scope)
                data = b"".join(self.blocks(member))
                filename = f"{key}.md"
                entry = folder / filename
                files.install(entry, data, None, str(uuid4()))
                if (
                    str(files.parse(entry).entry_id) != key
                    or files.digest(files.read(entry)) != member["sha256"]
                ):
                    reject()
            if expected:
                reject()
        except (OSError, ValueError, ServiceError, KeyError):
            reject()


def empty_target(path):
    try:
        root = files.safe_root(path)
        if any(root.iterdir()):
            reject()
        return root
    except (ServiceError, OSError):
        reject()


def references(conn, store, restoring=False):
    from ada.records import validate_backup

    try:
        validate_backup(conn, store, restoring)
    except ServiceError:
        reject()
    result = {}
    keys = {}
    for row in conn.execute(
        select(HistoryRecord.__table__).where(
            HistoryRecord.kind.in_(("journal_file", "journal_op", "history_cleanup"))
        )
    ):
        if row.kind == "history_cleanup":
            raise RecoveryError("Complete pending cleanup before backup")
        if row.owner_id not in keys:
            key = conn.execute(
                select(HistoryKey.__table__).where(HistoryKey.owner_id == row.owner_id)
            ).one_or_none()
            if not key or key.epoch != row.epoch:
                reject()
            keys[row.owner_id] = store._unwrap(key)
        data = decode(keys[row.owner_id], row)
        if row.kind == "journal_op":
            if data["receipt"]["state"] == "pending":
                reject()
            continue
        if bool(row.quarantined) != restoring:
            reject()
        result[(row.owner_id, row.epoch, row.scope_id, row.id)] = data["hash"]
    return result


def entry_directories(root):
    def visit(path, depth):
        for child in path.iterdir():
            files.plain(child)
            if depth < 3 and child.is_dir():
                yield from visit(child, depth + 1)
            elif depth == 3 and child.name == "entries" and child.is_dir():
                yield child

    yield from visit(root, 0)


def checked_files(conn, root, store):
    expected = references(conn, store)
    if root is None:
        if expected:
            reject()
        return
    root = files.safe_root(root)
    seen = set()
    for path in entry_directories(root):
        files.plain(path)
        parts = path.relative_to(root).parts
        rows, dups, invalid = files.scan(path)
        if (
            dups
            or invalid
            or any(p.name.endswith((".previous", ".removing", ".part")) for p in path.iterdir())
        ):
            reject()
        for key, entry in rows.items():
            name = "/".join([*parts, key + ".md"])
            identity = validate_member(name)
            if identity in seen or expected.get(identity) != entry.revision:
                reject()
            seen.add(identity)
            data = files.read(path / entry.filename)
            if files.digest(data) != entry.revision:
                reject()
            yield name, data
    if seen != set(expected):
        reject()


def write_bundle(path, password, info, dump, conn, root, store):
    try:
        if root and (Path(path).resolve().is_relative_to(Path(root).resolve())):
            reject()
        with Writer(path, password) as out:
            out.member("database.dump", dump())
            for name, data in checked_files(conn, root, store):
                out.member(name, [data])
            out.close(
                info | {"coverage": {"journal": len(out.members) - 1, "encrypted_history": True}}
            )
    except (OSError, ValueError, KeyError, ServiceError, InvalidTag):
        reject()


def retirement(old, replacement, floor, confirmation=None):
    """Explicit retirement is separate from backup. Never delete by glob or age."""
    if old.path.parent.resolve() != replacement.path.parent.resolve() or old.sha == replacement.sha:
        reject()
    if replacement.manifest["snapshot_at"] <= old.manifest["snapshot_at"]:
        reject()
    ledger = replacement.manifest["deletion_ledger"]
    old.validate_floor(ledger, floor)
    if (
        ledger["history"] == old.manifest["deletion_ledger"]["history"]
        and ledger["owners"] == old.manifest["deletion_ledger"]["owners"]
    ):
        reject()
    for path in (old.path, replacement.path):
        files.guard(path)
    if file_hash(old.path) != old.sha or file_hash(replacement.path) != replacement.sha:
        reject()
    token = hashlib.sha256(
        canonical(
            [
                "retire",
                old.path.resolve().as_posix(),
                old.sha,
                replacement.path.resolve().as_posix(),
                replacement.sha,
                {k: v for k, v in floor.items() if k != "created_at"},
            ]
        )
    ).hexdigest()
    result = {
        "pending": True,
        "artifact": old.path.name,
        "replacement": replacement.path.name,
        "preview_hash": token,
    }
    if confirmation is not None:
        if not hmac.compare_digest(token, confirmation):
            reject()
        old.path.unlink()
        result["pending"] = False
    return result
