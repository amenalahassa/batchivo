"""Preflight simulation in the review: videos, video-time anchors and replies, notes (013).

Adds ``preflight_review_videos`` (tenant-scoped, row-level security enabled,
forced, one ``_tenant_isolation`` policy). Adds nullable columns: the review's
simulation report, and a video and a time on anchors and on events. The anchor
target check becomes "exactly one of part, plate, video"; items accept the
kind ``note``. Existing rows are untouched: they already satisfy the new checks.

The events immutability trigger is unchanged: the new event columns are set at
insert only, and adding a column fires no row trigger.

Revision ID: preflight_sim_review_v1
Revises: preflight_review_v1
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "preflight_sim_review_v1"
down_revision = "preflight_review_v1"
branch_labels = None
depends_on = None

TABLE = "preflight_review_videos"
TENANT_MATCHES = "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"
TIME_CHECK = "time_s IS NULL OR (video_id IS NOT NULL AND time_s >= 0)"


def _video_fk() -> sa.Column:
    return sa.Column(
        "video_id",
        sa.Uuid(),
        sa.ForeignKey(f"{TABLE}.id", ondelete="CASCADE"),
        nullable=True,
    )


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    json_type = postgresql.JSONB() if is_pg else sa.JSON()
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "review_id",
            sa.Uuid(),
            sa.ForeignKey("preflight_reviews.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("variant", sa.String(64), nullable=True),
        sa.Column("variant_label", sa.String(200), nullable=True),
        sa.Column("scenario", sa.String(64), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_url", sa.String(500), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("poster_url", sa.String(500), nullable=True),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("fps", sa.Float(), nullable=True),
        sa.Column("camera", json_type, nullable=True),
        sa.Column("results", json_type, nullable=False, server_default=sa.text("'{}'")),
        sa.Column("events", json_type, nullable=False, server_default=sa.text("'[]'")),
        sa.Column("fea", json_type, nullable=False, server_default=sa.text("'[]'")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("review_id", "key", name="uq_preflight_review_videos_key"),
        sa.CheckConstraint(
            "duration_s IS NULL OR duration_s >= 0", name="ck_preflight_review_videos_duration"
        ),
    )
    op.add_column("preflight_reviews", sa.Column("sim_report_md", sa.Text(), nullable=True))
    for table in ("preflight_review_anchors", "preflight_review_events"):
        op.add_column(table, _video_fk())
        op.add_column(table, sa.Column("time_s", sa.Float(), nullable=True))
    if not is_pg:
        return
    op.drop_constraint("ck_preflight_review_anchors_target", "preflight_review_anchors")
    op.create_check_constraint(
        "ck_preflight_review_anchors_target",
        "preflight_review_anchors",
        "num_nonnulls(part_id, plate_id, video_id) = 1",
    )
    op.create_check_constraint(
        "ck_preflight_review_anchors_time", "preflight_review_anchors", TIME_CHECK
    )
    op.create_check_constraint(
        "ck_preflight_review_events_time", "preflight_review_events", TIME_CHECK
    )
    op.drop_constraint("ck_preflight_review_items_kind", "preflight_review_items")
    op.create_check_constraint(
        "ck_preflight_review_items_kind",
        "preflight_review_items",
        "kind IN ('finding', 'suggestion', 'question', 'note')",
    )
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {TABLE}_tenant_isolation ON {TABLE} "
        f"USING ({TENANT_MATCHES}) WITH CHECK ({TENANT_MATCHES})"
    )


def downgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    # What 012 cannot hold goes: notes (their events cascade) and video anchors.
    op.execute("DELETE FROM preflight_review_items WHERE kind = 'note'")
    op.execute("DELETE FROM preflight_review_anchors WHERE video_id IS NOT NULL")
    if is_pg:
        op.drop_constraint("ck_preflight_review_items_kind", "preflight_review_items")
        op.create_check_constraint(
            "ck_preflight_review_items_kind",
            "preflight_review_items",
            "kind IN ('finding', 'suggestion', 'question')",
        )
        op.drop_constraint("ck_preflight_review_events_time", "preflight_review_events")
        op.drop_constraint("ck_preflight_review_anchors_time", "preflight_review_anchors")
        op.drop_constraint("ck_preflight_review_anchors_target", "preflight_review_anchors")
        op.create_check_constraint(
            "ck_preflight_review_anchors_target",
            "preflight_review_anchors",
            "(part_id IS NULL) <> (plate_id IS NULL)",
        )
        op.execute(f"DROP POLICY IF EXISTS {TABLE}_tenant_isolation ON {TABLE}")
    for table in ("preflight_review_events", "preflight_review_anchors"):
        op.drop_column(table, "time_s")
        op.drop_column(table, "video_id")
    op.drop_column("preflight_reviews", "sim_report_md")
    op.drop_table(TABLE)
