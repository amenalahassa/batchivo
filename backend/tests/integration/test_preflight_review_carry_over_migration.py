"""The carry-over migration on a database holding reviews.

Existing reviews take over nothing and existing rows are not carried; deleting a
review a later one took over sets ``previous_review_id`` to NULL; the downgrade
drops the columns and keeps the rows.
"""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, text

from tests.integration.migration_support import alembic_against, database_named, sync_url

PARENT = "genai_library_v1"
REVISION = "preflight_review_carry_over_v1"

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the carry-over migration needs PostgreSQL; set DATABASE_URL",
)

PART = (
    "INSERT INTO preflight_review_parts (id, tenant_id, review_id, key, label, kind, placement,"
    " members, figures) VALUES (:id, :tenant, :review, 'a', 'U', 'unit', 'assembly',"
    " CAST('[]' AS JSONB), CAST('{}' AS JSONB))"
)
REVIEW = "INSERT INTO preflight_reviews (id, tenant_id, title) VALUES (:id, :tenant, 'R')"


@pytest.fixture(scope="module")
def scratch():
    base_url = os.environ["DATABASE_URL"]
    name = f"carry_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(
        sync_url(database_named(base_url, "postgres")), isolation_level="AUTOCOMMIT"
    )
    url = database_named(base_url, name)
    engine = None
    ids = {k: str(uuid.uuid4()) for k in ("tenant", "review", "later", "part")}
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
        engine = create_engine(sync_url(url), isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
        with alembic_against(url) as config:
            command.upgrade(config, PARENT)
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO tenants (id, name, slug, is_active, settings, created_at,"
                    " updated_at) VALUES (:tenant, 'Mig', :slug, true, CAST('{}' AS JSONB),"
                    " now(), now())"
                ),
                {**ids, "slug": f"mig-{uuid.uuid4().hex[:6]}"},
            )
            conn.execute(text(REVIEW), {**ids, "id": ids["review"]})
            conn.execute(text(PART), {**ids, "id": ids["part"]})
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids
    finally:
        if engine is not None:
            engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_existing_rows_are_not_carried(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        carried = conn.execute(text("SELECT carried FROM preflight_review_parts")).scalar_one()
        previous = conn.execute(
            text("SELECT previous_review_id FROM preflight_reviews WHERE id = :review"), ids
        ).scalar_one()
    assert carried is False and previous is None


def test_deleting_the_source_keeps_the_later_review(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        conn.execute(text(REVIEW), {**ids, "id": ids["later"]})
        conn.execute(
            text("UPDATE preflight_reviews SET previous_review_id = :review WHERE id = :later"),
            ids,
        )
        conn.execute(text("DELETE FROM preflight_reviews WHERE id = :review"), ids)
        previous = conn.execute(
            text("SELECT previous_review_id FROM preflight_reviews WHERE id = :later"), ids
        ).scalar_one()
    assert previous is None


def test_downgrade_keeps_the_rows(scratch):
    engine, url, _ = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        columns = conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns"
                " WHERE column_name IN ('carried', 'previous_review_id')"
                " AND table_name LIKE 'preflight_review%'"
            )
        ).all()
        count = conn.execute(text("SELECT count(*) FROM preflight_reviews")).scalar_one()
    assert columns == [] and count == 1
    with alembic_against(url) as config:
        command.upgrade(config, REVISION)
