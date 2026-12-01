"""Plates per run on a model; recurring business costs absorbed into overhead (spec 018).

Adds ``models.plates_per_run`` (integer, at least one, default one), so the
per-plate labor of a multi-plate item is charged once per plate of its run.
Every existing model gets one, which is exactly how it was costed before: no
computed value moves.

Creates ``recurring_costs``, tenant-scoped with forced row-level security:
effective-dated versions of a subscription or licence, whose monthly sum joins
the overhead pool absorbed per machine-hour. The table starts empty, so no
cost moves until an operator records one.

Revision ID: labour_plates_recurring_costs_v1
Revises: merge_idea_tasks_catalogue_v1
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op

revision = "labour_plates_recurring_costs_v1"
down_revision = "merge_idea_tasks_catalogue_v1"
branch_labels = None
depends_on = None

TABLE = "recurring_costs"
TENANT_MATCHES = "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"

    with op.batch_alter_table("models") as batch:
        batch.add_column(
            sa.Column(
                "plates_per_run",
                sa.Integer(),
                nullable=False,
                server_default="1",
                comment="Plates one run of this item takes; multiplies per-plate labor (spec 018)",
            )
        )
        batch.create_check_constraint("check_model_plates_per_run_positive", "plates_per_run >= 1")

    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("series_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("amount", sa.Numeric(12, 4), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("provenance", sa.String(20), nullable=False, server_default="observed"),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount > 0", name="ck_recurring_costs_amount_positive"),
        sa.CheckConstraint("period IN ('monthly', 'yearly')", name="ck_recurring_costs_period"),
        sa.CheckConstraint(
            "provenance IN ('observed', 'assumed', 'policy')",
            name="ck_recurring_costs_provenance",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_recurring_costs_effective_period",
        ),
    )
    op.create_index("ix_recurring_costs_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_recurring_costs_series_id", TABLE, ["series_id"])
    op.create_index("ix_recurring_costs_lookup", TABLE, ["tenant_id", "effective_from"])
    op.create_index(
        "uq_recurring_costs_current",
        TABLE,
        ["tenant_id", "series_id"],
        unique=True,
        postgresql_where=sa.text("superseded_at IS NULL"),
        sqlite_where=sa.text("superseded_at IS NULL"),
    )
    if is_pg:
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {TABLE}_tenant_isolation ON {TABLE} "
            f"USING ({TENANT_MATCHES}) WITH CHECK ({TENANT_MATCHES})"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"DROP POLICY IF EXISTS {TABLE}_tenant_isolation ON {TABLE}")
    op.drop_table(TABLE)
    with op.batch_alter_table("models") as batch:
        batch.drop_constraint("check_model_plates_per_run_positive", type_="check")
        batch.drop_column("plates_per_run")
