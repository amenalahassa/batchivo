"""Row-level security on the spec 012 and 013 tables, as `app_user`.

Reuses the scratch database of `test_rls_enforced` (migrations to head, two
tenants, `app_user` with a known password). Rows of both tenants are written as
the owner; the application connection then sees only its own tenant's rows,
cannot write into the other tenant, and the API answers 404 for the other
tenant's review.
"""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.integration import test_rls_enforced as _rls

API = _rls.API
_login = _rls._login
database = _rls.database
rls_app = _rls.rls_app

TABLES = (
    "preflight_reviews",
    "preflight_review_parts",
    "preflight_review_slice_files",
    "preflight_review_plates",
    "preflight_review_items",
    "preflight_review_anchors",
    "preflight_review_events",
    "preflight_review_videos",
)

pytestmark = [
    pytest.mark.skipif(
        "postgres" not in __import__("os").environ.get("DATABASE_URL", ""),
        reason="row-level security needs PostgreSQL; set DATABASE_URL to run it",
    ),
    pytest.mark.asyncio,
]


def _seed(owner, tenant_id: str) -> dict:
    """One row of every 012 table for ``tenant_id``, written as the owner."""
    ids = {
        k: str(uuid.uuid4())
        for k in ("review", "part", "file", "plate", "item", "anchor", "event", "video", "va", "ve")
    }
    ids["tenant"] = tenant_id
    statements = (
        "INSERT INTO preflight_reviews (id, tenant_id, title) VALUES (:review, :tenant, 'secret')",
        "INSERT INTO preflight_review_parts (id, tenant_id, review_id, key, label, kind, placement,"
        " members, figures) VALUES (:part, :tenant, :review, 'unit_00', 'U', 'unit', 'assembly',"
        " CAST('[]' AS JSONB), CAST('{}' AS JSONB))",
        "INSERT INTO preflight_review_slice_files (id, tenant_id, review_id, key, label, file_url,"
        " file_size) VALUES (:file, :tenant, :review, 'f', 'F', '/uploads/x', 1)",
        "INSERT INTO preflight_review_plates (id, tenant_id, review_id, slice_file_id, plate_index,"
        " key, warnings, objects) VALUES (:plate, :tenant, :review, :file, 1, 'f#1',"
        " CAST('[]' AS JSONB), CAST('[]' AS JSONB))",
        "INSERT INTO preflight_review_items (id, tenant_id, review_id, kind, number, title,"
        " rule_ids, answers) VALUES (:item, :tenant, :review, 'finding', 1, 'F',"
        " CAST('[]' AS JSONB), CAST('[]' AS JSONB))",
        "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id, part_id)"
        " VALUES (:anchor, :tenant, :review, :item, :part)",
        "INSERT INTO preflight_review_events (id, tenant_id, review_id, item_id, kind, body)"
        " VALUES (:event, :tenant, :review, :item, 'comment', 'hello')",
        "INSERT INTO preflight_review_videos (id, tenant_id, review_id, key, label, file_url,"
        " file_size) VALUES (:video, :tenant, :review, 'porter', 'Porter', '/uploads/v.mp4', 1)",
        "INSERT INTO preflight_review_anchors (id, tenant_id, review_id, item_id, video_id, time_s)"
        " VALUES (:va, :tenant, :review, :item, :video, 1.5)",
        "INSERT INTO preflight_review_events (id, tenant_id, review_id, item_id, kind, body,"
        " video_id, time_s, created_at) VALUES (:ve, :tenant, :review, :item, 'comment', 'at 2 s',"
        " :video, 2.0, now() + interval '1 second')",
    )
    with owner.connect() as conn:
        for statement in statements:
            conn.execute(text(statement), ids)
    return ids


async def test_app_user_sees_only_its_tenant(rls_app):
    mine = _seed(rls_app["owner"], rls_app["tenant_a"])
    _seed(rls_app["owner"], rls_app["tenant_b"])
    async with rls_app["app_maker"]() as session:
        for table in TABLES:
            count = (await session.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            assert count == 0, table
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": rls_app["tenant_a"]},
        )
        for table in TABLES:
            tenants = (
                (await session.execute(text(f"SELECT DISTINCT tenant_id::text FROM {table}")))
                .scalars()
                .all()
            )
            assert tenants == [rls_app["tenant_a"]], table
        assert mine["review"] in (
            (await session.execute(text("SELECT id::text FROM preflight_reviews"))).scalars().all()
        )


async def test_app_user_cannot_write_into_another_tenant(rls_app):
    theirs = _seed(rls_app["owner"], rls_app["tenant_b"])
    async with rls_app["app_maker"]() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": rls_app["tenant_a"]},
        )
        updated = await session.execute(
            text("UPDATE preflight_review_items SET status = 'accepted' WHERE id = :id"),
            {"id": theirs["item"]},
        )
        assert updated.rowcount == 0
        with pytest.raises(DBAPIError):
            await session.execute(
                text("INSERT INTO preflight_reviews (id, tenant_id, title) VALUES (:id, :t, 'x')"),
                {"id": str(uuid.uuid4()), "t": rls_app["tenant_b"]},
            )
        await session.rollback()


async def test_api_answers_404_for_another_tenants_review(rls_app):
    client = rls_app["client"]
    theirs = _seed(rls_app["owner"], rls_app["tenant_b"])
    mine = _seed(rls_app["owner"], rls_app["tenant_a"])
    headers = await _login(client, rls_app["user_a_email"])
    response = await client.get(f"{API}/preflight-reviews/{theirs['review']}", headers=headers)
    assert response.status_code == 404
    response = await client.get(f"{API}/preflight-reviews/{mine['review']}", headers=headers)
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["items"][0]["events"][0]["body"] == "hello"
    assert [v["key"] for v in detail["videos"]] == ["porter"]
    assert detail["items"][0]["events"][1]["video_key"] == "porter"
    assert any(a["time_s"] == 1.5 for a in detail["items"][0]["anchors"])
    listed = await client.get(f"{API}/preflight-reviews", headers=headers)
    ids = {r["id"] for r in listed.json()["items"]}
    assert mine["review"] in ids and theirs["review"] not in ids
