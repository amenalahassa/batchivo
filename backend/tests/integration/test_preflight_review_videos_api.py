"""Preflight simulation in the review: videos, video-time anchors, replies and notes (spec 013).

A video is an mp4 of a simulated scenario with what the simulation recorded
(results, timed events, the variant's FEA table), stored as uploaded. Items can
be anchored at a time of a video; a reply can be made at a time; an operator
can add a note there. The agent publishes videos and reads replies back with
their video and time.
"""

import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.preflight_review import PreflightReview, PreflightReviewEvent
from app.models.user import User, UserRole
from app.services import preflight_review_service
from tests.api_token_helpers import bearer, make_token
from tests.utils.ideas import other_tenant, signed_out
from tests.utils.preflight_reviews import FEA, mp4_bytes, png_bytes, scenario_json

REVIEWS = "/api/v1/preflight-reviews"


@pytest.fixture(autouse=True)
def _storage(image_storage_fixture):
    return image_storage_fixture


async def _review(client: AsyncClient) -> dict:
    response = await client.post(
        REVIEWS,
        json={
            "title": "Porte-sac v3",
            "sim_report_md": "# Simulation\nporter : ok",
            "parts": [{"key": "unit_00", "label": "Cadre"}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _video(
    client: AsyncClient,
    review_id: str,
    key: str = "as_modelled.porter",
    content: bytes | None = None,
    name: str = "porter.mp4",
    poster: bytes | None = None,
    **fields,
):
    sim = scenario_json()
    data = {
        "key": key,
        "label": "Porter",
        "variant": "as_modelled",
        "variant_label": "tel que modélisé",
        "scenario": "porter",
        "duration_s": str(sim["duration_s"]),
        "fps": str(sim["fps"]),
        "results": json.dumps(sim["results"]),
        "events": json.dumps(sim["events"]),
        "fea": json.dumps(FEA),
        "camera": json.dumps(sim["camera"]),
        **fields,
    }
    files = {"file": (name, content if content is not None else mp4_bytes(), "video/mp4")}
    if poster is not None:
        files["poster"] = ("poster.png", poster, "image/png")
    return await client.post(f"{REVIEWS}/{review_id}/videos", data=data, files=files)


def _finding(**anchor) -> dict:
    return {
        "kind": "finding",
        "number": 11,
        "title": "Pic de poignée au lâcher",
        "severity": "medium",
        "anchors": [
            {"part_key": "unit_00"},
            {"video_key": "as_modelled.porter", "time_s": 1.2, "label": "pic"} | anchor,
        ],
    }


class TestVideos:
    async def test_upload_list_and_serve(self, client: AsyncClient):
        review = await _review(client)
        response = await _video(client, review["id"], poster=png_bytes())
        assert response.status_code == 201, response.text
        video = response.json()
        assert video["scenario"] == "porter" and video["variant_label"] == "tel que modélisé"
        assert video["duration_s"] == 4.0 and video["fps"] == 30
        assert video["results"]["grip_peak_n"] == 41.3
        assert video["events"][0]["kind"] == "peak" and video["fea"][0]["margin"] == 1.65
        assert video["has_poster"] is True

        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        assert [v["key"] for v in detail["videos"]] == ["as_modelled.porter"]
        assert detail["sim_report_md"].startswith("# Simulation")

        served = await client.get(f"{REVIEWS}/{review['id']}/videos/as_modelled.porter/file")
        assert served.status_code == 200 and served.headers["content-type"] == "video/mp4"
        assert served.content == mp4_bytes() and "private" in served.headers["cache-control"]
        poster = await client.get(f"{REVIEWS}/{review['id']}/videos/as_modelled.porter/poster")
        assert poster.status_code == 200 and poster.headers["content-type"] == "image/png"

    async def test_without_json_or_poster(self, client: AsyncClient):
        review = await _review(client)
        response = await client.post(
            f"{REVIEWS}/{review['id']}/videos",
            data={"key": "plier", "label": "Plier"},
            files={"file": ("plier.mp4", mp4_bytes(), "video/mp4")},
        )
        assert response.status_code == 201, response.text
        assert response.json()["results"] == {} and response.json()["events"] == []
        missing = await client.get(f"{REVIEWS}/{review['id']}/videos/plier/poster")
        assert missing.status_code == 404

    @pytest.mark.parametrize(
        "kwargs, detail",
        [
            ({"name": "porter.avi"}, "mp4"),
            ({"content": b"not a video at all"}, "MP4"),
            ({"key": "Bad Key"}, None),
            ({"results": "[1, 2]"}, "object"),
            ({"events": "{nope"}, "JSON"),
            ({"duration_s": "-1"}, None),
            ({"poster": b"GIF89a....."}, "PNG"),
        ],
    )
    async def test_refuses_bad_uploads(self, client: AsyncClient, kwargs, detail):
        review = await _review(client)
        response = await _video(client, review["id"], **kwargs)
        assert response.status_code == 422, response.text
        if detail:
            assert detail in response.text

    async def test_duplicate_key_is_409_and_unknown_is_404(self, client: AsyncClient):
        review = await _review(client)
        assert (await _video(client, review["id"])).status_code == 201
        assert (await _video(client, review["id"])).status_code == 409
        assert (await _video(client, str(uuid.uuid4()))).status_code == 404
        assert (await client.get(f"{REVIEWS}/{review['id']}/videos/nope/file")).status_code == 404

    async def test_too_large_is_413(self, client: AsyncClient, monkeypatch):
        monkeypatch.setattr(preflight_review_service, "VIDEO_MAX_BYTES", 1024)
        review = await _review(client)
        assert (await _video(client, review["id"], content=mp4_bytes(4096))).status_code == 413

    async def test_deleting_the_review_deletes_the_files(
        self, client: AsyncClient, image_storage_fixture
    ):
        review = await _review(client)
        assert (await _video(client, review["id"], poster=png_bytes())).status_code == 201
        deleted = await client.delete(f"{REVIEWS}/{review['id']}")
        assert deleted.status_code == 204
        assert (
            await client.get(f"{REVIEWS}/{review['id']}/videos/as_modelled.porter/file")
        ).status_code == 404


class TestVideoAnchors:
    async def test_item_on_part_and_video(self, client: AsyncClient):
        review = await _review(client)
        await _video(client, review["id"])
        response = await client.post(
            f"{REVIEWS}/{review['id']}/items", json={"items": [_finding()]}
        )
        assert response.status_code == 201, response.text
        anchors = response.json()[0]["anchors"]
        video = next(a for a in anchors if a["video_key"])
        assert video == video | {"video_key": "as_modelled.porter", "time_s": 1.2, "label": "pic"}
        assert any(a["part_key"] == "unit_00" for a in anchors)

    @pytest.mark.parametrize(
        "anchor, detail",
        [
            ({"video_key": "nope"}, "not in this review"),
            ({"time_s": 9.5}, "lasts 4 s"),
            ({"time_s": -0.1}, None),
            ({"layer": 3}, None),
        ],
    )
    async def test_bad_video_anchor_is_422(self, client: AsyncClient, anchor, detail):
        review = await _review(client)
        await _video(client, review["id"])
        response = await client.post(
            f"{REVIEWS}/{review['id']}/items", json={"items": [_finding(**anchor)]}
        )
        assert response.status_code == 422, response.text
        if detail:
            assert detail in response.text

    async def test_a_note_kind_cannot_be_published(self, client: AsyncClient):
        review = await _review(client)
        response = await client.post(
            f"{REVIEWS}/{review['id']}/items",
            json={"items": [{"kind": "note", "number": 1, "title": "x"}]},
        )
        assert response.status_code == 422


class TestRepliesAndNotes:
    async def _setup(self, client: AsyncClient) -> tuple[dict, dict]:
        review = await _review(client)
        await _video(client, review["id"])
        items = await client.post(f"{REVIEWS}/{review['id']}/items", json={"items": [_finding()]})
        return review, items.json()[0]

    async def test_reply_at_a_video_time(self, client: AsyncClient):
        review, finding = await self._setup(client)
        base = f"{REVIEWS}/{review['id']}/items/{finding['id']}/replies"
        reply = await client.post(
            base, json={"body": "Ici ça plie", "video_key": "as_modelled.porter", "time_s": 3.1}
        )
        assert reply.status_code == 201, reply.text
        assert reply.json()["video_key"] == "as_modelled.porter" and reply.json()["time_s"] == 3.1
        plain = await client.post(base, json={"body": "Sans temps"})
        assert plain.json()["video_key"] is None and plain.json()["time_s"] is None
        detail = (await client.get(f"{REVIEWS}/{review['id']}")).json()
        events = detail["items"][0]["events"]
        assert [e["time_s"] for e in events] == [3.1, None]

    @pytest.mark.parametrize(
        "body",
        [
            {"body": "x", "time_s": 1.0},
            {"body": "x", "video_key": "nope", "time_s": 1.0},
            {"body": "x", "video_key": "as_modelled.porter", "time_s": 99},
        ],
    )
    async def test_bad_reply_time_is_422(self, client: AsyncClient, body):
        review, finding = await self._setup(client)
        response = await client.post(
            f"{REVIEWS}/{review['id']}/items/{finding['id']}/replies", json=body
        )
        assert response.status_code == 422

    async def test_note_at_a_time_is_numbered_and_decidable(self, client: AsyncClient):
        review, _ = await self._setup(client)
        url = f"{REVIEWS}/{review['id']}/notes"
        anchor = {"video_key": "as_modelled.porter", "time_s": 2.5}
        first = await client.post(
            url, json={"body": "Le sac glisse\nvers la gauche", "anchors": [anchor]}
        )
        assert first.status_code == 201, first.text
        note = first.json()
        assert note["kind"] == "note" and note["number"] == 1
        assert note["title"] == "Le sac glisse" and note["status"] == "open"
        assert note["anchors"][0]["time_s"] == 2.5
        assert note["events"][0]["body"] == "Le sac glisse\nvers la gauche"
        assert note["events"][0]["time_s"] == 2.5
        second = await client.post(url, json={"body": "Deuxième"})
        assert second.json()["number"] == 2 and second.json()["anchors"] == []

        decided = await client.post(
            f"{REVIEWS}/{review['id']}/items/{note['id']}/decision", json={"status": "accepted"}
        )
        assert decided.status_code == 200 and decided.json()["status"] == "accepted"
        counts = (await client.get(f"{REVIEWS}/{review['id']}")).json()["counts_by_kind"]
        assert counts["note"] == {"open": 1, "accepted": 1, "rejected": 0}

    @pytest.mark.parametrize(
        "body",
        [
            {"body": "   "},
            {"body": "x", "anchors": [{"video_key": "nope", "time_s": 1}]},
            {"body": "x", "anchors": [{"part_key": "nope"}]},
        ],
    )
    async def test_bad_note_is_422(self, client: AsyncClient, body):
        review, _ = await self._setup(client)
        assert (await client.post(f"{REVIEWS}/{review['id']}/notes", json=body)).status_code == 422

    async def test_note_on_unknown_review_is_404(self, client: AsyncClient):
        response = await client.post(f"{REVIEWS}/{uuid.uuid4()}/notes", json={"body": "x"})
        assert response.status_code == 404

    async def test_feedback_carries_video_and_time(self, client: AsyncClient):
        review, finding = await self._setup(client)
        await client.post(
            f"{REVIEWS}/{review['id']}/items/{finding['id']}/replies",
            json={"body": "Ici", "video_key": "as_modelled.porter", "time_s": 1.0},
        )
        await client.post(
            f"{REVIEWS}/{review['id']}/notes",
            json={"body": "Note", "anchors": [{"video_key": "as_modelled.porter", "time_s": 2}]},
        )
        feedback = (await client.get(f"{REVIEWS}/{review['id']}/events")).json()["items"]
        assert [(e["item_kind"], e["video_key"], e["time_s"]) for e in feedback] == [
            ("finding", "as_modelled.porter", 1.0),
            ("note", "as_modelled.porter", 2.0),
        ]


class TestAccess:
    async def test_signed_out_is_401(self, unauthenticated_client: AsyncClient):
        some = uuid.uuid4()
        api = unauthenticated_client
        assert (
            await api.post(
                f"{REVIEWS}/{some}/videos",
                data={"key": "a", "label": "a"},
                files={"file": ("a.mp4", mp4_bytes(), "video/mp4")},
            )
        ).status_code == 401
        assert (await api.get(f"{REVIEWS}/{some}/videos/a/file")).status_code == 401
        assert (await api.get(f"{REVIEWS}/{some}/videos/a/poster")).status_code == 401
        assert (await api.post(f"{REVIEWS}/{some}/notes", json={"body": "x"})).status_code == 401

    async def test_other_tenant_is_404(self, client: AsyncClient, db_session: AsyncSession):
        review = await _review(client)
        await _video(client, review["id"])
        row = await db_session.get(PreflightReview, uuid.UUID(review["id"]))
        row.tenant_id = (await other_tenant(db_session)).id
        await db_session.commit()
        assert (
            await client.get(f"{REVIEWS}/{review['id']}/videos/as_modelled.porter/file")
        ).status_code == 404
        assert (await _video(client, review["id"], key="other")).status_code == 404

    async def test_viewer_watches_but_does_not_write(self, client: AsyncClient, as_role):
        review = await _review(client)
        await _video(client, review["id"])
        async with as_role(UserRole.VIEWER) as viewer:
            served = await viewer.get(f"{REVIEWS}/{review['id']}/videos/as_modelled.porter/file")
            assert served.status_code == 200
            assert (await _video(viewer, review["id"], key="x")).status_code == 403
            assert (
                await viewer.post(f"{REVIEWS}/{review['id']}/notes", json={"body": "x"})
            ).status_code == 403

    async def test_agent_uploads_and_notes_with_a_token(
        self,
        client: AsyncClient,
        unauthenticated_client: AsyncClient,
        db_session: AsyncSession,
        test_tenant,
        test_user: User,
    ):
        review = await _review(client)
        _, reader = await make_token(db_session, test_tenant, test_user, ["read"])
        _, writer = await make_token(db_session, test_tenant, test_user, ["read", "write"])
        with signed_out():
            api = unauthenticated_client
            api.headers.update(bearer(reader))
            assert (await _video(api, review["id"])).status_code == 403
            api.headers.update(bearer(writer))
            assert (await _video(api, review["id"])).status_code == 201
            api.headers.update(bearer(reader))
            served = await api.get(f"{REVIEWS}/{review['id']}/videos/as_modelled.porter/file")
            assert served.status_code == 200
            api.headers.update(bearer(writer))
            note = await api.post(f"{REVIEWS}/{review['id']}/notes", json={"body": "agent"})
            assert note.status_code == 201
        stored = await db_session.scalar(select(PreflightReviewEvent))
        assert stored.source == "agent"
