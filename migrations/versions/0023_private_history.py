"""Shared owner history envelopes, keys and monotone erasure receipts."""

import sqlalchemy as sa
from alembic import context, op
from alembic.script import ScriptDirectory

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "history_keys",
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("wrapped", sa.LargeBinary(), nullable=False),
        sa.Column("epoch", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("epoch >= 0", name="history_key_epoch"),
    )
    op.create_table(
        "history_records",
        sa.Column("owner_id", sa.String(36), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scope_id", sa.String(36), nullable=False),
        sa.Column("epoch", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("anchor", sa.String(36)),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("sealed", sa.LargeBinary(), nullable=False),
        sa.Column("quarantined", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id", "scope_id"], ["scopes.owner_id", "scopes.id"]),
        sa.UniqueConstraint("owner_id", "kind", "anchor"),
        sa.CheckConstraint("revision > 0 AND epoch >= 0", name="history_record_counters"),
    )
    op.create_index("ix_history_group", "history_records", ["owner_id", "group_id"])
    op.create_index(
        "ix_history_scope_kind_time",
        "history_records",
        ["owner_id", "scope_id", "kind", "created_at"],
    )
    op.create_table(
        "history_erasures",
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("deleted_at", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("owner_id", "sequence"),
        sa.CheckConstraint("sequence > 0", name="history_sequence_positive"),
    )


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError("Private history requires online downgrade preflight")
    conn = op.get_bind()
    names = ("history_records", "history_keys", "history_erasures")
    for name in names:
        if conn.execute(sa.text("SELECT 1 FROM " + name + " LIMIT 1")).first():
            raise RuntimeError("Private history cannot be discarded by downgrade")
    scripts = ScriptDirectory.from_config(context.config)
    crossed = {
        step.revision.revision
        for step in scripts._downgrade_revs(context.get_context().opts["destination_rev"], revision)
    }
    if (
        "0022" in crossed
        and conn.execute(sa.text("SELECT 1 FROM long_voice_inputs LIMIT 1")).first()
    ):
        raise RuntimeError("Voice narrative history requires a verified backup, not downgrade")
    if "0021" in crossed:
        for table in ("edge_proposals", "edge_devices"):
            if conn.execute(sa.text("SELECT 1 FROM " + table + " LIMIT 1")).first():
                raise RuntimeError(
                    "Device draft history cannot be downgraded; restore a verified backup"
                )
        if conn.execute(
            sa.text(
                "SELECT 1 FROM document_uploads WHERE media_type='application/pdf' OR extraction IS NOT NULL LIMIT 1"
            )
        ).first():
            raise RuntimeError("PDF history cannot be downgraded; restore a verified backup")
    if "0020" in crossed:
        scripts.get_revision("0021").module._preflight_previous()
    for name in names:
        op.drop_table(name)
