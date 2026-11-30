"""A new Preflight review takes over the previous review of its idea or model.

By default a new review carries the newest review of the same idea (or model,
when no idea is given): parts and meshes, sliced files and plates, simulation
videos, the simulation report and the codes it does not supply itself. Items and
their threads stay with their review. A key supplied again replaces the carried
row; ``carry_over=false`` starts empty; ``previous_review_id`` names the source.
Carried rows share the stored files, which are removed only when unreferenced.
"""

import json
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.model import Model
from app.models.preflight_review import PreflightReview, PreflightReviewPart
from app.services.image_storage import ImageStorageError
from tests.fixtures.model_files import block_stl
from tests.utils.ideas import idea_in, other_tenant
from tests.utils.preflight_reviews import FEA, mp4_bytes, scenario_json, sliced_3mf

REVIEWS = "/api/v1/preflight-reviews"
OTHER_STL = (
    b"solid rev_b\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\n"
    b"vertex 0 1 0\nendloop\nendfacet\nendsolid rev_b\n"
)
PARTS = [
    {"key": "assemblage", "label": "Assemblage", "kind": "part"},
    {"key": "rack_01", "label": "Rack 01"},
]
CODES = {
    "model": {"code": "SCH2", "name": "Support à chaussures v2"},
    "submodels": [{"code": "SCH2-S1", "name": "Rack", "pieces": ["SCH2-P01"]}],
    "pieces": [{"code": "SCH2-P01", "name": "Rack 01"}],
    "tests": [],
    "review_part_keys": {"rack_01": "SCH2-P01"},
}


@pytest.fixture(autouse=True)
def _storage(image_storage_fixture):
    return image_storage_fixture


async def _create(client: AsyncClient, **body) -> dict:
    response = await client.post(REVIEWS, json={"title": "Revue", **body})
    assert response.status_code == 201, response.text
    return response.json()


async def _slice(client: AsyncClient, review_id: str, key: str = "rack"):
    return await client.post(
        f"{REVIEWS}/{review_id}/slice-files",
        data={"key": key, "label": key},
        files={"file": (f"{key}.gcode.3mf", sliced_3mf(), "application/zip")},
    )


async def _video(client: AsyncClient, review_id: str, key: str = "as_modelled.porter"):
    sim = scenario_json()
    return await client.post(
        f"{REVIEWS}/{review_id}/videos",
        data={
            "key": key,
            "label": "Porter",
            "duration_s": str(sim["duration_s"]),
            "results": json.dumps(sim["results"]),
            "events": json.dumps(sim["events"]),
            "fea": json.dumps(FEA),
        },
        files={"file": ("porter.mp4", mp4_bytes(), "video/mp4")},
    )


async def _full_review(client: AsyncClient, **body) -> dict:
    """A review with meshes, a sliced file, a video, codes, a sim report and items."""
    review = await _create(
        client, title="Contrôle v2", parts=PARTS, sim_report_md="# Simulation\nok", **body
    )
    rid = review["id"]
    for part in PARTS:
        put = await client.put(
            f"{REVIEWS}/{rid}/parts/{part['key']}/file",
            files={"file": (f"{part['key']}.stl", block_stl(), "model/stl")},
        )
        assert put.status_code == 200, put.text
    assert (await _slice(client, rid)).status_code == 201
    assert (await _video(client, rid)).status_code == 201
    assert (await client.put(f"{REVIEWS}/{rid}/codes", json=CODES)).status_code == 200
    items = await client.post(
        f"{REVIEWS}/{rid}/items",
        json={
            "items": [
                {
                    "kind": "finding",
                    "number": 1,
                    "title": "Paroi fine",
                    "anchors": [{"part_key": "rack_01", "position": [1, 2, 3]}],
                }
            ]
        },
    )
    assert items.status_code == 201, items.text
    reply = await client.post(
        f"{REVIEWS}/{rid}/items/{items.json()[0]['id']}/replies", json={"body": "Vu"}
    )
    assert reply.status_code == 201, reply.text
    return (await client.get(f"{REVIEWS}/{rid}")).json()


def _by_key(rows: list[dict], key: str) -> dict:
    return next(r for r in rows if r["key"] == key)


async def _urls(db: AsyncSession, review_id: str) -> dict[str, str]:
    rows = await db.scalars(
        select(PreflightReviewPart).where(PreflightReviewPart.review_id == uuid.UUID(review_id))
    )
    return {p.key: p.file_url for p in rows}


