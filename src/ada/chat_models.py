"""Owner-only filing metadata. Private content lives exclusively in encrypted history."""

import sqlalchemy as sa

from ada.models import Base


class ChatGroup(Base):
    __table__ = sa.Table(
        "chat_groups",
        Base.metadata,
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("scope_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id", "scope_id"], ["scopes.owner_id", "scopes.id"]),
    )


class ChatEntry(Base):
    __table__ = sa.Table(
        "chat_entries",
        Base.metadata,
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("mode", sa.String(12), nullable=False),
        sa.Column("scope_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=True),
        sa.Column("group_revision", sa.Integer(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("activity", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id", "scope_id"], ["scopes.owner_id", "scopes.id"]),
        sa.ForeignKeyConstraint(
            ["owner_id", "group_id"], ["chat_groups.owner_id", "chat_groups.id"]
        ),
        sa.CheckConstraint("mode IN ('normal','private')", name="chat_entry_mode"),
    )


class ChatOperation(Base):
    __table__ = sa.Table(
        "chat_operations",
        Base.metadata,
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
    )


class ChatRemoval(Base):
    __table__ = sa.Table(
        "chat_removals",
        Base.metadata,
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("deleted_at", sa.BigInteger(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("decisions", sa.JSON(), nullable=False),
        sa.UniqueConstraint("owner_id", "sequence"),
    )
