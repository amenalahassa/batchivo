"""Names and codes in the Preflight review (spec 014).

The review takes Preflight's ``codes.yaml`` (as JSON): the model's code and name,
its sub-models, and on each part ``review_part_keys`` names, its code, name,
sub-model and CAD bodies. Codes follow the nomenclature, start with the model
code and belong to one part only. Replies keep the codes as typed.
"""

import copy
import uuid

import pytest
from httpx import AsyncClient

from app.models.user import UserRole
from tests.utils.ideas import signed_out
from tests.api_token_helpers import bearer, make_token

REVIEWS = "/api/v1/preflight-reviews"
PARTS = [
    {"key": "unit_00", "label": "Étage du bas"},
    {"key": "unit_02", "label": "Bras du haut"},
    {"key": "joint_pair", "label": "Axe + bague", "placement": "standalone"},
]
CODES = {
    "model": {"code": "PSV3", "name": "Porte-sac d'escalade v3"},
    "front": "-y",
    "submodels": [
        {"code": "PSV3-S1", "name": "Étage du bas", "manual": True, "pieces": ["PSV3-P01"]},
        {"code": "PSV3-S2", "name": "Étage du haut", "pieces": ["PSV3-P03"]},
    ],
    "pieces": [
        {
            "code": "PSV3-P01",
            "name": "Étage du bas (ciseaux, plateau du sac)",
            "volume_cm3": 75.2,
            "bodies": [
                {
                    "code": "PSV3-P01.1",
                    "name": "plateau-sac",
                    "solid_index": 0,
                    "centroid_mm": [67.5, 60.0, 16.4],
                    "label": "plateau-sac",
                },
                {"code": "PSV3-P01.13", "name": "axe (milieu gauche)", "solid_index": 12},
            ],
        },
        {"code": "PSV3-P03", "name": "Bras du haut (avant gauche)", "submodel": "PSV3-S2"},
    ],
    "tests": [{"code": "PSV3-T01", "name": "Articulation axe + bague", "file": "x.stl"}],
    "retired": [],
    "review_part_keys": {"unit_00": "PSV3-P01", "unit_02": "PSV3-P03", "joint_pair": "PSV3-T01"},
}


async def _review(client: AsyncClient) -> dict:
    response = await client.post(REVIEWS, json={"title": "Porte-sac v3", "parts": PARTS})
    assert response.status_code == 201, response.text
    return response.json()


def _part(detail: dict, key: str) -> dict:
    return next(p for p in detail["parts"] if p["key"] == key)


