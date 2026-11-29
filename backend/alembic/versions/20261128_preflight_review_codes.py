"""Names and codes in the Preflight review: model, sub-models, pieces, bodies (014).

Adds nullable columns only: the review's model code and name and its sub-models,
and each part's code, name, sub-model code and bodies. A partial unique index
keeps a code to one part of a review. No new table, so row-level security is
unchanged; existing rows keep NULL codes and empty lists.

Revision ID: preflight_review_codes_v1
Revises: preflight_sim_review_v1
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "preflight_review_codes_v1"
down_revision = "preflight_sim_review_v1"
branch_labels = None
depends_on = None

INDEX = "uq_preflight_review_parts_code"


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    json_type = postgresql.JSONB() if is_pg else sa.JSON()
    op.add_column("preflight_reviews", sa.Column("model_code", sa.String(6), nullable=True))
    op.add_column("preflight_reviews", sa.Column("model_name", sa.String(200), nullable=True))
    op.add_column(
        "preflight_reviews",
        sa.Column("submodels", json_type, nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column("preflight_review_parts", sa.Column("code", sa.String(32), nullable=True))
    op.add_column("preflight_review_parts", sa.Column("name", sa.String(300), nullable=True))
    op.add_column(
        "preflight_review_parts", sa.Column("submodel_code", sa.String(32), nullable=True)
    )
    op.add_column(
        "preflight_review_parts",
        sa.Column("bodies", json_type, nullable=False, server_default=sa.text("'[]'")),
    )
    op.create_index(
        INDEX,
        "preflight_review_parts",
        ["review_id", "code"],
        unique=True,
        postgresql_where=sa.text("code IS NOT NULL"),
        sqlite_where=sa.text("code IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name="preflight_review_parts")
    for column in ("bodies", "submodel_code", "name", "code"):
        op.drop_column("preflight_review_parts", column)
    for column in ("submodels", "model_name", "model_code"):
        op.drop_column("preflight_reviews", column)
