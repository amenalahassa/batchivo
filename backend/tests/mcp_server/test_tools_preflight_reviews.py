"""Preflight review tools against a mocked Batchivo API (spec 012 over 010).

Publishing runs the API's steps from local files; reading returns the review and
the operator's feedback. The agent can reply but no tool decides on an item.
"""

import json

import pytest

from tests.mcp_server.conftest import result_error, result_json

pytestmark = pytest.mark.asyncio

REVIEW = "12121212-1212-4212-8212-121212121212"
ITEM = "34343434-3434-4434-8434-343434343434"
IDEA = "66666666-6666-4666-8666-666666666666"
BASE = "/preflight-reviews"

READS = {"get_preflight_review", "list_preflight_reviews", "get_preflight_review_feedback"}
WRITES = {
    "publish_preflight_review",
    "upload_preflight_review_part",
    "upload_preflight_review_slice",
    "add_preflight_review_items",
    "reply_preflight_review_item",
}


async def _names(mcp_client, scopes):
    async with mcp_client(scopes) as client:
        return {tool.name for tool in (await client.list_tools()).tools}


async def test_scopes_and_no_decision_tool(mcp_client):
    read_only = await _names(mcp_client, ["read"])
    assert READS <= read_only and not WRITES & read_only
    everything = await _names(mcp_client, ["read", "write"])
    assert WRITES <= everything
    review_tools = {n for n in everything if "preflight_review" in n}
    assert not {n for n in review_tools if any(w in n for w in ("decide", "accept", "reject"))}


async def test_publish_runs_every_step(mock_api, mcp_client, tmp_path):
    (tmp_path / "unit_00.stl").write_bytes(b"solid x")
    (tmp_path / "cadre.gcode.3mf").write_bytes(b"PK")
    (tmp_path / "check.md").write_text("# Porte-sac", encoding="utf-8")
    create = mock_api.post(BASE).respond(201, json={"id": REVIEW})
    mesh = mock_api.put(f"{BASE}/{REVIEW}/parts/unit_00/file").respond(200, json={"key": "unit_00"})
    sliced = mock_api.post(f"{BASE}/{REVIEW}/slice-files").respond(
        201, json={"key": "2_cadre", "plates": [{"key": "2_cadre#1"}, {"key": "2_cadre#2"}]}
    )
    items = mock_api.post(f"{BASE}/{REVIEW}/items").respond(201, json=[{"id": ITEM}])
    arguments = {
        "title": "Porte-sac v3",
        "idea_id": IDEA,
        "report_path": "check.md",
        "base_dir": str(tmp_path),
        "parts": [
            {"key": "unit_00", "label": "Étage", "file_path": "unit_00.stl"},
            {"key": "joint", "label": "Axe", "placement": "standalone"},
        ],
        "slice_files": [
            {
                "key": "2_cadre",
                "label": "2 cadre",
                "variant": "supports",
                "file_path": "cadre.gcode.3mf",
            }
        ],
        "items": [
            {"kind": "finding", "number": 1, "title": "x", "anchors": [{"part_key": "unit_00"}]}
        ],
    }
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("publish_preflight_review", arguments)
    assert result_json(result) == {
        "review_id": REVIEW,
        "parts": 2,
        "meshes_uploaded": 1,
        "slice_files": 1,
        "plates": 2,
        "items": 1,
    }
    body = json.loads(create.calls[0].request.content)
    assert body["report_md"] == "# Porte-sac" and body["idea_id"] == IDEA
    assert [p["key"] for p in body["parts"]] == ["unit_00", "joint"]
    assert "file_path" not in body["parts"][0]
    assert b"unit_00.stl" in mesh.calls[0].request.content
    assert b"supports" in sliced.calls[0].request.content
    assert json.loads(items.calls[0].request.content)["items"][0]["number"] == 1


