"""Separate unreviewed speech from reviewed assertions without relabelling old rows."""

import sqlalchemy as sa
from alembic import context, op
from alembic.script import ScriptDirectory

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def trust(batch, spoken):
    values = "'user_explicit', 'model_generated', 'imported_untrusted'"
    if spoken:
        values += ", 'spoken_unreviewed'"
    batch.drop_constraint("source_trust_allowed", type_="check")
    batch.create_check_constraint("source_trust_allowed", f"trust_class IN ({values})")


def upgrade():
    op.add_column("requests", sa.Column("spoken_input", sa.JSON(none_as_null=True), nullable=True))
    with op.batch_alter_table("source_versions") as batch:
        trust(batch, True)
        batch.add_column(sa.Column("endorses_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            "spoken_endorsement_scope",
            "source_versions",
            ["owner_id", "scope_id", "endorses_id"],
            ["owner_id", "scope_id", "id"],
        )


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError("Check spoken evidence before downgrade")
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
    with op.batch_alter_table("source_versions") as batch:
        batch.drop_constraint("spoken_endorsement_scope", type_="foreignkey")
        batch.drop_column("endorses_id")
        trust(batch, False)
    op.drop_column("requests", "spoken_input")