class TestCodes:
    async def test_apply_codes_yaml(self, client: AsyncClient):
        review = await _review(client)
        response = await client.put(f"{REVIEWS}/{review['id']}/codes", json=CODES)
        assert response.status_code == 200, response.text
        detail = response.json()
        assert detail["model_code"] == "PSV3" and detail["model_name"].startswith("Porte-sac")
        assert detail["submodels"] == [
            {"code": "PSV3-S1", "name": "Étage du bas"},
            {"code": "PSV3-S2", "name": "Étage du haut"},
        ]
        base = _part(detail, "unit_00")
        assert base["code"] == "PSV3-P01" and base["submodel_code"] == "PSV3-S1"
        assert base["name"].startswith("Étage du bas") and base["label"] == "Étage du bas"
        assert base["bodies"][0] == {
            "code": "PSV3-P01.1",
            "name": "plateau-sac",
            "solid_index": 0,
            "centroid_mm": [67.5, 60.0, 16.4],
        }
        assert _part(detail, "unit_02")["submodel_code"] == "PSV3-S2"
        coupon = _part(detail, "joint_pair")
        assert coupon["code"] == "PSV3-T01" and coupon["submodel_code"] is None
        listed = (await client.get(REVIEWS)).json()["items"][0]
        assert listed["model_code"] == "PSV3"

    async def test_applying_again_is_idempotent_and_a_new_file_replaces(self, client: AsyncClient):
        review = await _review(client)
        url = f"{REVIEWS}/{review['id']}/codes"
        first = (await client.put(url, json=CODES)).json()
        again = (await client.put(url, json=CODES)).json()
        assert first["parts"] == again["parts"] and first["submodels"] == again["submodels"]
        swapped = copy.deepcopy(CODES)
        swapped["review_part_keys"] = {"unit_00": "PSV3-P03", "unit_02": "PSV3-P01"}
        response = await client.put(url, json=swapped)
        assert response.status_code == 200, response.text
        detail = response.json()
        assert _part(detail, "unit_00")["code"] == "PSV3-P03"
        assert _part(detail, "unit_02")["code"] == "PSV3-P01"
        assert _part(detail, "joint_pair")["code"] == "PSV3-T01"

    async def test_codes_at_creation(self, client: AsyncClient):
        response = await client.post(
            REVIEWS,
            json={
                "title": "x",
                "model_code": "AB12",
                "model_name": "Ab",
                "submodels": [{"code": "AB12-S1", "name": "Haut"}],
                "parts": [
                    {
                        "key": "u",
                        "label": "U",
                        "code": "AB12-P01",
                        "submodel_code": "AB12-S1",
                        "bodies": [{"code": "AB12-P01.1", "name": "bras"}],
                    }
                ],
            },
        )
        assert response.status_code == 201, response.text
        detail = response.json()
        assert detail["model_code"] == "AB12" and detail["parts"][0]["code"] == "AB12-P01"
        assert detail["parts"][0]["bodies"] == [{"code": "AB12-P01.1", "name": "bras"}]

    @pytest.mark.parametrize(
        "change, detail",
        [
            (lambda c: c["review_part_keys"].update(unit_99="PSV3-P01"), "does not have"),
            (lambda c: c["review_part_keys"].update(unit_02="PSV3-P09"), "no piece or test"),
            (lambda c: c["review_part_keys"].update(unit_02="PSV3-P01"), "already given"),
            (lambda c: c["pieces"][1].update(code="psv3-p03"), None),
            (lambda c: c["pieces"][1].update(code="XX-P03"), "model code"),
            (lambda c: c["pieces"][0]["bodies"][0].update(code="PSV3-P01-1"), None),
            (lambda c: c["submodels"].append({"code": "PSV3-S1", "name": "bis"}), "twice"),
            (lambda c: c.pop("model"), None),
        ],
    )
    async def test_bad_codes_are_422(self, client: AsyncClient, change, detail):
        review = await _review(client)
        codes = copy.deepcopy(CODES)
        change(codes)
        response = await client.put(f"{REVIEWS}/{review['id']}/codes", json=codes)
        assert response.status_code == 422, response.text
        if detail:
            assert detail in response.text

    async def test_duplicate_code_at_creation_is_409(self, client: AsyncClient):
        part = {"label": "U", "code": "AB12-P01"}
        response = await client.post(
            REVIEWS,
            json={"title": "x", "parts": [{"key": "a", **part}, {"key": "b", **part}]},
        )
        assert response.status_code in (409, 422)

    async def test_unknown_review_is_404(self, client: AsyncClient):
        response = await client.put(f"{REVIEWS}/{uuid.uuid4()}/codes", json=CODES)
        assert response.status_code == 404

    async def test_replies_keep_codes_as_typed(self, client: AsyncClient):
        review = await _review(client)
        await client.put(f"{REVIEWS}/{review['id']}/codes", json=CODES)
        items = await client.post(
            f"{REVIEWS}/{review['id']}/items",
            json={"items": [{"kind": "finding", "number": 1, "title": "Col de PSV3-P01.13"}]},
        )
        item = items.json()[0]
        body = "le col de PSV3-P01.13:col casse, voir PSV3-S2 et psv3-p03"
        await client.post(
            f"{REVIEWS}/{review['id']}/items/{item['id']}/replies", json={"body": body}
        )
        feedback = (await client.get(f"{REVIEWS}/{review['id']}/events")).json()["items"]
        assert feedback[0]["body"] == body and feedback[0]["item_title"] == "Col de PSV3-P01.13"


class TestAccess:
    async def test_signed_out_is_401(self, unauthenticated_client: AsyncClient):
        response = await unauthenticated_client.put(f"{REVIEWS}/{uuid.uuid4()}/codes", json=CODES)
        assert response.status_code == 401

    async def test_viewer_cannot_set_codes(self, client: AsyncClient, as_role):
        review = await _review(client)
        async with as_role(UserRole.VIEWER) as viewer:
            response = await viewer.put(f"{REVIEWS}/{review['id']}/codes", json=CODES)
            assert response.status_code == 403

    async def test_agent_sets_codes_with_a_write_token(
        self, client: AsyncClient, unauthenticated_client, db_session, test_tenant, test_user
    ):
        review = await _review(client)
        _, reader = await make_token(db_session, test_tenant, test_user, ["read"])
        _, writer = await make_token(db_session, test_tenant, test_user, ["read", "write"])
        url = f"{REVIEWS}/{review['id']}/codes"
        with signed_out():
            api = unauthenticated_client
            assert (await api.put(url, json=CODES, headers=bearer(reader))).status_code == 403
            assert (await api.put(url, json=CODES, headers=bearer(writer))).status_code == 200