async def test_publish_names_the_failed_step(mock_api, mcp_client, tmp_path):
    (tmp_path / "a.stl").write_bytes(b"solid x")
    mock_api.post(BASE).respond(201, json={"id": REVIEW})
    mock_api.put(f"{BASE}/{REVIEW}/parts/a/file").respond(422, json={"detail": "not an STL"})
    part = {"key": "a", "label": "A", "file_path": str(tmp_path / "a.stl")}
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("publish_preflight_review", {"title": "x", "parts": [part]})
    assert "422: not an STL (step: upload mesh of part a)" in result_error(result)


async def test_publish_with_a_missing_file(mock_api, mcp_client, tmp_path):
    mock_api.post(BASE).respond(201, json={"id": REVIEW})
    part = {"key": "a", "label": "A", "file_path": str(tmp_path / "no.stl")}
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("publish_preflight_review", {"title": "x", "parts": [part]})
    assert "No file at" in result_error(result)


async def test_upload_part_and_slice(mock_api, mcp_client, tmp_path):
    stl = tmp_path / "u.stl"
    stl.write_bytes(b"solid x")
    pack = tmp_path / "p.gcode.3mf"
    pack.write_bytes(b"PK")
    mesh = mock_api.put(f"{BASE}/{REVIEW}/parts/unit_01/file").respond(200, json={"has_file": True})
    sliced = mock_api.post(f"{BASE}/{REVIEW}/slice-files").respond(201, json={"plates": []})
    async with mcp_client(["write"]) as client:
        one = await client.call_tool(
            "upload_preflight_review_part",
            {"review_id": REVIEW, "part_key": "unit_01", "file_path": str(stl)},
        )
        two = await client.call_tool(
            "upload_preflight_review_slice",
            {"review_id": REVIEW, "key": "k", "label": "K", "file_path": str(pack), "variant": "v"},
        )
    assert result_json(one)["has_file"] is True and result_json(two)["plates"] == []
    assert mesh.called and b'name="key"' in sliced.calls[0].request.content


async def test_add_items_and_reply(mock_api, mcp_client):
    added = mock_api.post(f"{BASE}/{REVIEW}/items").respond(201, json=[{"id": ITEM}])
    reply = mock_api.post(f"{BASE}/{REVIEW}/items/{ITEM}/replies").respond(
        201, json={"source": "agent"}
    )
    question = {"kind": "question", "number": 1, "title": "Charge ?"}
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "add_preflight_review_items", {"review_id": REVIEW, "items": [question]}
        )
        answer = await client.call_tool(
            "reply_preflight_review_item", {"review_id": REVIEW, "item_id": ITEM, "body": "Oui"}
        )
    assert json.loads(added.calls[0].request.content)["items"][0]["kind"] == "question"
    assert json.loads(reply.calls[0].request.content) == {"body": "Oui"}
    assert result_json(answer)["source"] == "agent"


async def test_reads(mock_api, mcp_client):
    mock_api.get(f"{BASE}/{REVIEW}").respond(200, json={"id": REVIEW})
    listed = mock_api.get(BASE).respond(200, json={"items": [], "total": 0})
    feedback = mock_api.get(f"{BASE}/{REVIEW}/events").respond(
        200, json={"review_id": REVIEW, "items": [{"kind": "decision", "status_to": "accepted"}]}
    )
    async with mcp_client(["read"]) as client:
        one = await client.call_tool("get_preflight_review", {"review_id": REVIEW})
        await client.call_tool("list_preflight_reviews", {"idea_id": IDEA})
        events = await client.call_tool(
            "get_preflight_review_feedback",
            {"review_id": REVIEW, "since": "2026-11-27T00:00:00Z"},
        )
    assert result_json(one)["id"] == REVIEW
    assert listed.calls[0].request.url.params["idea_id"] == IDEA
    assert feedback.calls[0].request.url.params["since"] == "2026-11-27T00:00:00Z"
    assert result_json(events)["items"][0]["status_to"] == "accepted"