class TestCarryOver:
    async def test_new_review_takes_over_the_previous_of_its_idea(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        old = await _full_review(client, idea_id=str(idea.id))
        new = await _create(client, title="v2.2", idea_id=str(idea.id))

        assert new["previous_review_id"] == old["id"]
        assert new["previous_review_title"] == "Contrôle v2"
        assert [p["key"] for p in new["parts"]] == [p["key"] for p in old["parts"]]
        assert all(p["carried"] and p["has_file"] for p in new["parts"])
        rack = _by_key(new["parts"], "rack_01")
        assert rack["code"] == "SCH2-P01" and rack["name"] == "Rack 01"
        assert new["model_code"] == "SCH2" and new["submodels"][0]["code"] == "SCH2-S1"
        assert new["sim_report_md"] == "# Simulation\nok"
        sliced = _by_key(new["slice_files"], "rack")
        assert sliced["carried"]
        old_sliced = _by_key(old["slice_files"], "rack")
        assert [p["key"] for p in sliced["plates"]] == [p["key"] for p in old_sliced["plates"]]
        video = _by_key(new["videos"], "as_modelled.porter")
        assert video["carried"] and video["results"] == old["videos"][0]["results"]
        # Items and their threads are the old review's own decisions.
        assert new["items"] == [] and new["counts"]["open"] == 0

        # The meshes are the same stored files, served from the new review.
        assert await _urls(db_session, new["id"]) == await _urls(db_session, old["id"])
        got = await client.get(f"{REVIEWS}/{new['id']}/parts/assemblage/file")
        assert got.status_code == 200 and got.content == block_stl()
        assert (await client.get(f"{REVIEWS}/{new['id']}/slice-files/rack/file")).status_code == 200
        assert (
            await client.get(f"{REVIEWS}/{new['id']}/videos/as_modelled.porter/file")
        ).status_code == 200
        plate = sliced["plates"][0]
        if plate["has_image"]:
            image = await client.get(f"{REVIEWS}/{new['id']}/plates/{plate['id']}/image")
            assert image.status_code == 200

        listed = (await client.get(REVIEWS, params={"idea_id": str(idea.id)})).json()["items"]
        assert listed[0]["id"] == new["id"] and listed[0]["previous_review_id"] == old["id"]

    async def test_the_newest_review_is_the_source(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        first = await _full_review(client, idea_id=str(idea.id))
        second = await _create(client, title="v2.1", idea_id=str(idea.id))
        third = await _create(client, title="v2.2", idea_id=str(idea.id))
        assert second["previous_review_id"] == first["id"]
        assert third["previous_review_id"] == second["id"]
        assert all(p["has_file"] for p in third["parts"]) and third["slice_files"]

    async def test_same_model_when_no_idea(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        model = Model(
            id=uuid.uuid4(),
            tenant_id=test_tenant.id,
            sku=f"SCH-{uuid.uuid4().hex[:6]}",
            name="Support à chaussures",
            print_time_minutes=60,
            prints_per_plate=1,
            waste_grams=Decimal("1"),
            is_active=True,
        )
        db_session.add(model)
        await db_session.commit()
        old = await _create(client, model_id=str(model.id), parts=PARTS)
        new = await _create(client, model_id=str(model.id))
        assert new["previous_review_id"] == old["id"]
        assert {p["key"] for p in new["parts"]} == {"assemblage", "rack_01"}

    async def test_no_idea_nor_model_takes_over_nothing(self, client: AsyncClient):
        await _create(client, parts=PARTS)
        new = await _create(client)
        assert new["previous_review_id"] is None and new["parts"] == []


class TestReplaceByKey:
    async def test_supplied_keys_replace_carried_rows(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        old = await _full_review(client, idea_id=str(idea.id))
        new = await _create(
            client,
            idea_id=str(idea.id),
            parts=[{"key": "rack_01", "label": "Rack 01 rev B", "code": "SCH2-P01"}],
        )
        rack = _by_key(new["parts"], "rack_01")
        assert rack["label"] == "Rack 01 rev B" and rack["carried"] is False
        assert rack["has_file"]  # the mesh stays until a new one is uploaded
        assert _by_key(new["parts"], "assemblage")["carried"] is True
        rid = new["id"]

        # A new mesh replaces the shared one in the new review only.
        put = await client.put(
            f"{REVIEWS}/{rid}/parts/rack_01/file",
            files={"file": ("rack_01b.stl", OTHER_STL, "model/stl")},
        )
        assert put.status_code == 200, put.text
        assert (await client.get(f"{REVIEWS}/{old['id']}/parts/rack_01/file")).content == (
            block_stl()
        )
        assert (await client.get(f"{REVIEWS}/{rid}/parts/rack_01/file")).content == OTHER_STL

        # A sliced file or a video of a carried key replaces it (no 409) ...
        sliced = await _slice(client, rid)
        assert sliced.status_code == 201, sliced.text
        assert sliced.json()["carried"] is False
        video = await _video(client, rid)
        assert video.status_code == 201 and video.json()["carried"] is False
        detail = (await client.get(f"{REVIEWS}/{rid}")).json()
        assert [s["key"] for s in detail["slice_files"]] == ["rack"]
        assert [v["key"] for v in detail["videos"]] == ["as_modelled.porter"]
        # ... and the old review keeps its own.
        assert (await client.get(f"{REVIEWS}/{old['id']}/slice-files/rack/file")).status_code == 200
        assert (
            await client.get(f"{REVIEWS}/{old['id']}/videos/as_modelled.porter/file")
        ).status_code == 200
        # A key this review supplied itself is still unique.
        assert (await _slice(client, rid)).status_code == 409
        assert (await _video(client, rid)).status_code == 409
        again = await client.post(
            f"{REVIEWS}/{rid}/parts", json={"parts": [{"key": "rack_01", "label": "x"}]}
        )
        assert again.status_code == 409

    async def test_a_new_part_takes_a_carried_code(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        await _full_review(client, idea_id=str(idea.id))
        new = await _create(
            client,
            idea_id=str(idea.id),
            parts=[{"key": "rack_01_v3", "label": "Rack 01 v3", "code": "SCH2-P01"}],
        )
        assert _by_key(new["parts"], "rack_01_v3")["code"] == "SCH2-P01"
        assert _by_key(new["parts"], "rack_01")["code"] is None

    async def test_supplied_sim_report_and_codes_win(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        await _full_review(client, idea_id=str(idea.id))
        new = await _create(
            client, idea_id=str(idea.id), sim_report_md="# Nouveau", model_code="SCH3"
        )
        assert new["sim_report_md"] == "# Nouveau" and new["model_code"] == "SCH3"


class TestChoosingTheSource:
    async def test_carry_over_false_starts_empty(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        await _full_review(client, idea_id=str(idea.id))
        new = await _create(client, idea_id=str(idea.id), carry_over=False)
        assert new["previous_review_id"] is None
        assert new["parts"] == [] and new["slice_files"] == [] and new["videos"] == []
        assert new["sim_report_md"] is None and new["model_code"] is None

    async def test_previous_review_id_names_another_review(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        chosen = await _full_review(client)
        await _create(client, idea_id=str(idea.id), parts=[{"key": "x", "label": "x"}])
        new = await _create(client, idea_id=str(idea.id), previous_review_id=chosen["id"])
        assert new["previous_review_id"] == chosen["id"]
        assert {p["key"] for p in new["parts"]} == {"assemblage", "rack_01"}

    async def test_bad_sources(self, client: AsyncClient):
        chosen = await _create(client)
        no_carry = await client.post(
            REVIEWS,
            json={"title": "R", "carry_over": False, "previous_review_id": chosen["id"]},
        )
        assert no_carry.status_code == 422
        missing = await client.post(
            REVIEWS, json={"title": "R", "previous_review_id": str(uuid.uuid4())}
        )
        assert missing.status_code == 404


class TestStorageAndTenants:
    async def test_shared_files_live_until_the_last_review_goes(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant, image_storage_fixture
    ):
        idea = await idea_in(db_session, test_tenant)
        old = await _full_review(client, idea_id=str(idea.id))
        new = await _create(client, idea_id=str(idea.id))
        url = (await _urls(db_session, new["id"]))["assemblage"]

        assert (await client.delete(f"{REVIEWS}/{old['id']}")).status_code == 204
        detail = (await client.get(f"{REVIEWS}/{new['id']}")).json()
        assert detail["previous_review_id"] is None and detail["previous_review_title"] is None
        got = await client.get(f"{REVIEWS}/{new['id']}/parts/assemblage/file")
        assert got.status_code == 200 and got.content == block_stl()

        assert (await client.delete(f"{REVIEWS}/{new['id']}")).status_code == 204
        with pytest.raises(ImageStorageError):
            await image_storage_fixture.get_file(url)

    async def test_another_shops_review_is_never_taken_over(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        theirs = await _full_review(client, idea_id=str(idea.id))
        other = await other_tenant(db_session)
        row = await db_session.get(PreflightReview, uuid.UUID(theirs["id"]))
        row.tenant_id = other.id
        await db_session.commit()

        new = await _create(client, idea_id=str(idea.id))
        assert new["previous_review_id"] is None and new["parts"] == []
        named = await client.post(REVIEWS, json={"title": "R", "previous_review_id": theirs["id"]})
        assert named.status_code == 404
