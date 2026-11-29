"""The object-library seed script (spec 016, T025): parsing and skipping duplicates."""

import json

import httpx
import pytest
import respx
import yaml

from app.mcp_server.client import BatchivoApiError, BatchivoClient
from scripts.seed_genai_library import library_entries, seed

API = "http://batchivo.test"

ASSETS = yaml.safe_load(
    """
objets:
  telephone:
    description: smartphone noir debout
    photo: {fichier: telephone.png, asset_id: 12511354-6e22-4d6c-b5c3-e2f2c6d32455}
    detoure: {fichier: telephone_detoure.png, asset_id: 619c12ad-cc0d-411b-909c-8d65a0520b0b}
  lampe_frontale:
    description: lampe frontale
    photo: {asset_id: 03cc55b2-720c-4bef-b250-0bcc5bb39f25}
cout: "x"
"""
)


def test_library_entries():
    phone, lamp = library_entries(ASSETS)
    assert phone == {
        "asset_id": "12511354-6e22-4d6c-b5c3-e2f2c6d32455",
        "name": "Phone",
        "description": "smartphone noir debout",
        "tags": ["object", "phone", "electronics"],
        "ai_generated": True,
        "cutout_asset_id": "619c12ad-cc0d-411b-909c-8d65a0520b0b",
    }
    assert lamp["name"] == "Lampe frontale" and "cutout_asset_id" not in lamp
    assert library_entries({}) == []


def test_library_entries_need_a_photo():
    with pytest.raises(ValueError, match="no photo"):
        library_entries({"objets": {"x": {"description": "d"}}})


async def test_seed_adds_and_skips_duplicates():
    client = BatchivoClient(API, "bvt_test")
    with respx.mock(base_url=f"{API}/api/v1") as router:
        route = router.post("/genai/library")
        route.side_effect = [
            httpx.Response(201, json={"id": "a"}),
            httpx.Response(409, json={"detail": {"code": "already_in_library", "message": "x"}}),
        ]
        summary = await seed(client, library_entries(ASSETS))
    await client.aclose()
    assert summary == {"added": ["Phone"], "skipped": ["Lampe frontale"]}
    assert json.loads(route.calls[0].request.content)["name"] == "Phone"


async def test_seed_stops_on_other_refusals():
    client = BatchivoClient(API, "bvt_test")
    with respx.mock(base_url=f"{API}/api/v1") as router:
        router.post("/genai/library").respond(404, json={"detail": {"code": "not_found"}})
        with pytest.raises(BatchivoApiError):
            await seed(client, library_entries(ASSETS))
    await client.aclose()
