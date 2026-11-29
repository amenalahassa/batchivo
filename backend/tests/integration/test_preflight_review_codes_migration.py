"""The 014 migration on a database holding reviews (spec 014).

Existing parts keep their rows with no code; a code belongs to one part of a
review (partial unique index, NULLs allowed many times); the downgrade drops
the columns and keeps the rows.
"""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from tests.integration.migration_support import alembic_against, database_named, sync_url

PARENT = "preflight_sim_review_v1"
REVISION = "preflight_review_codes_v1"

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the 014 migration needs PostgreSQL; set DATABASE_URL",
)

PART = (
    "INSERT INTO preflight_review_parts (id, tenant_id, review_id, key, label, kind, placement,"
    " members, figures) VALUES (:id, :tenant, :review, :key, 'U', 'unit', 'assembly',"
    " CAST('[]' AS JSONB), CAST('{}' AS JSONB))"
)


@pytest.fixture(scope="module")
def scratch():
    base_url = os.environ["DATABASE_URL"]
    name = f"codes_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(
        sync_url(database_named(base_url, "postgres")), isolation_level="AUTOCOMMIT"
    )
    url = database_named(base_url, name)
    engine = None
    ids = {k: str(uuid.uuid4()) for k in ("tenant", "review", "a", "b")}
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
            conn.execute(
                text(
                    "INSERT INTO preflight_reviews (id, tenant_id, title) VALUES (:review, :tenant, 'R')"
                ),
                ids,
            )
            for key in ("a", "b"):
                conn.execute(text(PART), {**ids, "id": ids[key], "key": key})
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids
    finally:
        if engine is not None:
            engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_existing_parts_have_no_code(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT code, bodies::text FROM preflight_review_parts ORDER BY key")
        ).all()
        submodels = conn.execute(
            text("SELECT submodels::text FROM preflight_reviews WHERE id = :review"), ids
        ).scalar_one()
    assert rows == [(None, "[]"), (None, "[]")] and submodels == "[]"


def test_a_code_belongs_to_one_part(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        conn.execute(text("UPDATE preflight_review_parts SET code = 'PSV3-P01' WHERE id = :a"), ids)
        with pytest.raises(IntegrityError):
            conn.execute(
                text("UPDATE preflight_review_parts SET code = 'PSV3-P01' WHERE id = :b"), ids
            )
        conn.execute(text("UPDATE preflight_review_parts SET code = NULL"))


def test_downgrade_keeps_the_rows(scratch):
    engine, url, ids = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        columns = conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_name = 'preflight_review_parts' AND column_name = 'code'"
            )
        ).all()
        count = conn.execute(text("SELECT count(*) FROM preflight_review_parts")).scalar_one()
    assert columns == [] and count == 2
    with alembic_against(url) as config:
        command.upgrade(config, REVISION)
