"""Preflight visual reviews: reviews, parts, sliced files, plates, items, anchors, events (012).

Creates seven tenant-scoped tables with row-level security (enabled, forced,
one ``<table>_tenant_isolation`` policy each). ``preflight_review_events`` is
guarded by an immutability trigger: a reply or a decision is never edited; the
one change allowed is ON DELETE SET NULL clearing the author of a deleted user.
No existing table or row changes.

Revision ID: preflight_review_v1
Revises: preflight_v1
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "preflight_review_v1"
down_revision = "preflight_v1"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "preflight_reviews",
    "preflight_review_parts",
    "preflight_review_slice_files",
    "preflight_review_plates",
    "preflight_review_items",
    "preflight_review_anchors",
    "preflight_review_events",
)
TENANT_MATCHES = "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"

EVENT_TRIGGER = (
    "CREATE OR REPLACE FUNCTION preflight_review_events_immutable() RETURNS trigger AS $$ "
    "BEGIN "
    "IF NEW.author_user_id IS NULL "
    "AND (to_jsonb(NEW) - 'author_user_id') = (to_jsonb(OLD) - 'author_user_id') "
    "THEN RETURN NEW; END IF; "
    "RAISE EXCEPTION 'preflight review events are immutable'; END; $$ LANGUAGE plpgsql",
    "CREATE TRIGGER trg_preflight_review_events_immutable BEFORE UPDATE "
    "ON preflight_review_events FOR EACH ROW EXECUTE FUNCTION preflight_review_events_immutable()",
)


def _base() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def _review() -> sa.Column:
    return sa.Column(
        "review_id",
        sa.Uuid(),
        sa.ForeignKey("preflight_reviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def _user(name: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _create_tables(json_type) -> None:
    op.create_table(
        "preflight_reviews",
        *_base(),
        sa.Column("idea_id", sa.Uuid(), sa.ForeignKey("ideas.id", ondelete="SET NULL")),
        sa.Column("model_id", sa.Uuid(), sa.ForeignKey("models.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("source_label", sa.String(300)),
        sa.Column("summary", sa.Text()),
        sa.Column("report_md", sa.Text()),
        _user("created_by_user_id"),
    )
    op.create_index(
        "ix_preflight_reviews_tenant_idea", "preflight_reviews", ["tenant_id", "idea_id"]
    )
    op.create_index(
        "ix_preflight_reviews_tenant_created", "preflight_reviews", ["tenant_id", "created_at"]
    )

    op.create_table(
        "preflight_review_parts",
        *_base(),
        _review(),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("placement", sa.String(12), nullable=False),
        sa.Column("members", json_type, nullable=False),
        sa.Column("figures", json_type, nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_url", sa.String(500)),
        sa.Column("original_filename", sa.String(255)),
        sa.Column("file_size", sa.Integer()),
        sa.UniqueConstraint("review_id", "key", name="uq_preflight_review_parts_key"),
        sa.CheckConstraint("kind IN ('unit', 'part')", name="ck_preflight_review_parts_kind"),
        sa.CheckConstraint(
            "placement IN ('assembly', 'standalone')", name="ck_preflight_review_parts_placement"
        ),
    )

    op.create_table(
        "preflight_review_slice_files",
        *_base(),
        _review(),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("variant", sa.String(64)),
        sa.Column("slicer", sa.String(100)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_url", sa.String(500), nullable=False),
        sa.Column("original_filename", sa.String(255)),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.UniqueConstraint("review_id", "key", name="uq_preflight_review_slice_files_key"),
    )

    op.create_table(
        "preflight_review_plates",
        *_base(),
        _review(),
        sa.Column(
            "slice_file_id",
            sa.Uuid(),
            sa.ForeignKey("preflight_review_slice_files.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("plate_index", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("print_time_s", sa.Integer()),
        sa.Column("weight_g", sa.Float()),
        sa.Column("support_used", sa.Boolean()),
        sa.Column("layer_count", sa.Integer()),
        sa.Column("max_z_mm", sa.Float()),
        sa.Column("warnings", json_type, nullable=False),
        sa.Column("objects", json_type, nullable=False),
        sa.Column("image_url", sa.String(500)),
        sa.UniqueConstraint("review_id", "key", name="uq_preflight_review_plates_key"),
        sa.CheckConstraint("plate_index >= 1", name="ck_preflight_review_plates_index"),
    )

    op.create_table(
        "preflight_review_items",
        *_base(),
        _review(),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("severity", sa.String(8)),
        sa.Column("rule_ids", json_type, nullable=False),
        sa.Column("measured_value", sa.String(500)),
        sa.Column("answers", json_type, nullable=False),
        sa.Column("status", sa.String(8), nullable=False, server_default="open"),
        sa.Column("status_at", sa.DateTime(timezone=True)),
        _user("status_by_user_id"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("review_id", "kind", "number", name="uq_preflight_review_items_number"),
        sa.CheckConstraint(
            "kind IN ('finding', 'suggestion', 'question')", name="ck_preflight_review_items_kind"
        ),
        sa.CheckConstraint(
            "severity IS NULL OR severity IN ('blocking', 'high', 'medium', 'low', 'info')",
            name="ck_preflight_review_items_severity",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'accepted', 'rejected')", name="ck_preflight_review_items_status"
        ),
        sa.CheckConstraint("number >= 1", name="ck_preflight_review_items_number"),
    )

    op.create_table(
        "preflight_review_anchors",
        *_base(),
        _review(),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("preflight_review_items.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "part_id", sa.Uuid(), sa.ForeignKey("preflight_review_parts.id", ondelete="CASCADE")
        ),
        sa.Column(
            "plate_id", sa.Uuid(), sa.ForeignKey("preflight_review_plates.id", ondelete="CASCADE")
        ),
        sa.Column("position", json_type),
        sa.Column("normal", json_type),
        sa.Column("object_name", sa.String(255)),
        sa.Column("layer", sa.Integer()),
        sa.Column("label", sa.String(200)),
        sa.CheckConstraint(
            "(part_id IS NULL) <> (plate_id IS NULL)", name="ck_preflight_review_anchors_target"
        ),
        sa.CheckConstraint("layer IS NULL OR layer >= 1", name="ck_preflight_review_anchors_layer"),
    )

    op.create_table(
        "preflight_review_events",
        *_base(),
        _review(),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("preflight_review_items.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("status_from", sa.String(8)),
        sa.Column("status_to", sa.String(8)),
        _user("author_user_id"),
        sa.Column("source", sa.String(8), nullable=False, server_default="app"),
        sa.CheckConstraint(
            "kind IN ('comment', 'decision')", name="ck_preflight_review_events_kind"
        ),
        sa.CheckConstraint("source IN ('app', 'agent')", name="ck_preflight_review_events_source"),
        sa.CheckConstraint(
            "(kind = 'decision' AND status_to IS NOT NULL) "
            "OR (kind = 'comment' AND status_to IS NULL AND body IS NOT NULL)",
            name="ck_preflight_review_events_shape",
        ),
    )
    op.create_index(
        "ix_preflight_review_events_review_created",
        "preflight_review_events",
        ["tenant_id", "review_id", "created_at"],
    )


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    _create_tables(postgresql.JSONB() if is_pg else sa.JSON())
    if is_pg:
        for statement in EVENT_TRIGGER:
            op.execute(statement)
        for table in NEW_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"CREATE POLICY {table}_tenant_isolation ON {table} "
                f"USING ({TENANT_MATCHES}) WITH CHECK ({TENANT_MATCHES})"
            )


def downgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    if is_pg:
        for table in NEW_TABLES:
            op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
    for table in reversed(NEW_TABLES):
        op.drop_table(table)
    if is_pg:
        op.execute("DROP FUNCTION IF EXISTS preflight_review_events_immutable()")
