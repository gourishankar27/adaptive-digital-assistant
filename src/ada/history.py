"""Encrypted records shared by opted-in local features. Call under the owner lock."""

import base64
import json
import os
from collections import defaultdict
from functools import lru_cache
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import delete, func, select, update

from ada import host_security
from ada.errors import ServiceError
from ada.history_models import HistoryErasure, HistoryKey, HistoryRecord
from ada.memory import owned_scope
from ada.models import User, now_ms
from ada.operations import RecoveryError, seal, unseal

MAX_PAYLOAD = 131072
LEDGER = "ada-deletion-ledger-v2"


def canonical(data):
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def purpose(owner, epoch):
    return canonical(["ada-history-key-v1", owner, epoch])


def aad(row):
    return canonical(
        [
            "ada-history-record-v1",
            row.owner_id,
            row.id,
            row.scope_id,
            row.epoch,
            row.kind,
            row.anchor,
            row.group_id,
            row.revision,
            row.created_at,
            row.quarantined,
        ]
    )


def encode(key, row, data):
    payload = canonical(data)
    if len(payload) > MAX_PAYLOAD:
        raise ServiceError(413, "history_too_large")
    nonce = os.urandom(12)
    return b"\x01" + nonce + AESGCM(key).encrypt(nonce, payload, aad(row))


def decode(key, row):
    if row.sealed[:1] != b"\x01" or not 29 <= len(row.sealed) <= MAX_PAYLOAD + 29:
        raise ValueError("envelope")
    return json.loads(AESGCM(key).decrypt(row.sealed[1:13], row.sealed[13:], aad(row)))


def check_ledger(ledger, minimum):
    """An authenticated older ledger cannot override a more recent independent floor."""

    def inventory(source):
        if source["format"] not in (LEDGER, "ada-deletion-ledger-v3") or not isinstance(
            source["history"], list
        ):
            raise ValueError
        result = {}
        seen = defaultdict(set)
        for row in source["history"]:
            owner, record = row["owner_id"], row["id"]
            if (
                set(row) != {"owner_id", "id", "deleted_at", "sequence"}
                or str(UUID(owner)) != owner
                or str(UUID(record)) != record
                or type(row["sequence"]) is not int
                or type(row["deleted_at"]) is not int
                or row["deleted_at"] < 0
                or (owner, record) in result
                or row["sequence"] in seen[owner]
            ):
                raise ValueError
            result[owner, record] = row
            seen[owner].add(row["sequence"])
        for indexes in seen.values():
            if min(indexes) != 1 or max(indexes) != len(indexes):
                raise ValueError
        return result

    try:

        def conversations(data):
            if data["format"] == LEDGER:
                if "conversations" in data:
                    raise ValueError
                return {}
            result = {}
            counters = defaultdict(int)
            for record in data["conversations"]:
                owner = record["owner_id"]
                key = (owner, record["id"])
                counters[owner] += 1
                if (
                    key in result
                    or record["sequence"] != counters[owner]
                    or str(UUID(owner)) != owner
                    or str(UUID(key[1])) != key[1]
                ):
                    raise ValueError
                result[key] = record
            return result

        current = conversations(ledger)
        for key, row in conversations(minimum).items():
            if current.get(key) != row:
                raise ValueError
        have = inventory(ledger)
        for key, record in inventory(minimum).items():
            if have.get(key) != record:
                raise ValueError
        epochs = {r["id"]: r["data_epoch"] for r in ledger["owners"]}
        if any(epochs.get(r["id"], 0) < r["data_epoch"] for r in minimum["owners"]):
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError):
        raise RecoveryError("Incomplete or regressed history erasure ledger") from None


