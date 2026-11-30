"""Operator comments on pieces, plates and sketches; the model's vocabulary (spec 015).

A note may be global, on a code alone, on a part at a point, on a plate (object,
layer) or on a sketch of the review's idea at a point of the image, each with an
optional Preflight code. The agent reads every note with its anchors. A model's
vocabulary is the code list of its most recent coded review.
"""

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient

from app.models.user import UserRole
from tests.api_token_helpers import bearer, make_token
from tests.integration.test_preflight_review_codes_api import CODES, PARTS
from tests.utils.ideas import entry_in, idea_in, other_tenant, signed_out
from tests.utils.preflight_reviews import sliced_3mf

REVIEWS = "/api/v1/preflight-reviews"


async def _model(client: AsyncClient, sku: str = "PSV3-M") -> str:
    response = await client.post("/api/v1/models", json={"sku": sku, "name": "Porte-sac"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _coded(client: AsyncClient, **fields) -> dict:
    response = await client.post(REVIEWS, json={"title": "Porte-sac v3", "parts": PARTS, **fields})
    assert response.status_code == 201, response.text
    review = response.json()
    response = await client.put(f"{REVIEWS}/{review['id']}/codes", json=CODES)
    assert response.status_code == 200, response.text
    return response.json()


async def _note(client: AsyncClient, review: dict, *anchors, body: str = "trop fin ici"):
    return await client.post(
        f"{REVIEWS}/{review['id']}/notes", json={"body": body, "anchors": list(anchors)}
    )


class TestNotesOnTheModel:
    async def test_on_a_part_at_a_point_with_its_code(self, client: AsyncClient):
        review = await _coded(client)
        response = await _note(
            client,
            review,
            {"part_key": "unit_02", "position": [1, 2, 3], "code": "PSV3-P03"},
        )
        assert response.status_code == 201, response.text
        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        note = next(i for i in detail["items"] if i["kind"] == "note")
        anchor = note["anchors"][0]
        assert anchor["part_key"] == "unit_02" and anchor["code"] == "PSV3-P03"
        assert anchor["position"] == [1.0, 2.0, 3.0] and anchor["sketch_entry_id"] is None

    @pytest.mark.parametrize(
        ("code", "part_key"),
        [
            ("PSV3-P03", "unit_02"),
            ("PSV3-P01.13", "unit_00"),
            ("PSV3-P01.13:col", "unit_00"),
            ("PSV3-P01.7", "unit_00"),  # a body codes.yaml does not list: its piece
            ("PSV3-T01", "joint_pair"),
            ("PSV3-S2", None),  # a sub-model: no part
        ],
    )
    async def test_a_code_alone_lands_on_its_piece(self, client: AsyncClient, code, part_key):
        review = await _coded(client)
        response = await _note(client, review, {"code": code})
        assert response.status_code == 201, response.text
        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        anchor = next(i for i in detail["items"] if i["kind"] == "note")["anchors"][0]
        assert anchor["code"] == code and anchor["part_key"] == part_key

    async def test_global(self, client: AsyncClient):
        review = await _coded(client)
        response = await _note(client, review)
        assert response.status_code == 201
        assert response.json()["anchors"] == []

    @pytest.mark.parametrize(
        ("anchor", "detail"),
        [
            ({"code": "PSV3-P99"}, "not in this review"),
            ({"code": "ZZ-P01"}, "not in this review"),
            ({"part_key": "unit_00", "code": "PSV3-P03"}, "not on part"),
            ({"part_key": "unit_00", "code": "PSV3-S1"}, "not on part"),
            ({"code": "psv3-p03"}, None),
            ({"code": "PSV3-P03", "position": [1, 2, 3]}, None),
            ({"part_key": "unit_00", "position": [0.5, 0.5]}, None),
        ],
    )
    async def test_bad_anchors_are_422(self, client: AsyncClient, anchor, detail):
        review = await _coded(client)
        response = await _note(client, review, anchor)
        assert response.status_code == 422, response.text
        if detail:
            assert detail in response.text


class TestNotesOnAPlate:
    async def test_on_an_object_and_a_layer(self, client: AsyncClient):
        review = await _coded(client)
        upload = await client.post(
            f"{REVIEWS}/{review['id']}/slice-files",
            data={"key": "cadre", "label": "Cadre"},
            files={"file": ("cadre.gcode.3mf", sliced_3mf(), "application/octet-stream")},
        )
        assert upload.status_code == 201, upload.text
        plate = upload.json()["plates"][0]
        obj = plate["objects"][0]["name"]
        response = await _note(
            client,
            review,
            {"plate_key": plate["key"], "object_name": obj, "layer": 2, "code": "PSV3-P03"},
        )
        assert response.status_code == 201, response.text
        anchor = response.json()["anchors"][0]
        assert (anchor["plate_key"], anchor["object_name"], anchor["layer"], anchor["code"]) == (
            plate["key"],
            obj,
            2,
            "PSV3-P03",
        )
        missing = await _note(client, review, {"plate_key": plate["key"], "object_name": "nope"})
        assert missing.status_code == 422 and "no object" in missing.text

    async def test_at_a_point_on_the_bed(self, client: AsyncClient):
        """A click on a plate pins the note where it was made, even on an object that is not a
        piece of the model (a test coupon): the point is kept with the object and layer."""
        review = await _coded(client)
        upload = await client.post(
            f"{REVIEWS}/{review['id']}/slice-files",
            data={"key": "eprouvettes", "label": "Éprouvettes"},
            files={"file": ("e.gcode.3mf", sliced_3mf(), "application/octet-stream")},
        )
        plate = upload.json()["plates"][0]
        obj = plate["objects"][0]["name"]
        response = await _note(
            client,
            review,
            {
                "plate_key": plate["key"],
                "object_name": obj,
                "layer": 3,
                "position": [40, 41.5, 0.6],
            },
        )
        assert response.status_code == 201, response.text
        anchor = response.json()["anchors"][0]
        assert anchor["position"] == [40, 41.5, 0.6]
        assert (anchor["object_name"], anchor["layer"]) == (obj, 3)
        detail = await client.get(f"{REVIEWS}/{review['id']}")
        kept = [a for i in detail.json()["items"] for a in i["anchors"] if a["plate_key"]]
        assert kept[0]["position"] == [40, 41.5, 0.6]

    @pytest.mark.parametrize(
        ("extra", "detail"),
        [
            ({"position": [1, 2]}, None),
            ({"position": [1, 2, 3], "normal": [0, 0, 1]}, "no normal"),
            ({"position": [1, "x", 3]}, None),
        ],
    )
    async def test_bad_points_on_a_plate_are_422(self, client: AsyncClient, extra, detail):
        review = await _coded(client)
        upload = await client.post(
            f"{REVIEWS}/{review['id']}/slice-files",
            data={"key": "cadre", "label": "Cadre"},
            files={"file": ("cadre.gcode.3mf", sliced_3mf(), "application/octet-stream")},
        )
        plate = upload.json()["plates"][0]
        response = await _note(client, review, {"plate_key": plate["key"], **extra})
        assert response.status_code == 422, response.text
        if detail:
            assert detail in response.text


class TestNotesOnASketch:
    async def test_sketches_of_the_idea_and_a_note_on_one(
        self, client: AsyncClient, db_session, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant, title="Porte-sac")
        old = await entry_in(
            db_session, idea, kind="sketch", iteration=1, image_url="ideas/a.png", body="v1"
        )
        new = await entry_in(
            db_session, idea, kind="sketch", iteration=2, image_url="ideas/b.png", body=None
        )
        await entry_in(db_session, idea, kind="image", image_url="ideas/photo.jpg")
        await entry_in(
            db_session, idea, kind="sketch", image_url="ideas/c.png", archived_at=datetime.now(UTC)
        )
        review = await _coded(client, idea_id=str(idea.id))
        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        assert [s["id"] for s in detail["sketches"]] == [str(new.id), str(old.id)]
        assert detail["sketches"][1]["caption"] == "v1"
        assert detail["sketches"][0]["image_path"].endswith(
            f"/ideas/{idea.id}/entries/{new.id}/image?variant=full"
        )
        response = await _note(
            client,
            review,
            {"sketch_entry_id": str(new.id), "position": [0.5, 0.25], "code": "PSV3-T01"},
            body="agrandir le crochet",
        )
        assert response.status_code == 201, response.text
        anchor = response.json()["anchors"][0]
        assert anchor["sketch_entry_id"] == str(new.id) and anchor["position"] == [0.5, 0.25]
        assert anchor["part_key"] is None and anchor["code"] == "PSV3-T01"

    async def test_a_sketch_of_another_idea_or_shop_is_refused(
        self, client: AsyncClient, db_session, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant, title="Mine")
        other_idea = await idea_in(db_session, test_tenant, title="Other")
        elsewhere = await entry_in(db_session, other_idea, kind="sketch", image_url="ideas/x.png")
        foreign_idea = await idea_in(db_session, await other_tenant(db_session))
        foreign = await entry_in(db_session, foreign_idea, kind="sketch", image_url="ideas/y.png")
        review = await _coded(client, idea_id=str(idea.id))
        for entry in (elsewhere, foreign):
            response = await _note(client, review, {"sketch_entry_id": str(entry.id)})
            assert response.status_code == 422 and "not a sketch" in response.text
        no_idea = await _coded(client)
        response = await _note(client, no_idea, {"sketch_entry_id": str(elsewhere.id)})
        assert response.status_code == 422

    @pytest.mark.parametrize("position", [[1.5, 0.2], [0.1, 0.2, 0.3], [-0.1, 0.5]])
    async def test_a_sketch_point_is_two_numbers_in_0_1(
        self, client: AsyncClient, db_session, test_tenant, position
    ):
        idea = await idea_in(db_session, test_tenant)
        entry = await entry_in(db_session, idea, kind="sketch", image_url="ideas/a.png")
        review = await _coded(client, idea_id=str(idea.id))
        response = await _note(
            client, review, {"sketch_entry_id": str(entry.id), "position": position}
        )
        assert response.status_code == 422


class TestAgentReadsComments:
    async def test_feedback_carries_anchors_and_codes_as_typed(
        self, client: AsyncClient, db_session, test_tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        entry = await entry_in(db_session, idea, kind="sketch", image_url="ideas/a.png")
        review = await _coded(client, idea_id=str(idea.id))
        await _note(client, review, {"part_key": "unit_02", "position": [1, 2, 3]})
        await _note(client, review, {"code": "PSV3-P01.13:col"}, body="le col de PSV3-P01.13")
        await _note(client, review, {"sketch_entry_id": str(entry.id), "position": [0.1, 0.9]})
        await _note(client, review, body="global")
        events = (await client.get(f"{REVIEWS}/{review['id']}/events")).json()["items"]
        anchors = [e["item_anchors"] for e in events]
        assert anchors[0][0]["part_key"] == "unit_02" and anchors[0][0]["position"] == [1, 2, 3]
        assert anchors[1][0]["code"] == "PSV3-P01.13:col" and anchors[1][0]["part_key"] == "unit_00"
        assert events[1]["body"] == "le col de PSV3-P01.13"
        assert anchors[2][0]["sketch_entry_id"] == str(entry.id)
        assert anchors[3] == []

    async def test_agent_items_may_sit_on_a_code(self, client: AsyncClient):
        review = await _coded(client)
        response = await client.post(
            f"{REVIEWS}/{review['id']}/items",
            json={
                "items": [
                    {
                        "kind": "finding",
                        "number": 1,
                        "title": "Col fin",
                        "severity": "high",
                        "anchors": [{"code": "PSV3-P01.13:col"}],
                    }
                ]
            },
        )
        assert response.status_code == 201, response.text
        bad = await client.post(
            f"{REVIEWS}/{review['id']}/items",
            json={
                "items": [
                    {
                        "kind": "finding",
                        "number": 2,
                        "title": "x",
                        "anchors": [{"code": "PSV3-P77"}],
                    }
                ]
            },
        )
        assert bad.status_code == 422


class TestVocabulary:
    async def test_from_the_most_recent_coded_review(self, client: AsyncClient):
        model_id = await _model(client)
        await client.post(REVIEWS, json={"title": "Sans codes", "model_id": model_id})
        review = await _coded(client, model_id=model_id)
        response = await client.get(f"{REVIEWS}/vocabulary", params={"model_id": model_id})
        assert response.status_code == 200, response.text
        vocab = response.json()
        assert vocab["review_id"] == review["id"] and vocab["model_code"] == "PSV3"
        assert [s["code"] for s in vocab["submodels"]] == ["PSV3-S1", "PSV3-S2"]
        assert [p["code"] for p in vocab["pieces"]] == ["PSV3-P01", "PSV3-P03", "PSV3-T01"]
        p01 = vocab["pieces"][0]
        assert p01["part_key"] == "unit_00" and p01["bodies"][1]["code"] == "PSV3-P01.13"

    async def test_404_without_a_coded_review_or_model(self, client: AsyncClient):
        model_id = await _model(client, "PLAIN")
        await client.post(REVIEWS, json={"title": "Sans codes", "model_id": model_id})
        url = f"{REVIEWS}/vocabulary"
        assert (await client.get(url, params={"model_id": model_id})).status_code == 404
        assert (await client.get(url, params={"model_id": str(uuid.uuid4())})).status_code == 404
        assert (await client.get(url)).status_code == 422


class TestAccess:
    async def test_signed_out_is_401(self, unauthenticated_client: AsyncClient):
        url = f"{REVIEWS}/vocabulary"
        assert (
            await unauthenticated_client.get(url, params={"model_id": str(uuid.uuid4())})
        ).status_code == 401

    async def test_viewer_reads_but_cannot_comment(self, client: AsyncClient, as_role):
        review = await _coded(client)
        async with as_role(UserRole.VIEWER) as viewer:
            assert (await viewer.get(f"{REVIEWS}/{review['id']}")).status_code == 200
            response = await viewer.post(
                f"{REVIEWS}/{review['id']}/notes", json={"body": "x", "anchors": []}
            )
            assert response.status_code == 403

    async def test_a_read_token_reads_the_vocabulary(
        self, client: AsyncClient, unauthenticated_client, db_session, test_tenant, test_user
    ):
        model_id = await _model(client)
        await _coded(client, model_id=model_id)
        _, reader = await make_token(db_session, test_tenant, test_user, ["read"])
        with signed_out():
            response = await unauthenticated_client.get(
                f"{REVIEWS}/vocabulary", params={"model_id": model_id}, headers=bearer(reader)
            )
        assert response.status_code == 200, response.text
