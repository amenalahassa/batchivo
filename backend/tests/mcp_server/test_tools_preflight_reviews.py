"""Preflight review tools against a mocked Batchivo API (specs 012 and 013 over 010).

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

READS = {
    "get_preflight_review",
    "list_preflight_reviews",
    "get_preflight_review_feedback",
    "get_model_vocabulary",
}
WRITES = {
    "publish_preflight_review",
    "upload_preflight_review_part",
    "upload_preflight_review_slice",
    "add_preflight_review_items",
    "reply_preflight_review_item",
    "upload_preflight_review_video",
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
        "previous_review_id": None,
        "carried_at_create": {"parts": 0, "slice_files": 0, "videos": 0},
        "parts": 2,
        "meshes_uploaded": 1,
        "slice_files": 1,
        "plates": 2,
        "videos": 0,
        "codes": False,
        "items": 1,
    }
    body = json.loads(create.calls[0].request.content)
    assert body["report_md"] == "# Porte-sac" and body["idea_id"] == IDEA
    assert body["carry_over"] is True and body.get("previous_review_id") is None
    assert [p["key"] for p in body["parts"]] == ["unit_00", "joint"]
    assert "file_path" not in body["parts"][0]
    assert b"unit_00.stl" in mesh.calls[0].request.content
    assert b"supports" in sliced.calls[0].request.content
    assert json.loads(items.calls[0].request.content)["items"][0]["number"] == 1


async def test_publish_takes_over_the_previous_review(mock_api, mcp_client):
    """Only what changed is sent; the API says what the new review carried over."""
    previous = "78787878-7878-4878-8878-787878787878"
    create = mock_api.post(BASE).respond(
        201,
        json={
            "id": REVIEW,
            "previous_review_id": previous,
            "parts": [{"key": "assemblage", "carried": True}, {"key": "rack", "carried": False}],
            "slice_files": [{"key": "rack", "carried": True}],
            "videos": [],
        },
    )
    arguments = {
        "title": "v2.3",
        "idea_id": IDEA,
        "previous_review_id": previous,
        "parts": [{"key": "rack", "label": "Rack rev B"}],
    }
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("publish_preflight_review", arguments)
    out = result_json(result)
    assert out["previous_review_id"] == previous
    assert out["carried_at_create"] == {"parts": 1, "slice_files": 1, "videos": 0}
    body = json.loads(create.calls[0].request.content)
    assert body["previous_review_id"] == previous and body["carry_over"] is True

    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "publish_preflight_review", {"title": "neuve", "idea_id": IDEA, "carry_over": False}
        )
    assert json.loads(create.calls[1].request.content)["carry_over"] is False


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


# ============================================ simulation videos (spec 013)


def _sim_output(tmp_path):
    """What `sim.py render` leaves: <out>/videos/<scenario>.mp4 + .json, <out>/fea.json."""
    videos = tmp_path / "sim" / "out" / "videos"
    videos.mkdir(parents=True)
    (videos / "porter.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom")
    (videos / "porter.json").write_text(
        json.dumps(
            {
                "scenario": "porter",
                "variant": "as_modelled",
                "duration_s": 4.0,
                "fps": 30,
                "camera": {"azimuth": 135},
                "results": {"grip_peak_n": 41.3},
                "events": [{"t": 1.2, "kind": "peak", "label": "pic"}],
            }
        ),
        encoding="utf-8",
    )
    (videos.parent / "fea.json").write_text(json.dumps([{"name": "axe", "margin": 1.6}]))
    return videos / "porter.mp4"


def _form(request) -> bytes:
    return request.content


async def test_upload_video_reads_the_scenario_files(mock_api, mcp_client, tmp_path):
    mp4 = _sim_output(tmp_path)
    route = mock_api.post(f"{BASE}/{REVIEW}/videos").respond(201, json={"key": "porter"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "upload_preflight_review_video",
            {
                "review_id": REVIEW,
                "key": "as_modelled.porter",
                "label": "Porter",
                "file_path": str(mp4),
                "variant_label": "tel que modélisé",
            },
        )
    assert result_json(result)["key"] == "porter"
    sent = _form(route.calls[0].request)
    assert b"porter.mp4" in sent and b"as_modelled" in sent and b"grip_peak_n" in sent
    assert b'"margin": 1.6' in sent and b'name="duration_s"' in sent and b"azimuth" in sent


async def test_upload_video_results_override_and_poster(mock_api, mcp_client, tmp_path):
    mp4 = _sim_output(tmp_path)
    poster = tmp_path / "poster.png"
    poster.write_bytes(b"\x89PNG....")
    route = mock_api.post(f"{BASE}/{REVIEW}/videos").respond(201, json={})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "upload_preflight_review_video",
            {
                "review_id": REVIEW,
                "key": "k",
                "label": "K",
                "file_path": str(mp4),
                "results": {"grip_peak_n": 99},
                "poster_path": str(poster),
            },
        )
    sent = _form(route.calls[0].request)
    assert b'"grip_peak_n": 99' in sent and b'name="poster"' in sent


async def test_upload_video_with_a_missing_file(mock_api, mcp_client, tmp_path):
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "upload_preflight_review_video",
            {"review_id": REVIEW, "key": "k", "label": "K", "file_path": str(tmp_path / "no.mp4")},
        )
    assert "No file at" in result_error(result)


async def test_publish_with_videos_and_sim_report(mock_api, mcp_client, tmp_path):
    mp4 = _sim_output(tmp_path)
    (tmp_path / "sim" / "sim.md").write_text("# Simulation", encoding="utf-8")
    create = mock_api.post(BASE).respond(201, json={"id": REVIEW})
    video = mock_api.post(f"{BASE}/{REVIEW}/videos").respond(201, json={})
    items = mock_api.post(f"{BASE}/{REVIEW}/items").respond(201, json=[{"id": ITEM}])
    finding = {
        "kind": "finding",
        "number": 11,
        "title": "Pic",
        "anchors": [{"video_key": "as_modelled.porter", "time_s": 1.2}],
    }
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "publish_preflight_review",
            {
                "title": "x",
                "base_dir": str(tmp_path),
                "sim_report_path": "sim/sim.md",
                "videos": [
                    {
                        "key": "as_modelled.porter",
                        "label": "Porter",
                        "file": str(mp4.relative_to(tmp_path)),
                    }
                ],
                "items": [finding],
            },
        )
    assert result_json(result)["videos"] == 1
    assert json.loads(create.calls[0].request.content)["sim_report_md"] == "# Simulation"
    assert b'name="sort_order"' in video.calls[0].request.content
    assert video.calls[0] is not None and items.called
    sent_anchor = json.loads(items.calls[0].request.content)["items"][0]["anchors"][0]
    assert sent_anchor == {"video_key": "as_modelled.porter", "time_s": 1.2}


async def test_publish_names_the_failed_video(mock_api, mcp_client, tmp_path):
    mp4 = _sim_output(tmp_path)
    mock_api.post(BASE).respond(201, json={"id": REVIEW})
    mock_api.post(f"{BASE}/{REVIEW}/videos").respond(422, json={"detail": "not an MP4"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "publish_preflight_review",
            {"title": "x", "videos": [{"key": "v", "label": "V", "file": str(mp4)}]},
        )
    assert "422: not an MP4 (step: upload video v)" in result_error(result)


async def test_reply_at_a_video_time(mock_api, mcp_client):
    reply = mock_api.post(f"{BASE}/{REVIEW}/items/{ITEM}/replies").respond(201, json={})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "reply_preflight_review_item",
            {
                "review_id": REVIEW,
                "item_id": ITEM,
                "body": "Ici",
                "video_key": "as_modelled.porter",
                "time_s": 2.5,
            },
        )
    assert json.loads(reply.calls[0].request.content) == {
        "body": "Ici",
        "video_key": "as_modelled.porter",
        "time_s": 2.5,
    }


# ============================================ names and codes (spec 014)

CODES_YAML = """
model:
  code: PSV3
  name: Porte-sac
