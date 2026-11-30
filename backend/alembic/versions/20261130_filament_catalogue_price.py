"""Catalogue price per filament type; bill-of-materials lines by filament type (spec 017).

Creates ``filament_catalogue_prices``, tenant-scoped with forced row-level
security, and lets a ``model_materials`` line name a filament type instead of
a spool: ``spool_id`` becomes nullable, ``filament_type_id`` and
``catalogue_variant`` are added, and a CHECK keeps at least one of the two.

No existing row changes and no computed value moves: every existing line keeps
its spool, so its cost is derived exactly as before.

Downgrade deletes spool-less lines (they cannot satisfy NOT NULL again) and
logs how many.

Revision ID: filament_catalogue_price_v1
Revises: preflight_review_carry_over_v1
Create Date: 2026-11-30
"""

import logging

import sqlalchemy as sa
from alembic import op

revision = "filament_catalogue_price_v1"
down_revision = "preflight_review_carry_over_v1"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

TABLE = "filament_catalogue_prices"
TENANT_MATCHES = "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "filament_type_id",
            sa.Uuid(),
            sa.ForeignKey("filament_types.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("variant", sa.String(30), nullable=False, server_default="refill"),
        sa.Column("amount", sa.Numeric(12, 4), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("net_weight_grams", sa.Numeric(10, 2), nullable=True),
        sa.Column("source_name", sa.String(200), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("observed_at", sa.Date(), nullable=False),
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
        sa.CheckConstraint("amount > 0", name="ck_filament_catalogue_prices_amount_positive"),
        sa.CheckConstraint(
            "unit IN ('per_spool', 'per_kg')", name="ck_filament_catalogue_prices_unit"
        ),
        sa.CheckConstraint(
            "unit <> 'per_spool' OR (net_weight_grams IS NOT NULL AND net_weight_grams > 0)",
            name="ck_filament_catalogue_prices_spool_weight",
        ),
        sa.CheckConstraint(
            "provenance IN ('observed', 'assumed', 'policy', 'measured')",
            name="ck_filament_catalogue_prices_provenance",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_filament_catalogue_prices_period",
        ),
    )
    op.create_index("ix_filament_catalogue_prices_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_filament_catalogue_prices_filament_type_id", TABLE, ["filament_type_id"])
    op.create_index(
        "ix_filament_catalogue_prices_lookup",
        TABLE,
        ["tenant_id", "filament_type_id", "variant", "effective_from"],
    )
    op.create_index(
        "uq_filament_catalogue_prices_current",
        TABLE,
        ["tenant_id", "filament_type_id", "variant"],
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

    with op.batch_alter_table("model_materials") as batch:
        batch.alter_column("spool_id", existing_type=sa.Uuid(), nullable=True)
        batch.add_column(sa.Column("filament_type_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("catalogue_variant", sa.String(30), nullable=True))
        batch.create_foreign_key(
            "fk_model_materials_filament_type_id",
            "filament_types",
            ["filament_type_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_check_constraint(
            "ck_model_materials_spool_or_filament_type",
            "spool_id IS NOT NULL OR filament_type_id IS NOT NULL",
        )
    op.create_index("ix_model_materials_filament_type_id", "model_materials", ["filament_type_id"])


def downgrade() -> None:
    bind = op.get_bind()
    removed = bind.execute(sa.text("DELETE FROM model_materials WHERE spool_id IS NULL")).rowcount
    logger.warning(
        "filament_catalogue_price_v1 downgrade: removed %s bill-of-materials line(s) "
        "that named a filament type and no spool",
        removed,
    )
    op.drop_index("ix_model_materials_filament_type_id", table_name="model_materials")
    with op.batch_alter_table("model_materials") as batch:
        batch.drop_constraint("ck_model_materials_spool_or_filament_type", type_="check")
        batch.drop_constraint("fk_model_materials_filament_type_id", type_="foreignkey")
        batch.drop_column("catalogue_variant")
        batch.drop_column("filament_type_id")
        batch.alter_column("spool_id", existing_type=sa.Uuid(), nullable=False)

    if bind.dialect.name == "postgresql":
        op.execute(f"DROP POLICY IF EXISTS {TABLE}_tenant_isolation ON {TABLE}")
    op.drop_table(TABLE)
