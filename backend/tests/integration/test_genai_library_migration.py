"""The 016 migration: the object library table, its constraints and RLS (T005)."""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import text

from tests.integration.migration_support import (
    alembic_against,
    scratch_database_at,
    templates_needed,
)

PARENT = "preflight_review_comments_v1"
REVISION = "genai_library_v1"


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "")


pytestmark = pytest.mark.skipif(
    "postgres" not in _database_url(),
    reason="the 016 migration needs PostgreSQL (RLS policies, JSONB); set DATABASE_URL",
)


templates_needed(PARENT)


@pytest.fixture(scope="module")
def scratch():
    with scratch_database_at(PARENT, "genai_lib_mig") as (engine, url):
        ids = {k: uuid.uuid4() for k in ("tenant", "photo", "cutout")}
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO tenants (id, name, slug, is_active, settings, created_at, updated_at)"
                    " VALUES (:tenant, 'Lib', 'lib-shop', true, CAST('{}' AS JSONB), now(), now())"
                ),
                ids,
            )
            conn.execute(text("SELECT set_config('app.current_tenant_id', :t, false)"),
                         {"t": str(ids["tenant"])})  # fmt: skip
            for key in ("photo", "cutout"):
                conn.execute(
                    text(
                        "INSERT INTO genai_assets (id, tenant_id, source, kind, storage_url,"
                        " content_type) VALUES (:asset, :tenant, 'upload', 'image',"
                        " '/uploads/generations/x/a.png', 'image/png')"
                    ),
                    {**ids, "asset": ids[key]},
                )
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids


def _set_tenant(conn, tenant) -> None:
    conn.execute(text("SELECT set_config('app.current_tenant_id', :t, false)"), {"t": str(tenant)})


def test_table_is_tenant_isolated(scratch):
    engine, _, _ = scratch
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class"
                " WHERE relname = 'genai_library_items'"
            )
        ).one()
        policy = conn.execute(
            text("SELECT count(*) FROM pg_policies WHERE tablename = 'genai_library_items'")
        ).scalar_one()
    assert row == (True, True)
    assert policy == 1


def test_insert_defaults_and_cutout_check(scratch):
    engine, _, ids = scratch
    item = uuid.uuid4()
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        conn.execute(
            text(
                "INSERT INTO genai_library_items (id, tenant_id, asset_id, cutout_asset_id, name)"
                " VALUES (:item, :tenant, :photo, :cutout, 'Phone')"
            ),
            {**ids, "item": item},
        )
        tags, index = conn.execute(
            text("SELECT tags, tags_index FROM genai_library_items WHERE id = :item"),
            {"item": item},
        ).one()
        assert (tags, index) == ([], "")
        with pytest.raises(Exception, match="ck_genai_library_items_cutout"):
            conn.execute(
                text("UPDATE genai_library_items SET cutout_asset_id = asset_id WHERE id = :item"),
                {"item": item},
            )


def test_downgrade_drops_the_table(scratch):
    engine, url, _ = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
        with engine.connect() as conn:
            exists = conn.execute(
                text("SELECT to_regclass('public.genai_library_items')")
            ).scalar_one()
        command.upgrade(config, REVISION)
    assert exists is None