submodels:
- code: PSV3-S1
  name: Étage du bas
  pieces: [PSV3-P01]
pieces:
- code: PSV3-P01
  name: Étage du bas
  bodies:
  - code: PSV3-P01.1
    name: plateau-sac
review_part_keys:
  unit_00: PSV3-P01
"""


async def test_update_codes_from_a_yaml_file(mock_api, mcp_client, tmp_path):
    (tmp_path / "codes.yaml").write_text(CODES_YAML, encoding="utf-8")
    route = mock_api.put(f"{BASE}/{REVIEW}/codes").respond(200, json={"model_code": "PSV3"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "update_preflight_review_codes",
            {"review_id": REVIEW, "codes_path": str(tmp_path / "codes.yaml")},
        )
    assert result_json(result)["model_code"] == "PSV3"
    sent = json.loads(route.calls[0].request.content)
    assert sent["review_part_keys"] == {"unit_00": "PSV3-P01"}
    assert sent["pieces"][0]["bodies"][0]["name"] == "plateau-sac"


async def test_update_codes_inline_and_bad_arguments(mock_api, mcp_client, tmp_path):
    route = mock_api.put(f"{BASE}/{REVIEW}/codes").respond(200, json={})
    codes = {"model": {"code": "AB"}, "review_part_keys": {}}
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "update_preflight_review_codes", {"review_id": REVIEW, "codes": codes}
        )
        neither = await client.call_tool("update_preflight_review_codes", {"review_id": REVIEW})
        missing = await client.call_tool(
            "update_preflight_review_codes",
            {"review_id": REVIEW, "codes_path": str(tmp_path / "none.yaml")},
        )
    assert json.loads(route.calls[0].request.content) == codes
    assert "either codes" in result_error(neither)
    assert "could not be read" in result_error(missing)


async def test_publish_sets_codes_before_items(mock_api, mcp_client, tmp_path):
    (tmp_path / "codes.yaml").write_text(CODES_YAML, encoding="utf-8")
    order = []
    mock_api.post(BASE).mock(
        side_effect=lambda r: (
            order.append("create") or __import__("httpx").Response(201, json={"id": REVIEW})
        )
    )
    mock_api.put(f"{BASE}/{REVIEW}/codes").mock(
        side_effect=lambda r: order.append("codes") or __import__("httpx").Response(200, json={})
    )
    mock_api.post(f"{BASE}/{REVIEW}/items").mock(
        side_effect=lambda r: (
            order.append("items") or __import__("httpx").Response(201, json=[{"id": ITEM}])
        )
    )
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "publish_preflight_review",
            {
                "title": "x",
                "base_dir": str(tmp_path),
                "codes_path": "codes.yaml",
                "parts": [{"key": "unit_00", "label": "U"}],
                "items": [{"kind": "finding", "number": 1, "title": "Col de PSV3-P01.1"}],
            },
        )
    assert result_json(result)["codes"] is True
    assert order == ["create", "codes", "items"]


# ============================================ comments and vocabulary (spec 015)


async def test_vocabulary_and_anchored_feedback(mock_api, mcp_client):
    model = "7f1e1c1a-0000-4000-8000-000000000015"
    vocab = mock_api.get(f"{BASE}/vocabulary").respond(
        200, json={"model_code": "PSV3", "pieces": [{"code": "PSV3-P03"}]}
    )
    anchor = {"code": "PSV3-P03.2:col", "part_key": "unit_02", "sketch_entry_id": None}
    mock_api.get(f"{BASE}/{REVIEW}/events").respond(
        200,
        json={"review_id": REVIEW, "items": [{"item_kind": "note", "item_anchors": [anchor]}]},
    )
    async with mcp_client(["read"]) as client:
        read = await client.call_tool("get_model_vocabulary", {"model_id": model})
        events = await client.call_tool("get_preflight_review_feedback", {"review_id": REVIEW})
    assert vocab.calls[0].request.url.params["model_id"] == model
    assert result_json(read)["pieces"][0]["code"] == "PSV3-P03"
    assert result_json(events)["items"][0]["item_anchors"] == [anchor]


async def test_items_may_sit_on_a_code_or_a_sketch(mock_api, mcp_client):
    added = mock_api.post(f"{BASE}/{REVIEW}/items").respond(201, json=[])
    anchors = [{"code": "PSV3-S2"}, {"sketch_entry_id": IDEA, "position": [0.5, 0.5]}]
    async with mcp_client(["read", "write"]) as client:
        await client.call_tool(
            "add_preflight_review_items",
            {
                "review_id": REVIEW,
                "items": [{"kind": "finding", "number": 1, "title": "x", "anchors": anchors}],
            },
        )
    assert json.loads(added.calls[0].request.content)["items"][0]["anchors"] == anchors
