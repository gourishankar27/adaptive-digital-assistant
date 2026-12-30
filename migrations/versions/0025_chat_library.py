"""Add conversation library, replay receipts and independent removal sequence."""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chat_groups",
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("scope_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id", "scope_id"], ["scopes.owner_id", "scopes.id"]),
    )
    op.create_table(
        "chat_entries",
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
    op.create_table(
        "chat_operations",
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
    )
    op.create_table(
        "chat_removals",
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("deleted_at", sa.BigInteger(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("decisions", sa.JSON(), nullable=False),
        sa.UniqueConstraint("owner_id", "sequence"),
    )


def downgrade():
    tables = ("chat_entries", "chat_groups", "chat_operations", "chat_removals")
    if op.get_context().as_sql or any(
        op.get_bind().execute(sa.text(f"SELECT 1 FROM {name} LIMIT 1")).first() for name in tables
    ):
        raise RuntimeError("Conversation privacy metadata must be preserved")
    from alembic import context
    from alembic.script import ScriptDirectory

    if context.get_context().opts["destination_rev"] != "0024":
        preflight(context, ScriptDirectory)
    for name in tables:
        op.drop_table(name)


def preflight(context, ScriptDirectory):
    conn = op.get_bind()
    if (
        conn.execute(
            sa.text("SELECT 1 FROM requests WHERE spoken_input IS NOT NULL LIMIT 1")
        ).first()
        or conn.execute(
            sa.text(
                "SELECT 1 FROM source_versions WHERE trust_class='spoken_unreviewed' OR endorses_id IS NOT NULL LIMIT 1"
            )
        ).first()
    ):
        raise RuntimeError("Preserve spoken history and endorsements. Restore a verified backup.")
    scripts = ScriptDirectory.from_config(context.config)
    crossed = {
        step.revision.revision
        for step in scripts._downgrade_revs(context.get_context().opts["destination_rev"], revision)
    }
    if "0023" in crossed:
        for table in ("history_records", "history_keys", "history_erasures"):
            if conn.execute(sa.text("SELECT 1 FROM " + table + " LIMIT 1")).first():
                raise RuntimeError("Private history cannot be discarded by downgrade")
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
