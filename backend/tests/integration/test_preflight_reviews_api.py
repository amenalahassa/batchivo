"""Preflight visual reviews API (spec 012).

A review holds meshes, sliced plates (read from the uploaded .gcode.3mf) and
items anchored on them. Replies and decisions are immutable events; the item's
status is the latest decision, with who and when. The agent (API token) can
publish and reply but never decide.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.preflight_review import (
    PreflightReview,
    PreflightReviewAnchor,
    PreflightReviewEvent,
    PreflightReviewPlate,
)
from app.models.user import User, UserRole
from tests.api_token_helpers import bearer, make_token
from tests.fixtures.model_files import block_stl
from tests.utils.ideas import idea_in, other_tenant, signed_out
from tests.utils.preflight_reviews import sliced_3mf

REVIEWS = "/api/v1/preflight-reviews"
PARTS = [
    {
        "key": "unit_00",
        "label": "Étage du bas",
        "members": ["axe", "bague"],
        "figures": {"volume_cm3": 75.2},
    },
    {"key": "joint_pair", "label": "Axe + bague", "kind": "part", "placement": "standalone"},
]


@pytest.fixture(autouse=True)
def _storage(image_storage_fixture):
    return image_storage_fixture


async def _review(client: AsyncClient, **body) -> dict:
    payload = {"title": "Porte-sac v3", "parts": PARTS, **body}
    response = await client.post(REVIEWS, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _slice(client: AsyncClient, review_id: str, key="2_cadre", content=None, name=None):
    return await client.post(
        f"{REVIEWS}/{review_id}/slice-files",
        data={"key": key, "label": "2 cadre", "variant": "supports"},
        files={"file": (name or f"{key}.gcode.3mf", content or sliced_3mf(), "application/zip")},
    )


FINDING = {
    "kind": "finding",
    "number": 3,
    "title": "Le plateau interpénètre le longeron",
    "severity": "high",
    "rule_ids": ["fit.pip.clearance"],
    "measured_value": "intersection 22,7 mm³",
    "anchors": [
        {"part_key": "unit_00", "position": [67.5, 120, 15], "normal": [0, 0, 1]},
        {"plate_key": "2_cadre#1", "object_name": "o_Plate.stl", "layer": 3},
    ],
}


async def _with_items(client: AsyncClient) -> tuple[dict, dict]:
    review = await _review(client)
    assert (await _slice(client, review["id"])).status_code == 201
    response = await client.post(
        f"{REVIEWS}/{review['id']}/items",
        json={
            "items": [
                FINDING,
                {
                    "kind": "suggestion",
                    "number": 4,
                    "title": "Fixer à un seul élément",
                    "answers": [3],
                },
                {"kind": "question", "number": 1, "title": "Charge réelle ?"},
            ]
        },
    )
    assert response.status_code == 201, response.text
    return review, response.json()[0]


class TestReview:
    async def test_create_list_get_update(self, client: AsyncClient, db_session, test_tenant):
        idea = await idea_in(db_session, test_tenant)
        review = await _review(client, idea_id=str(idea.id), source_label="Fusion v19")
        assert review["idea_id"] == str(idea.id)
        assert [p["key"] for p in review["parts"]] == ["joint_pair", "unit_00"] or [
            p["key"] for p in review["parts"]
        ] == ["unit_00", "joint_pair"]
        unit = next(p for p in review["parts"] if p["key"] == "unit_00")
        assert unit["members"] == ["axe", "bague"] and unit["has_file"] is False
        assert review["created_by"]["name"]

        listed = (await client.get(REVIEWS, params={"idea_id": str(idea.id)})).json()
        assert listed["total"] == 1 and listed["items"][0]["id"] == review["id"]
        assert (await client.get(REVIEWS, params={"idea_id": str(uuid.uuid4())})).json()[
            "total"
        ] == 0

        patched = await client.patch(f"{REVIEWS}/{review['id']}", json={"summary": "7 h 37"})
        assert patched.status_code == 200 and patched.json()["summary"] == "7 h 37"
        got = await client.get(f"{REVIEWS}/{review['id']}")
        assert got.status_code == 200 and got.json()["title"] == "Porte-sac v3"

    @pytest.mark.parametrize(
        "body",
        [
            {"title": ""},
            {"title": "x", "parts": [{"key": "Bad Key", "label": "x"}]},
            {"title": "x", "parts": [{"key": "a", "label": "x", "kind": "blob"}]},
        ],
    )
    async def test_bad_values_are_422(self, client: AsyncClient, body):
        assert (await client.post(REVIEWS, json=body)).status_code == 422

    async def test_duplicate_part_key_is_409(self, client: AsyncClient):
        part = {"key": "a", "label": "A"}
        assert (
            await client.post(REVIEWS, json={"title": "x", "parts": [part, part]})
        ).status_code == 409
        review = await _review(client)
        again = await client.post(
            f"{REVIEWS}/{review['id']}/parts", json={"parts": [{"key": "unit_00", "label": "x"}]}
        )
        assert again.status_code == 409
        added = await client.post(
            f"{REVIEWS}/{review['id']}/parts", json={"parts": [{"key": "unit_01", "label": "U1"}]}
        )
        assert added.status_code == 201 and added.json()[0]["key"] == "unit_01"

    async def test_unknown_ids_are_404(self, client: AsyncClient):
        missing = uuid.uuid4()
        assert (await client.get(f"{REVIEWS}/{missing}")).status_code == 404
        assert (await client.patch(f"{REVIEWS}/{missing}", json={"title": "x"})).status_code == 404
        assert (await client.delete(f"{REVIEWS}/{missing}")).status_code == 404
        assert (
            await client.post(REVIEWS, json={"title": "x", "idea_id": str(missing)})
        ).status_code == 404
        review = await _review(client)
        assert (
            await client.post(f"{REVIEWS}/{missing}/items", json={"items": [FINDING]})
        ).status_code == 404
        assert (await client.get(f"{REVIEWS}/{review['id']}/parts/nope/file")).status_code == 404
        assert (
            await client.get(f"{REVIEWS}/{review['id']}/slice-files/nope/file")
        ).status_code == 404
        assert (
            await client.get(f"{REVIEWS}/{review['id']}/plates/{missing}/image")
        ).status_code == 404

    async def test_delete_takes_everything(self, client: AsyncClient, db_session: AsyncSession):
        review, _ = await _with_items(client)
        assert (await client.delete(f"{REVIEWS}/{review['id']}")).status_code == 204
        for model in (PreflightReview, PreflightReviewPlate, PreflightReviewAnchor):
            assert (await db_session.scalar(select(func.count()).select_from(model))) == 0
        assert (await client.get(f"{REVIEWS}/{review['id']}")).status_code == 404


class TestFiles:
    async def test_part_mesh_upload_and_private_download(self, client: AsyncClient):
        review = await _review(client)
        url = f"{REVIEWS}/{review['id']}/parts/unit_00/file"
        assert (await client.get(url)).status_code == 404  # no mesh yet
        put = await client.put(url, files={"file": ("unit_00.stl", block_stl(), "model/stl")})
        assert put.status_code == 200, put.text
        assert put.json()["has_file"] is True and put.json()["original_filename"] == "unit_00.stl"
        got = await client.get(url)
        assert got.status_code == 200 and got.content == block_stl()
        assert got.headers["cache-control"].startswith("private")

    @pytest.mark.parametrize(
        "name,content",
        [("unit.obj", b"o x"), ("unit.stl", b"not a mesh at all, really"), ("unit.stl", b"")],
    )
    async def test_not_an_stl_is_422(self, client: AsyncClient, name, content):
        review = await _review(client)
        put = await client.put(
            f"{REVIEWS}/{review['id']}/parts/unit_00/file", files={"file": (name, content, "x/y")}
        )
        assert put.status_code == 422

    async def test_unknown_part_key_upload_is_404(self, client: AsyncClient):
        review = await _review(client)
        put = await client.put(
            f"{REVIEWS}/{review['id']}/parts/nope/file", files={"file": ("a.stl", block_stl(), "x")}
        )
        assert put.status_code == 404

    async def test_sliced_file_lists_its_plates(self, client: AsyncClient):
        review = await _review(client)
        response = await _slice(client, review["id"])
        assert response.status_code == 201, response.text
        sliced = response.json()
        assert sliced["slicer"] == "Bambu Studio 02.08.02.61" and sliced["variant"] == "supports"
        first, second = sliced["plates"]
        assert first["key"] == "2_cadre#1" and first["print_time_s"] == 3600
        assert first["weight_g"] == 12.5 and first["support_used"] is True
        assert first["layer_count"] == 40 and first["max_z_mm"] == 8.0
        assert [o["name"] for o in first["objects"]] == ["o_Bone.stl", "o_Bone.stl", "o_Plate.stl"]
        assert first["warnings"][0]["msg"] == "not_support_traditional_timelapse"
        assert second["support_used"] is False and second["has_image"] is True

        image = await client.get(f"{REVIEWS}/{review['id']}/plates/{first['id']}/image")
        assert image.status_code == 200 and image.content[:4] == b"\x89PNG"
        download = await client.get(f"{REVIEWS}/{review['id']}/slice-files/2_cadre/file")
        assert download.status_code == 200 and download.content == sliced_3mf()

    async def test_bad_sliced_files_are_refused(self, client: AsyncClient):
        review = await _review(client)
        assert (await _slice(client, review["id"], content=b"not a zip")).status_code == 422
        assert (await _slice(client, review["id"], content=b"x", name="a.stl")).status_code == 422
        assert (await _slice(client, review["id"], key="Bad Key")).status_code == 422
        assert (await _slice(client, review["id"])).status_code == 201
        assert (await _slice(client, review["id"])).status_code == 409


class TestItems:
    async def test_items_with_anchors(self, client: AsyncClient):
        review, finding = await _with_items(client)
        assert finding["number"] == 3 and finding["status"] == "open"
        part_anchor, plate_anchor = finding["anchors"]
        assert part_anchor["part_key"] == "unit_00" and part_anchor["position"] == [67.5, 120, 15]
        assert (
            plate_anchor["plate_key"] == "2_cadre#1"
            and plate_anchor["object_name"] == "o_Plate.stl"
        )
        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        assert detail["counts"] == {"open": 3, "accepted": 0, "rejected": 0}
        assert detail["counts_by_kind"]["suggestion"]["open"] == 1
        suggestion = next(i for i in detail["items"] if i["kind"] == "suggestion")
        assert suggestion["answers"] == [3]

    @pytest.mark.parametrize(
        "anchor,message",
        [
            ({"part_key": "unit_99"}, "unit_99"),
            ({"plate_key": "2_cadre#9"}, "2_cadre#9"),
            ({"plate_key": "2_cadre#1", "object_name": "o_Nope.stl"}, "o_Nope.stl"),
            ({"plate_key": "2_cadre#1", "layer": 41}, "40 layers"),
        ],
    )
    async def test_unknown_targets_are_422(self, client: AsyncClient, anchor, message):
        review = await _review(client)
        await _slice(client, review["id"])
        item = {"kind": "finding", "number": 1, "title": "x", "anchors": [anchor]}
        response = await client.post(f"{REVIEWS}/{review['id']}/items", json={"items": [item]})
        assert response.status_code == 422 and message in response.text

    @pytest.mark.parametrize(
        "item",
        [
            {"kind": "finding", "number": 0, "title": "x"},
            {"kind": "finding", "number": 1, "title": "x", "severity": "huge"},
            {"kind": "finding", "number": 1, "title": "x", "answers": [1]},
            {"kind": "finding", "number": 1, "title": "x", "anchors": [{}]},
            {
                "kind": "finding",
                "number": 1,
                "title": "x",
                "anchors": [{"part_key": "unit_00", "plate_key": "a#1"}],
            },
            {
                "kind": "finding",
                "number": 1,
                "title": "x",
                "anchors": [{"part_key": "unit_00", "layer": 2}],
            },
            {
                "kind": "finding",
                "number": 1,
                "title": "x",
                "anchors": [{"part_key": "unit_00", "position": [1, 2]}],
            },
            {"kind": "suggestion", "number": 1, "title": "x", "answers": [7]},
        ],
    )
    async def test_bad_items_are_422(self, client: AsyncClient, item):
        review = await _review(client)
        response = await client.post(f"{REVIEWS}/{review['id']}/items", json={"items": [item]})
        assert response.status_code == 422

    async def test_duplicate_number_is_409(self, client: AsyncClient):
        review, _ = await _with_items(client)
        again = await client.post(
            f"{REVIEWS}/{review['id']}/items", json={"items": [{**FINDING, "anchors": []}]}
        )
        assert again.status_code == 409


class TestReviewFlow:
    async def test_reply_accept_reject_keeps_history(self, client: AsyncClient, test_user: User):
        review, finding = await _with_items(client)
        base = f"{REVIEWS}/{review['id']}/items/{finding['id']}"
        reply = await client.post(f"{base}/replies", json={"body": "  On l'imprime en place.  "})
        assert reply.status_code == 201, reply.text
        assert reply.json()["body"] == "On l'imprime en place." and reply.json()["source"] == "app"
        assert reply.json()["author"]["id"] == str(test_user.id)

        accepted = await client.post(f"{base}/decision", json={"status": "accepted"})
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "accepted" and accepted.json()["status_at"]
        assert accepted.json()["status_by"]["id"] == str(test_user.id)

        rejected = await client.post(
            f"{base}/decision", json={"status": "rejected", "reason": "déjà corrigé"}
        )
        events = rejected.json()["events"]
        assert [e["kind"] for e in events] == ["comment", "decision", "decision"]
        assert (events[1]["status_from"], events[1]["status_to"]) == ("open", "accepted")
        assert (events[2]["status_from"], events[2]["status_to"]) == ("accepted", "rejected")
        assert events[2]["body"] == "déjà corrigé"

        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        assert detail["counts"] == {"open": 2, "accepted": 0, "rejected": 1}

    async def test_bad_decisions(self, client: AsyncClient):
        review, finding = await _with_items(client)
        base = f"{REVIEWS}/{review['id']}/items/{finding['id']}"
        assert (await client.post(f"{base}/decision", json={"status": "open"})).status_code == 422
        assert (await client.post(f"{base}/decision", json={"status": "maybe"})).status_code == 422
        assert (await client.post(f"{base}/replies", json={"body": "   "})).status_code == 422
        other = f"{REVIEWS}/{review['id']}/items/{uuid.uuid4()}"
        assert (
            await client.post(f"{other}/decision", json={"status": "accepted"})
        ).status_code == 404
        assert (await client.post(f"{other}/replies", json={"body": "x"})).status_code == 404

    async def test_feedback_since(self, client: AsyncClient):
        review, finding = await _with_items(client)
        base = f"{REVIEWS}/{review['id']}/items/{finding['id']}"
        await client.post(f"{base}/replies", json={"body": "premier"})
        marker = datetime.now(timezone.utc)
        await client.post(f"{base}/decision", json={"status": "accepted"})
        everything = (await client.get(f"{REVIEWS}/{review['id']}/events")).json()["items"]
        assert [e["kind"] for e in everything] == ["comment", "decision"]
        assert everything[1]["item_number"] == 3 and everything[1]["item_status"] == "accepted"
        recent = await client.get(
            f"{REVIEWS}/{review['id']}/events", params={"since": marker.isoformat()}
        )
        assert [e["kind"] for e in recent.json()["items"]] == ["decision"]
        later = (marker + timedelta(hours=1)).isoformat()
        assert (
            await client.get(f"{REVIEWS}/{review['id']}/events", params={"since": later})
        ).json()["items"] == []
        assert (
            await client.get(f"{REVIEWS}/{review['id']}/events", params={"since": "hier"})
        ).status_code == 422
        assert (await client.get(f"{REVIEWS}/{uuid.uuid4()}/events")).status_code == 404


class TestAccess:
    async def test_signed_out_is_401(self, unauthenticated_client: AsyncClient):
        some = uuid.uuid4()
        assert (await unauthenticated_client.get(REVIEWS)).status_code == 401
        assert (await unauthenticated_client.post(REVIEWS, json={"title": "x"})).status_code == 401
        assert (await unauthenticated_client.get(f"{REVIEWS}/{some}")).status_code == 401
        assert (await unauthenticated_client.get(f"{REVIEWS}/{some}/events")).status_code == 401
        assert (
            await unauthenticated_client.post(
                f"{REVIEWS}/{some}/items/{some}/decision", json={"status": "accepted"}
            )
        ).status_code == 401

    async def test_other_tenant_is_404(self, client: AsyncClient, db_session: AsyncSession):
        review, finding = await _with_items(client)
        theirs = await other_tenant(db_session)
        row = await db_session.get(PreflightReview, uuid.UUID(review["id"]))
        row.tenant_id = theirs.id
        await db_session.commit()
        assert (await client.get(f"{REVIEWS}/{review['id']}")).status_code == 404
        assert (await client.get(REVIEWS)).json()["total"] == 0
        decision = await client.post(
            f"{REVIEWS}/{review['id']}/items/{finding['id']}/decision", json={"status": "accepted"}
        )
        assert decision.status_code == 404

    async def test_viewer_reads_but_does_not_write(self, client: AsyncClient, as_role):
        review, finding = await _with_items(client)
        base = f"{REVIEWS}/{review['id']}/items/{finding['id']}"
        async with as_role(UserRole.VIEWER) as viewer:
            assert (await viewer.get(f"{REVIEWS}/{review['id']}")).status_code == 200
            assert (await viewer.post(REVIEWS, json={"title": "x"})).status_code == 403
            assert (await viewer.post(f"{base}/replies", json={"body": "x"})).status_code == 403
            assert (
                await viewer.post(f"{base}/decision", json={"status": "accepted"})
            ).status_code == 403
            assert (await viewer.delete(f"{REVIEWS}/{review['id']}")).status_code == 403

    async def test_tokens_publish_and_reply_but_never_decide(
        self,
        client: AsyncClient,
        unauthenticated_client: AsyncClient,
        db_session: AsyncSession,
        test_tenant,
        test_user: User,
    ):
        review, finding = await _with_items(client)
        base = f"{REVIEWS}/{review['id']}/items/{finding['id']}"
        _, reader = await make_token(db_session, test_tenant, test_user, ["read"])
        _, writer = await make_token(db_session, test_tenant, test_user, ["read", "write"])
        with signed_out():
            api = unauthenticated_client
            assert (
                await api.post(REVIEWS, json={"title": "x"}, headers=bearer(reader))
            ).status_code == 403
            assert (
                await api.post(REVIEWS, json={"title": "x"}, headers=bearer(writer))
            ).status_code == 201
            assert (
                await api.get(f"{REVIEWS}/{review['id']}", headers=bearer(reader))
            ).status_code == 200
            reply = await api.post(
                f"{base}/replies", json={"body": "Réponse de l'agent"}, headers=bearer(writer)
            )
            assert reply.status_code == 201 and reply.json()["source"] == "agent"
            decided = await api.post(
                f"{base}/decision", json={"status": "accepted"}, headers=bearer(writer)
            )
            assert decided.status_code == 403
            assert (
                await api.delete(f"{REVIEWS}/{review['id']}", headers=bearer(writer))
            ).status_code == 403
            feedback = await api.get(f"{REVIEWS}/{review['id']}/events", headers=bearer(reader))
            assert [e["source"] for e in feedback.json()["items"]] == ["agent"]
        stored = await db_session.scalar(select(PreflightReviewEvent))
        assert stored.source == "agent"
