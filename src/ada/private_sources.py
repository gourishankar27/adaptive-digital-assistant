"""Independent source consent over the encrypted 0023 store."""

from contextlib import contextmanager
from typing import Literal
from uuid import UUID, uuid5

from pydantic import Field, StrictBool
from sqlalchemy import func, select

from ada.errors import ServiceError
from ada.history import History
from ada.history_models import HistoryErasure, HistoryRecord
from ada.memory import owned_scope
from ada.models import now_ms
from ada.proposals import fingerprint
from ada.work_contracts import WorkInput


class SourceWrite(WorkInput):
    operation_id: UUID
    expected_epoch: int = Field(ge=0, strict=True)
    expected_sequence: int = Field(ge=0, strict=True)
    expected_revision: int = Field(ge=0, strict=True)


class Consent(SourceWrite):
    enabled: StrictBool
    retention_days: int | None = Field(default=None, ge=1, le=36500, strict=True)
    review: Literal["confirm"]


class Access(WorkInput):
    version: str
    source: str
    scope_id: UUID
    epoch: int
    sequence: int
    revision: int
    enabled: bool
    retention_days: int | None = None
    warning: str
    last_operation: UUID | None = None


def current_sequence(db, user):
    return (
        db.scalar(
            select(func.max(HistoryErasure.sequence)).where(HistoryErasure.owner_id == user.id)
        )
        or 0
    )


def check_revision(access, body):
    if access.epoch != body.expected_epoch:
        raise ServiceError(410, "history_erased")
    if access.sequence != body.expected_sequence or access.revision != body.expected_revision:
        raise ServiceError(409, "source_revision_changed")


class PrivateSources:
    serialize_sqlite = False
    version = "ada-history-v1"
    warning = "Only reviewed records. Turn off to stop future use. Removal is separate."

    def __init__(self, scheduler, settings):
        self.scheduler, self.settings = scheduler, settings
        self.sessions = scheduler.sessions
        self.history = History()
        self.clock = now_ms

    def available(self, source):
        return False

    def grant(self, db, user, scope, source):
        key = str(uuid5(UUID(scope), "ada-source:" + source))
        row = db.get(HistoryRecord, (user.id, key))
        if row and row.kind != "source_grant":
            raise ServiceError(409, "history_operation_reused")
        data = self.history.read(db, user, scope, row) if row else {}
        return (
            key,
            row,
            Access(
                version=self.version,
                scope_id=scope,
                source=source,
                epoch=user.data_epoch,
                sequence=current_sequence(db, user),
                revision=row.revision if row else 0,
                enabled=bool(row and not row.quarantined and data["enabled"]),
                warning=self.warning,
                retention_days=data.get("retention_days"),
                last_operation=data.get("operation"),
            ),
        )

    @contextmanager
    def locked(self, owner, scope, principal, source, *, require=True):
        with self.sessions.begin() as db:
            if self.serialize_sqlite and db.bind.dialect.name == "sqlite":
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            user = self.scheduler._owner(db, owner, principal)
            owned_scope(db, owner, scope, lock=True)
            if not self.available(source):
                raise ServiceError(409, "source_disabled")
            _, _, access = self.grant(db, user, scope, source)
            if require and not access.enabled:
                raise ServiceError(409, "source_disabled")
            yield db, user, access

    def access(self, owner, scope, principal, source, body=None):
        with self.locked(owner, scope, principal, source, require=False) as (db, user, state):
            if body is None:
                return state
            if source == "journal" and body.retention_days is not None:
                raise ServiceError(422, "journal_files_owner_managed")
            op = str(body.operation_id)
            binding = fingerprint([owner, scope, source, body.model_dump(mode="json")])
            prior = db.get(HistoryRecord, (owner, op))
            if prior:
                if (
                    prior.kind != "source_receipt"
                    or prior.scope_id != scope
                    or prior.quarantined
                    or self.history.read(db, user, scope, prior)["binding"] != binding
                    or state.last_operation != body.operation_id
                ):
                    raise ServiceError(409, "history_operation_reused")
                return state
            check_revision(state, body)
            key, row, _ = self.grant(db, user, scope, source)
            data = dict(
                source=source,
                enabled=body.enabled,
                operation=op,
                retention_days=body.retention_days,
            )
            if row:
                self.history.replace(db, user, scope, row, data, reconfirm=True)
            else:
                self.history.add(db, user, scope, key, "source_grant", data)
            self.history.add(db, user, scope, op, "source_receipt", {"binding": binding}, group=key)
            return self.grant(db, user, scope, source)[2]


class ReviewedSources(PrivateSources):
    """Erase each reviewed record and the associated operation bindings together."""

    serialize_sqlite = True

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

    def remove(self, db, user, rows):
        # Tombstone receipts too. A restored backup cannot reintroduce a sample binding.
        related = list(
            db.scalars(
                select(HistoryRecord).where(
                    HistoryRecord.owner_id == user.id,
                    HistoryRecord.kind.in_(("personal_receipt", "routine_event")),
                    HistoryRecord.group_id.in_([r.id for r in rows]),
                )
            )
        )
        self.history.erase(db, user, [*rows, *related])
