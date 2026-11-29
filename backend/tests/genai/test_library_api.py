"""HTTP API of the object library (spec 016): add, list/search, read, edit, remove."""

import uuid

import pytest
from sqlalchemy import select

from app.models.generation_job import GenAIAsset
from app.models.user import UserRole
from tests.utils.genai import GENAI, make_output_job, png_bytes
from tests.utils.ideas import other_tenant, signed_out

LIBRARY = f"{GENAI}/library"
_ANY = "00000000-0000-4000-8000-000000000001"


async def _upload(client) -> dict:
    response = await client.post(
        f"{GENAI}/uploads", files={"file": ("bottle.png", png_bytes(), "image/png")}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _add(client, asset_id, name="Phone", **extra) -> dict:
    response = await client.post(LIBRARY, json={"asset_id": str(asset_id), "name": name, **extra})
    assert response.status_code == 201, response.text
    return response.json()


# ============================================
# Add (POST)
# ============================================


async def test_add_an_output_with_cutout_201(client, db_session, test_tenant):
    job, photo = await make_output_job(db_session, test_tenant)  # a concept: not the real item
    _, cutout = await make_output_job(db_session, test_tenant, capability="background_remove")
    response = await client.post(
        LIBRARY,
        json={
            "asset_id": str(photo.id),
            "name": "  Phone ",
            "description": "black smartphone, screen off",
            "tags": ["Phone", " prop ", "phone", ""],
            "cutout_asset_id": str(cutout.id),
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Phone"
    assert body["tags"] == ["phone", "prop"]
    assert body["asset"]["id"] == str(photo.id)
    assert body["cutout"]["id"] == str(cutout.id)
    assert body["cutout"]["thumbnail_path"]
    assert body["ai_generated"] is True
    assert body["shows_real_item"] is False
    assert body["source_job_id"] == str(job.id)
    assert body["source_capability"] == "concept_image"


async def test_add_an_upload_201(client):
    asset = await _upload(client)
    body = await _add(client, asset["id"], name="Bottle")
    assert body["ai_generated"] is False
    assert body["shows_real_item"] is True
    assert body["source_job_id"] is None and body["cutout"] is None


async def test_add_an_upload_declared_ai(client, db_session):
    asset = await _upload(client)
    body = await _add(client, asset["id"], name="Bottle", ai_generated=True)
    assert body["ai_generated"] is True
    assert body["shows_real_item"] is False
    stored = await db_session.scalar(
        select(GenAIAsset)
        .where(GenAIAsset.id == uuid.UUID(asset["id"]))
        .execution_options(populate_existing=True)
    )
    assert stored.ai_generated is True and stored.shows_real_item is False


async def test_add_requires_auth_401(unauthenticated_client):
    with signed_out():
        response = await unauthenticated_client.post(
            LIBRARY, json={"asset_id": _ANY, "name": "Phone"}
        )
    assert response.status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Phone"},  # no asset
        {"asset_id": _ANY, "name": "   "},  # blank name
        {"asset_id": _ANY, "name": "x" * 121},
        {"asset_id": _ANY, "name": "Phone", "description": "d" * 2001},
        {"asset_id": _ANY, "name": "Phone", "tags": [f"t{i}" for i in range(21)]},
        {"asset_id": _ANY, "name": "Phone", "colour": "red"},  # extra field
        {"asset_id": "not-a-uuid", "name": "Phone"},
    ],
)
async def test_add_validation_422(client, body):
    response = await client.post(LIBRARY, json=body)
    assert response.status_code == 422, response.text


async def test_add_refuses_a_mesh_422(client, db_session, test_tenant):
    _, mesh = await make_output_job(db_session, test_tenant, capability="image_to_3d", kind="mesh")
    response = await client.post(LIBRARY, json={"asset_id": str(mesh.id), "name": "Draft"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "wrong_kind"


async def test_add_refuses_cutout_equal_to_photo_and_bad_tag_422(client, db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    same = await client.post(
        LIBRARY,
        json={"asset_id": str(photo.id), "name": "Phone", "cutout_asset_id": str(photo.id)},
    )
    assert same.status_code == 422
    assert same.json()["detail"]["code"] == "input_invalid"
    long_tag = await client.post(
        LIBRARY, json={"asset_id": str(photo.id), "name": "Phone", "tags": ["t" * 41]}
    )
    assert long_tag.status_code == 422
    pipe = await client.post(
        LIBRARY, json={"asset_id": str(photo.id), "name": "Phone", "tags": ["a|b"]}
    )
    assert pipe.status_code == 422


async def test_add_unknown_asset_or_cutout_404(client, db_session, test_tenant):
    unknown = await client.post(LIBRARY, json={"asset_id": _ANY, "name": "Phone"})
    assert unknown.status_code == 404
    assert unknown.json()["detail"]["code"] == "not_found"
    _, photo = await make_output_job(db_session, test_tenant)
    no_cutout = await client.post(
        LIBRARY, json={"asset_id": str(photo.id), "name": "Phone", "cutout_asset_id": _ANY}
    )
    assert no_cutout.status_code == 404


async def test_add_another_shops_picture_404(client, db_session):
    other = await other_tenant(db_session)
    _, foreign = await make_output_job(db_session, other)
    response = await client.post(LIBRARY, json={"asset_id": str(foreign.id), "name": "Phone"})
    assert response.status_code == 404


async def test_add_twice_409(client, db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    first = await _add(client, photo.id)
    again = await client.post(LIBRARY, json={"asset_id": str(photo.id), "name": "Again"})
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "already_in_library"
    assert first["id"] in again.json()["detail"]["message"]


async def test_viewer_reads_but_cannot_write_403(as_role, db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    async with as_role(UserRole.VIEWER) as viewer:
        assert (await viewer.get(LIBRARY)).status_code == 200
        refused = await viewer.post(LIBRARY, json={"asset_id": str(photo.id), "name": "Phone"})
        assert refused.status_code == 403
        assert (await viewer.patch(f"{LIBRARY}/{_ANY}", json={"name": "x"})).status_code == 403
        assert (await viewer.delete(f"{LIBRARY}/{_ANY}")).status_code == 403


# ============================================
# List and search (GET)
# ============================================


async def _four(client, db_session, tenant) -> dict[str, dict]:
    items = {}
    for name, tags, description in (
        ("Phone", ["object", "phone"], "black smartphone"),
        ("Earbuds case", ["object", "audio"], "white case, lid open"),
        ("Chalk bag", ["object", "climbing"], "cylindrical chalk bag"),
        ("1 L bottle", ["object", "climbing", "water"], "translucent blue bottle"),
    ):
        _, photo = await make_output_job(db_session, tenant)
        items[name] = await _add(client, photo.id, name=name, tags=tags, description=description)
    return items


async def test_list_newest_first_200(client, db_session, test_tenant):
    await _four(client, db_session, test_tenant)
    response = await client.get(LIBRARY)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 4
    assert {i["name"] for i in body["items"]} == {
        "Phone",
        "Earbuds case",
        "Chalk bag",
        "1 L bottle",
    }
    stamps = [i["created_at"] for i in body["items"]]
    assert stamps == sorted(stamps, reverse=True)


async def test_search_and_tag_filter(client, db_session, test_tenant):
    await _four(client, db_session, test_tenant)
    chalk = (await client.get(LIBRARY, params={"q": "CHALK"})).json()
    assert [i["name"] for i in chalk["items"]] == ["Chalk bag"]
    by_description = (await client.get(LIBRARY, params={"q": "translucent"})).json()
    assert [i["name"] for i in by_description["items"]] == ["1 L bottle"]
    by_tag_word = (await client.get(LIBRARY, params={"q": "audio"})).json()
    assert [i["name"] for i in by_tag_word["items"]] == ["Earbuds case"]
    climbing = (await client.get(LIBRARY, params={"tag": " Climbing "})).json()
    assert {i["name"] for i in climbing["items"]} == {"Chalk bag", "1 L bottle"}
    assert climbing["total"] == 2
    # a tag filter matches whole tags only
    assert (await client.get(LIBRARY, params={"tag": "climb"})).json()["total"] == 0
    # wildcards are literal
    assert (await client.get(LIBRARY, params={"q": "%"})).json()["total"] == 0


async def test_list_paging(client, db_session, test_tenant):
    await _four(client, db_session, test_tenant)
    page = (await client.get(LIBRARY, params={"skip": 1, "limit": 2})).json()
    assert page["total"] == 4 and len(page["items"]) == 2


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"skip": -1}])
async def test_list_validation_422(client, params):
    assert (await client.get(LIBRARY, params=params)).status_code == 422


async def test_list_requires_auth_401(unauthenticated_client):
    with signed_out():
        assert (await unauthenticated_client.get(LIBRARY)).status_code == 401


async def test_other_shops_objects_are_invisible(client, db_session, test_tenant):
    other = await other_tenant(db_session)
    from app.services.genai.library import LibraryService

    _, foreign = await make_output_job(db_session, other)
    entry = await LibraryService(db_session, other).create(asset_id=foreign.id, name="Theirs")
    listed = (await client.get(LIBRARY)).json()
    assert listed["total"] == 0
    assert (await client.get(f"{LIBRARY}/{entry.item.id}")).status_code == 404
    assert (await client.patch(f"{LIBRARY}/{entry.item.id}", json={"name": "x"})).status_code == 404
    assert (await client.delete(f"{LIBRARY}/{entry.item.id}")).status_code == 404


# ============================================
# Read, edit, remove
# ============================================


async def test_get_200_and_404(client, db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    item = await _add(client, photo.id)
    got = await client.get(f"{LIBRARY}/{item['id']}")
    assert got.status_code == 200 and got.json()["name"] == "Phone"
    assert (await client.get(f"{LIBRARY}/{_ANY}")).status_code == 404
    assert (await client.get(f"{LIBRARY}/not-a-uuid")).status_code == 422


async def test_get_requires_auth_401(unauthenticated_client):
    with signed_out():
        assert (await unauthenticated_client.get(f"{LIBRARY}/{_ANY}")).status_code == 401


async def test_patch_200_set_and_remove_cutout(client, db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    _, cutout = await make_output_job(db_session, test_tenant, capability="background_remove")
    item = await _add(client, photo.id)
    changed = await client.patch(
        f"{LIBRARY}/{item['id']}",
        json={
            "name": "Smartphone",
            "description": "standing",
            "tags": ["Prop"],
            "cutout_asset_id": str(cutout.id),
        },
    )
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert (body["name"], body["description"], body["tags"]) == ("Smartphone", "standing", ["prop"])
    assert body["cutout"]["id"] == str(cutout.id)
    # only the fields sent change; an explicit null removes the cut-out
    removed = (await client.patch(f"{LIBRARY}/{item['id']}", json={"cutout_asset_id": None})).json()
    assert removed["cutout"] is None and removed["name"] == "Smartphone"
    assert removed["tags"] == ["prop"]


async def test_patch_404_and_422(client, db_session, test_tenant):
    assert (await client.patch(f"{LIBRARY}/{_ANY}", json={"name": "x"})).status_code == 404
    _, photo = await make_output_job(db_session, test_tenant)
    item = await _add(client, photo.id)
    blank = await client.patch(f"{LIBRARY}/{item['id']}", json={"name": ""})
    assert blank.status_code == 422
    same = await client.patch(f"{LIBRARY}/{item['id']}", json={"cutout_asset_id": str(photo.id)})
    assert same.status_code == 422
    unknown_cutout = await client.patch(f"{LIBRARY}/{item['id']}", json={"cutout_asset_id": _ANY})
    assert unknown_cutout.status_code == 404
    extra = await client.patch(f"{LIBRARY}/{item['id']}", json={"asset_id": _ANY})
    assert extra.status_code == 422


async def test_patch_requires_auth_401(unauthenticated_client):
    with signed_out():
        response = await unauthenticated_client.patch(f"{LIBRARY}/{_ANY}", json={"name": "x"})
    assert response.status_code == 401


async def test_delete_204_keeps_the_pictures(client, db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    item = await _add(client, photo.id)
    assert (await client.delete(f"{LIBRARY}/{item['id']}")).status_code == 204
    assert (await client.get(f"{LIBRARY}/{item['id']}")).status_code == 404
    assert (await client.get(item["asset"]["file_path"])).status_code == 200
    assert (await client.delete(f"{LIBRARY}/{item['id']}")).status_code == 404


async def test_delete_requires_auth_401(unauthenticated_client):
    with signed_out():
        assert (await unauthenticated_client.delete(f"{LIBRARY}/{_ANY}")).status_code == 401


async def test_picked_object_is_a_job_input(client, db_session, test_tenant, dispatched):
    """US3: a library object's picture is passed as an ordinary asset input."""
    from tests.utils.genai import connect

    await connect(db_session, test_tenant)
    _, photo = await make_output_job(db_session, test_tenant)
    item = await _add(client, photo.id)
    response = await client.post(
        f"{GENAI}/jobs",
        json={
            "capability": "image_edit",
            "inputs": {
                "instruction": "put it on a table",
                "input_assets": [{"type": "asset", "id": item["asset"]["id"]}],
            },
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["shows_real_item"] is False  # made from an AI object
