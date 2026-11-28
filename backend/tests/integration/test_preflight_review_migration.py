"""The 012 migration on a database that already holds data (spec 012).

The migration only adds tables: rows already there must come through untouched.
The new tables carry row-level security, the events refuse edits, and the
downgrade removes everything 012 added.

Synchronous, like the other migration suites (psycopg async cannot run on
Windows' default event loop).
"""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from tests.integration.migration_support import alembic_against, database_named, sync_url

PARENT = "preflight_v1"
REVISION = "preflight_review_v1"
NEW_TABLES = (
    "preflight_reviews",
    "preflight_review_parts",
    "preflight_review_slice_files",
    "preflight_review_plates",
    "preflight_review_items",
    "preflight_review_anchors",
    "preflight_review_events",
)

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the 012 migration needs PostgreSQL (RLS policies, triggers); set DATABASE_URL",
)


@pytest.fixture(scope="module")
def scratch():
    base_url = os.environ["DATABASE_URL"]
    name = f"review_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(
        sync_url(database_named(base_url, "postgres")), isolation_level="AUTOCOMMIT"
    )
    url = database_named(base_url, name)
    engine = None
    ids = {"tenant": str(uuid.uuid4())}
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
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids
    finally:
        if engine is not None:
            engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_existing_rows_are_untouched(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        name = conn.execute(text("SELECT name FROM tenants WHERE id = :tenant"), ids).scalar_one()
    assert name == "Mig"


def test_new_tables_have_rls_and_a_policy(scratch):
    engine, _, _ = scratch
    with engine.connect() as conn:
        for table in NEW_TABLES:
            enabled, forced = conn.execute(
                text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"),
                {"t": table},
            ).one()
            assert enabled and forced, table
            policies = (
                conn.execute(
                    text("SELECT policyname FROM pg_policies WHERE tablename = :t"), {"t": table}
                )
                .scalars()
                .all()
            )
            assert policies == [f"{table}_tenant_isolation"], table


def test_events_refuse_edits(scratch):
    engine, _, ids = scratch
    row = {**ids, **{k: str(uuid.uuid4()) for k in ("review", "item", "event")}}
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO preflight_reviews (id, tenant_id, title)"
                " VALUES (:review, :tenant, 'R')"
            ),
            row,
        )
        conn.execute(
            text(
                "INSERT INTO preflight_review_items (id, tenant_id, review_id, kind, number, title,"
                " rule_ids, answers) VALUES (:item, :tenant, :review, 'finding', 1, 'F',"
                " CAST('[]' AS JSONB), CAST('[]' AS JSONB))"
            ),
            row,
        )
        conn.execute(
            text(
                "INSERT INTO preflight_review_events (id, tenant_id, review_id, item_id, kind,"
                " body) VALUES (:event, :tenant, :review, :item, 'comment', 'ok')"
            ),
            row,
        )
        with pytest.raises(DBAPIError, match="immutable"):
            conn.execute(
                text("UPDATE preflight_review_events SET body = 'changed' WHERE id = :event"), row
            )
        with pytest.raises(DBAPIError):
            conn.execute(
                text(
                    "INSERT INTO preflight_review_events (id, tenant_id, review_id, item_id, kind)"
                    " VALUES (:id, :tenant, :review, :item, 'comment')"
                ),
                {**row, "id": str(uuid.uuid4())},
            )


def test_downgrade_removes_the_tables(scratch):
    engine, url, ids = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        left = (
            conn.execute(
                text("SELECT tablename FROM pg_tables WHERE tablename LIKE 'preflight_review%'")
            )
            .scalars()
            .all()
        )
        assert left == []
        assert conn.execute(text("SELECT count(*) FROM tenants")).scalar_one() == 1
    with alembic_against(url) as config:
        command.upgrade(config, REVISION)
