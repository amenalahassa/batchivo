"""The 013 migration on a database holding 012 reviews (spec 013).

012 rows come through untouched; the videos table carries row-level security;
the new checks hold (one target per anchor, a time only with a video); the
downgrade removes notes and video anchors and restores 012.

Synchronous, like the other migration suites.
"""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from tests.integration.migration_support import alembic_against, database_named, sync_url

PARENT = "preflight_review_v1"
REVISION = "preflight_sim_review_v1"

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the 013 migration needs PostgreSQL (RLS policies, checks); set DATABASE_URL",
)

SEED = (
    "INSERT INTO tenants (id, name, slug, is_active, settings, created_at, updated_at)"
    " VALUES (:tenant, 'Mig', :slug, true, CAST('{}' AS JSONB), now(), now())",
    "INSERT INTO preflight_reviews (id, tenant_id, title) VALUES (:review, :tenant, 'R')",
    "INSERT INTO preflight_review_parts (id, tenant_id, review_id, key, label, kind, placement,"
    " members, figures) VALUES (:part, :tenant, :review, 'u', 'U', 'unit', 'assembly',"
    " CAST('[]' AS JSONB), CAST('{}' AS JSONB))",
    "INSERT INTO preflight_review_items (id, tenant_id, review_id, kind, number, title,"
    " rule_ids, answers) VALUES (:item, :tenant, :review, 'finding', 1, 'F',"
    " CAST('[]' AS JSONB), CAST('[]' AS JSONB))",
    "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id, part_id)"
    " VALUES (:anchor, :tenant, :review, :item, :part)",
    "INSERT INTO preflight_review_events (id, tenant_id, review_id, item_id, kind, body)"
    " VALUES (:event, :tenant, :review, :item, 'comment', 'before 013')",
)


@pytest.fixture(scope="module")
def scratch():
    base_url = os.environ["DATABASE_URL"]
    name = f"simrev_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(
        sync_url(database_named(base_url, "postgres")), isolation_level="AUTOCOMMIT"
    )
    url = database_named(base_url, name)
    engine = None
    ids = {k: str(uuid.uuid4()) for k in ("tenant", "review", "part", "item", "anchor", "event")}
    ids["slug"] = f"mig-{uuid.uuid4().hex[:6]}"
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
        engine = create_engine(sync_url(url), isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
        with alembic_against(url) as config:
            command.upgrade(config, PARENT)
        with engine.connect() as conn:
            for statement in SEED:
                conn.execute(text(statement), ids)
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids
    finally:
        if engine is not None:
            engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_012_rows_are_untouched(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        body = conn.execute(
            text("SELECT body FROM preflight_review_events WHERE id = :event"), ids
        ).scalar_one()
        anchor = conn.execute(
            text(
                "SELECT part_id::text, video_id, time_s FROM preflight_review_anchors"
                " WHERE id = :anchor"
            ),
            ids,
        ).one()
    assert body == "before 013"
    assert anchor == (ids["part"], None, None)


def test_videos_have_rls_and_a_policy(scratch):
    engine, _, _ = scratch
    with engine.connect() as conn:
        enabled, forced = conn.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class"
                " WHERE relname = 'preflight_review_videos'"
            )
        ).one()
        policies = (
            conn.execute(
                text(
                    "SELECT policyname FROM pg_policies WHERE tablename = 'preflight_review_videos'"
                )
            )
            .scalars()
            .all()
        )
    assert enabled and forced
    assert policies == ["preflight_review_videos_tenant_isolation"]


def test_new_checks_hold(scratch):
    engine, _, ids = scratch
    row = {**ids, "video": str(uuid.uuid4()), "id": str(uuid.uuid4())}
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO preflight_review_videos (id, tenant_id, review_id, key, label,"
                " file_url, file_size) VALUES (:video, :tenant, :review, 'v', 'V', '/x', 1)"
            ),
            row,
        )
        conn.execute(
            text(
                "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id,"
                " video_id, time_s) VALUES (:id, :tenant, :review, :item, :video, 1.5)"
            ),
            row,
        )
        bad = (
            # two targets
            "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id, part_id,"
            " video_id) VALUES (:new, :tenant, :review, :item, :part, :video)",
            # a time without a video
            "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id, part_id,"
            " time_s) VALUES (:new, :tenant, :review, :item, :part, 1)",
            # a negative time on a reply
            "INSERT INTO preflight_review_events (id, tenant_id, review_id, item_id, kind, body,"
            " video_id, time_s) VALUES (:new, :tenant, :review, :item, 'comment', 'x', :video, -1)",
        )
        for statement in bad:
            with pytest.raises(DBAPIError):
                conn.execute(text(statement), {**row, "new": str(uuid.uuid4())})
        conn.execute(
            text(
                "INSERT INTO preflight_review_items (id, tenant_id, review_id, kind, number,"
                " title, rule_ids, answers) VALUES (:new, :tenant, :review, 'note', 1, 'N',"
                " CAST('[]' AS JSONB), CAST('[]' AS JSONB))"
            ),
            {**row, "new": str(uuid.uuid4())},
        )


def test_downgrade_restores_012(scratch):
    engine, url, ids = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        tables = (
            conn.execute(
                text("SELECT tablename FROM pg_tables WHERE tablename = 'preflight_review_videos'")
            )
            .scalars()
            .all()
        )
        kinds = conn.execute(text("SELECT kind FROM preflight_review_items")).scalars().all()
        anchors = conn.execute(text("SELECT count(*) FROM preflight_review_anchors")).scalar_one()
        body = conn.execute(
            text("SELECT body FROM preflight_review_events WHERE id = :event"), ids
        ).scalar_one()
    assert tables == [] and kinds == ["finding"] and anchors == 1 and body == "before 013"
    with alembic_against(url) as config:
        command.upgrade(config, REVISION)
