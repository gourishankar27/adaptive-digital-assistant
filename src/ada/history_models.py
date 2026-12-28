"""Owner-bound encrypted history. Erasure metadata outlives the records it fences."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ada.models import Base


class HistoryKey(Base):
    __tablename__ = "history_keys"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    wrapped: Mapped[bytes] = mapped_column(LargeBinary)
    epoch: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (CheckConstraint("epoch >= 0", name="history_key_epoch"),)


class HistoryRecord(Base):
    __tablename__ = "history_records"
    owner_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope_id: Mapped[str] = mapped_column(String(36))
    epoch: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(40))
    anchor: Mapped[str | None] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    revision: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(BigInteger)
    sealed: Mapped[bytes] = mapped_column(LargeBinary)
    quarantined: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (
        ForeignKeyConstraint(["owner_id", "scope_id"], ["scopes.owner_id", "scopes.id"]),
        UniqueConstraint("owner_id", "kind", "anchor"),
        CheckConstraint("revision > 0 AND epoch >= 0", name="history_record_counters"),
        Index("ix_history_group", "owner_id", "group_id"),
        Index("ix_history_scope_kind_time", "owner_id", "scope_id", "kind", "created_at"),
    )


class HistoryErasure(Base):
    __tablename__ = "history_erasures"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sequence: Mapped[int] = mapped_column(BigInteger)
    deleted_at: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (
        UniqueConstraint("owner_id", "sequence"),
        CheckConstraint("sequence > 0", name="history_sequence_positive"),
    )
