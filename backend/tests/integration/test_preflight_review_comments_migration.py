"""The 015 migration on a database holding anchors (spec 015).

Existing anchors keep their single target; an anchor may then hold only a code,
or sit on a sketch (an idea entry), but never on nothing; deleting the sketch
removes its anchors. The downgrade drops what 014 cannot hold and keeps the rest.
"""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from tests.integration.migration_support import alembic_against, database_named, sync_url

PARENT = "preflight_review_codes_v1"
REVISION = "preflight_review_comments_v1"

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the 015 migration needs PostgreSQL; set DATABASE_URL",
)

ANCHOR = (
    "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id, part_id{cols})"
    " VALUES (:id, :tenant, :review, :item, :part_id{vals})"
)


def _anchor(conn, ids, part_id=None, **extra):
    cols = "".join(f", {k}" for k in extra)
    vals = "".join(f", :{k}" for k in extra)
    anchor_id = str(uuid.uuid4())
    conn.execute(
        text(ANCHOR.format(cols=cols, vals=vals)),
        {**ids, "id": anchor_id, "part_id": part_id, **extra},
    )
    return anchor_id


@pytest.fixture(scope="module")
def scratch():
    base_url = os.environ["DATABASE_URL"]
    name = f"comments_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(
        sync_url(database_named(base_url, "postgres")), isolation_level="AUTOCOMMIT"
    )
    url = database_named(base_url, name)
    engine = None
    ids = {k: str(uuid.uuid4()) for k in ("tenant", "review", "part", "item", "idea", "entry")}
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
            conn.execute(
                text(
                    "INSERT INTO preflight_review_parts (id, tenant_id, review_id, key, label, kind,"
                    " placement, members, figures) VALUES (:part, :tenant, :review, 'u', 'U',"
                    " 'unit', 'assembly', CAST('[]' AS JSONB), CAST('{}' AS JSONB))"
                ),
                ids,
            )
            conn.execute(
                text(
                    "INSERT INTO preflight_review_items (id, tenant_id, review_id, kind, number,"
                    " title, rule_ids, answers, status, sort_order) VALUES (:item, :tenant,"
                    " :review, 'note', 1, 'N', CAST('[]' AS JSONB), CAST('[]' AS JSONB), 'open', 1)"
                ),
                ids,
            )
            _anchor(conn, ids, part_id=ids["part"])
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO ideas (id, tenant_id, title) VALUES (:idea, :tenant, 'I')"),
                ids,
            )
            conn.execute(
                text(
                    "INSERT INTO idea_entries (id, tenant_id, idea_id, kind, iteration, image_url,"
                    " pinned) VALUES (:entry, :tenant, :idea, 'sketch', 1, 'ideas/s.png', false)"
                ),
                ids,
            )
        yield engine, url, ids
    finally:
        if engine is not None:
            engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_existing_anchor_keeps_its_target(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT part_id::text, code, sketch_entry_id FROM preflight_review_anchors")
        ).all()
    assert rows == [(ids["part"], None, None)]


def test_a_code_alone_or_a_sketch_but_never_nothing(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        _anchor(conn, ids, code="PSV3-S2")
        _anchor(conn, ids, sketch_entry_id=ids["entry"], code="PSV3-P03")
        with pytest.raises(IntegrityError):
            _anchor(conn, ids)
        with pytest.raises(IntegrityError):
            _anchor(conn, ids, part_id=ids["part"], sketch_entry_id=ids["entry"])


def test_deleting_the_sketch_removes_its_anchors(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM idea_entries WHERE id = :entry"), ids)
        left = conn.execute(
            text("SELECT count(*) FROM preflight_review_anchors WHERE sketch_entry_id IS NOT NULL")
        ).scalar_one()
    assert left == 0


def test_downgrade_keeps_what_014_can_hold(scratch):
    engine, url, ids = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT part_id::text FROM preflight_review_anchors")).all()
        columns = conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns WHERE table_name ="
                " 'preflight_review_anchors' AND column_name IN ('code', 'sketch_entry_id')"
            )
        ).all()
    assert rows == [(ids["part"],)] and columns == []
    with alembic_against(url) as config:
        command.upgrade(config, REVISION)
