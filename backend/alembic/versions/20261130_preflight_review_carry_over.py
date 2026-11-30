"""A Preflight review takes over what the previous review of its idea or model had.

Adds nullable / defaulted columns only: the review it took over
(``previous_review_id``, set to NULL when that review is deleted) and, on parts,
sliced files and videos, ``carried``: the row came from that review and was not
supplied again by this one. A carried row shares its stored files with the row
it came from; a file is removed from storage only when no row references it.
No new table, so row-level security is unchanged; existing rows are not carried.

Revision ID: preflight_review_carry_over_v1
Revises: genai_library_v1
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op

revision = "preflight_review_carry_over_v1"
down_revision = "genai_library_v1"
branch_labels = None
depends_on = None

FK = "fk_preflight_reviews_previous_review_id"
INDEX = "ix_preflight_reviews_previous_review_id"
CARRIED = ("preflight_review_parts", "preflight_review_slice_files", "preflight_review_videos")


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    op.add_column("preflight_reviews", sa.Column("previous_review_id", sa.Uuid(), nullable=True))
    if is_pg:
        op.create_foreign_key(
            FK,
            "preflight_reviews",
            "preflight_reviews",
            ["previous_review_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index(INDEX, "preflight_reviews", ["previous_review_id"])
    for table in CARRIED:
        op.add_column(
            table,
            sa.Column("carried", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    for table in CARRIED:
        op.drop_column(table, "carried")
    op.drop_index(INDEX, table_name="preflight_reviews")
    if is_pg:
        op.drop_constraint(FK, "preflight_reviews", type_="foreignkey")
    op.drop_column("preflight_reviews", "previous_review_id")