class History:
    def __init__(self, vault=host_security):
        self.vault = vault

    def _unwrap(self, row):
        raw = self.vault.unprotect(row.wrapped, purpose(row.owner_id, row.epoch))
        if len(raw) != 32:
            raise ValueError
        return raw

    def _key(self, db, user, create=False):
        try:
            record = db.get(HistoryKey, user.id)
            if record is None and create:
                existing = db.scalar(
                    select(HistoryRecord.id).where(HistoryRecord.owner_id == user.id).limit(1)
                )
                if existing is not None:
                    raise ValueError
                key = AESGCM.generate_key(bit_length=256)
                wrapped = self.vault.protect(key, purpose(user.id, user.data_epoch))
                record = HistoryKey(owner_id=user.id, epoch=user.data_epoch, wrapped=wrapped)
                db.add(record)
                db.flush()
            if record is None or record.epoch != user.data_epoch:
                raise ValueError
            return self._unwrap(record)
        except (ValueError, InvalidTag, host_security.HostError, OSError):
            raise ServiceError(503, "history_unavailable") from None

    @staticmethod
    def _identity(user, scope, row):
        if user is None or user.deletion_job_id or row.owner_id != user.id or row.scope_id != scope:
            raise ServiceError(404, "history_not_found")
        if row.epoch != user.data_epoch:
            raise ServiceError(410, "history_erased")

    @staticmethod
    def _check(db, user, scope, row):
        History._identity(user, scope, row)
        if db.get(HistoryErasure, (user.id, row.id)):
            raise ServiceError(410, "history_erased")

    def add(
        self,
        db,
        user,
        scope,
        record,
        kind,
        data,
        *,
        group=None,
        anchor=None,
        at=None,
        initial_revision=1,
    ):
        owned_scope(db, user.id, scope, lock=True)
        row = HistoryRecord(
            owner_id=user.id,
            id=str(UUID(str(record))),
            scope_id=scope,
            epoch=user.data_epoch,
            kind=kind,
            anchor=anchor,
            group_id=group or str(record),
            revision=initial_revision,
            created_at=now_ms() if at is None else at,
            quarantined=False,
        )
        self._check(db, user, scope, row)
        row.sealed = encode(self._key(db, user, True), row, data)
        db.add(row)
        db.flush()
        return row

    def read(self, db, user, scope, row):
        self._check(db, user, scope, row)
        try:
            return decode(self._key(db, user), row)
        except (ValueError, InvalidTag, TypeError):
            raise ServiceError(503, "history_unavailable") from None

    @staticmethod
    @lru_cache(maxsize=1)
    def _control_query(selection):
        # Reuse the parameterized statement, never its results or bound IDs.
        return (
            selection.add_columns(HistoryKey, HistoryErasure.id)
            .outerjoin(HistoryKey, HistoryKey.owner_id == HistoryRecord.owner_id)
            .outerjoin(
                HistoryErasure,
                (HistoryErasure.owner_id == HistoryRecord.owner_id)
                & (HistoryErasure.id == HistoryRecord.id),
            )
        )

    def read_controls(self, db, user, scope, selection):
        """Read the two consent envelopes and their deletion markers at one instant."""
        entries = db.execute(
            self._control_query(selection), {"subject": user.id, "selected_scope": scope}
        ).all()
        if not entries:
            raise ServiceError(404, "scope_not_found")
        controls = {}
        for _, is_home, row, _, erased in entries:
            if row is None:
                continue
            if row.kind == "feature_control" and row.anchor == user.id:
                if not is_home:
                    raise ServiceError(409, "feature_home_changed")
                self._identity(user, row.scope_id, row)
            elif row.kind == "feature_grants" and row.anchor == scope:
                self._identity(user, scope, row)
            else:
                raise ServiceError(503, "feature_storage_unavailable")
            if erased is not None:
                raise ServiceError(410, "history_erased")
            controls[row.kind] = row
        return entries[0][0], dict(self._decode_rows(db, user, controls.values()))

    def _decode_rows(self, db, user, rows):
        key = None
        for row in rows:
            if key is None:
                key = self._key(db, user)
            try:
                yield row, decode(key, row)
            except (ValueError, InvalidTag, TypeError):
                raise ServiceError(503, "history_unavailable") from None

    def read_many(self, db, user, scope, rows):
        """Unwrap once per locked scan. Preserve each envelope's identity checks."""

        def checked():
            for row in rows:
                self._check(db, user, scope, row)
                yield row

        yield from self._decode_rows(db, user, checked())

    def replace(self, db, user, scope, row, data, *, reconfirm=False):
        self.read(db, user, scope, row)
        if row.quarantined and not reconfirm:
            raise ServiceError(409, "history_quarantined")
        key = self._key(db, user)
        row.revision += 1
        row.quarantined = False
        row.sealed = encode(key, row, data)
        db.flush()

    def erase(self, db, user, rows):
        previous = (
            db.scalar(
                select(func.max(HistoryErasure.sequence)).where(HistoryErasure.owner_id == user.id)
            )
            or 0
        )
        instant = now_ms()
        for offset, row in enumerate(rows, 1):
            self._check(db, user, row.scope_id, row)
            db.add(
                HistoryErasure(
                    owner_id=user.id, id=row.id, sequence=previous + offset, deleted_at=instant
                )
            )
            db.delete(row)
        db.flush()

    def export_keys(self, conn, password):
        """Independently portable from Windows DPAPI. Only sealed material enters the archive."""
        try:
            keys = {
                r.owner_id: [r.epoch, self._unwrap(r).hex()]
                for r in conn.execute(select(HistoryKey.__table__))
            }
            for row in conn.execute(
                select(HistoryRecord.__table__).execution_options(stream_results=True)
            ):
                epoch, key = keys[row.owner_id]
                if epoch != row.epoch:
                    raise ValueError
                decode(bytes.fromhex(key), row)
            return base64.b64encode(
                seal(canonical(["ada-history-keys-v1", keys]), password)
            ).decode("ascii")
        except (InvalidTag, ValueError, KeyError, TypeError, OSError, host_security.HostError):
            raise RecoveryError("History keys or records unavailable") from None

    def recover(self, conn, wrapped, password, ledger):
        """Inside an isolated restore transaction after credential revocation and owner wipes."""
        from ada.operations import deletion_ledger

        check_ledger(ledger, deletion_ledger(conn))
        try:
            version, keys = json.loads(unseal(base64.b64decode(wrapped, validate=True), password))
            if version != "ada-history-keys-v1" or not isinstance(keys, dict):
                raise ValueError
            owners = set(conn.execute(select(User.id)).scalars())
            for row in conn.execute(select(HistoryKey.__table__)).all():
                epoch, key = keys[row.owner_id]
                if epoch != row.epoch or len(bytes.fromhex(key)) != 32:
                    raise ValueError
                protected = self.vault.protect(bytes.fromhex(key), purpose(row.owner_id, epoch))
                conn.execute(
                    update(HistoryKey).filter_by(owner_id=row.owner_id).values(wrapped=protected)
                )
            if ledger.get("conversations"):
                from ada.chat_removal import recover_conversations

                recover_conversations(conn, self, ledger)
            for entry in ledger["history"]:
                if entry["owner_id"] not in owners:
                    continue
                pair = {"owner_id": entry["owner_id"], "id": entry["id"]}
                conn.execute(delete(HistoryRecord).filter_by(**pair))
                if not conn.execute(select(HistoryErasure.__table__).filter_by(**pair)).first():
                    conn.execute(HistoryErasure.__table__.insert().values(**entry))
            records = HistoryRecord.__table__
            for row in conn.execute(select(records).execution_options(stream_results=True)):
                epoch, key = keys[row.owner_id]
                if row.epoch != epoch:
                    raise ValueError
                raw = bytes.fromhex(key)
                data = decode(raw, row)
                new = HistoryRecord(**dict(row._mapping))
                new.quarantined = True
                conn.execute(
                    records.update()
                    .filter_by(owner_id=row.owner_id, id=row.id)
                    .values(quarantined=True, sealed=encode(raw, new, data))
                )
            from ada.records import validate_backup

            validate_backup(conn, self, restoring=True)
        except (
            KeyError,
            ValueError,
            TypeError,
            InvalidTag,
            OSError,
            ServiceError,
            host_security.HostError,
        ):
            raise RecoveryError("History key or envelope recovery failed") from None
