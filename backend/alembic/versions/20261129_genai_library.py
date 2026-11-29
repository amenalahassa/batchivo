"""Object library of the generative AI layer (feature 016).

Creates ``genai_library_items``: a named, described and tagged reference to one stored
image (``genai_assets``) with an optional cut-out. Tenant-scoped with forced row-level
security. No existing row changes.

Revision ID: genai_library_v1
Revises: preflight_review_comments_v1
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "genai_library_v1"
down_revision = "preflight_review_comments_v1"
branch_labels = None
depends_on = None

TABLE = "genai_library_items"
TENANT_MATCHES = "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    json_type = postgresql.JSONB() if is_pg else sa.JSON()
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
            "asset_id",
            sa.Uuid(),
            sa.ForeignKey("genai_assets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cutout_asset_id",
            sa.Uuid(),
            sa.ForeignKey("genai_assets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tags", json_type, nullable=False, server_default="[]"),
        sa.Column("tags_index", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("tenant_id", "asset_id", name="uq_genai_library_items_asset"),
        sa.CheckConstraint(
            "cutout_asset_id IS NULL OR cutout_asset_id <> asset_id",
            name="ck_genai_library_items_cutout",
        ),
    )
    op.create_index("ix_genai_library_items_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_genai_library_items_asset_id", TABLE, ["asset_id"])
    op.create_index("ix_genai_library_items_tenant_created", TABLE, ["tenant_id", "created_at"])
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
