"""Operator comments on pieces, plates and sketches in the Preflight review (015).

An anchor may now carry a Preflight code (``PSV3-P03.2:col``) and may sit on a
sketch of the review's idea (an idea entry), at a point of the image. An anchor
holding only a code (a sub-model, say) has no other target. No new table, so
row-level security is unchanged; existing anchors keep their single target.

Revision ID: preflight_review_comments_v1
Revises: preflight_review_codes_v1
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "preflight_review_comments_v1"
down_revision = "preflight_review_codes_v1"
branch_labels = None
depends_on = None

TABLE = "preflight_review_anchors"
TARGET = "ck_preflight_review_anchors_target"
TARGETS = "num_nonnulls(part_id, plate_id, video_id, sketch_entry_id)"
NEW_CHECK = f"{TARGETS} = 1 OR ({TARGETS} = 0 AND code IS NOT NULL)"
OLD_CHECK = "num_nonnulls(part_id, plate_id, video_id) = 1"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("code", sa.String(40), nullable=True))
    op.add_column(
        TABLE,
        sa.Column(
            "sketch_entry_id",
            sa.Uuid(),
            sa.ForeignKey("idea_entries.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_preflight_review_anchors_sketch_entry_id", TABLE, ["sketch_entry_id"])
    if op.get_bind().dialect.name != "postgresql":
        return
    op.drop_constraint(TARGET, TABLE)
    op.create_check_constraint(TARGET, TABLE, NEW_CHECK)


def downgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    # What 014 cannot hold goes: sketch anchors and anchors holding only a code.
    op.execute(
        f"DELETE FROM {TABLE} WHERE sketch_entry_id IS NOT NULL "
        "OR (part_id IS NULL AND plate_id IS NULL AND video_id IS NULL)"
    )
    if is_pg:
        op.drop_constraint(TARGET, TABLE)
        op.create_check_constraint(TARGET, TABLE, OLD_CHECK)
    op.drop_index("ix_preflight_review_anchors_sketch_entry_id", table_name=TABLE)
    op.drop_column(TABLE, "sketch_entry_id")
    op.drop_column(TABLE, "code")
