"""Idea task backlog tools against a mocked API (spec 017, US3)."""

import json

import pytest

from tests.mcp_server.conftest import result_error, result_json

pytestmark = pytest.mark.asyncio

IDEA = "11111111-1111-4111-8111-111111111111"
TASK = "22222222-2222-4222-8222-222222222222"
ITEM = "44444444-4444-4444-8444-444444444444"
TASKS = f"/ideas/{IDEA}/tasks"


def _body(route):
    return json.loads(route.calls.last.request.content)


async def test_add_idea_task_sends_only_set_fields(mock_api, mcp_client):
    route = mock_api.post(TASKS).respond(201, json={"id": TASK, "status": "open"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "add_idea_task", {"idea_id": IDEA, "title": "Rendus de vente", "step": "render"}
        )
    assert result_json(result) == {"id": TASK, "status": "open"}
    assert _body(route) == {"title": "Rendus de vente", "step": "render", "status": "open"}


async def test_add_idea_task_with_review_item_and_body(mock_api, mcp_client):
    route = mock_api.post(TASKS).respond(201, json={"id": TASK})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "add_idea_task",
            {"idea_id": IDEA, "title": "x", "body": "y", "review_item_id": ITEM, "status": "done"},
        )
    assert _body(route) == {"title": "x", "body": "y", "review_item_id": ITEM, "status": "done"}


async def test_list_idea_tasks_passes_filters(mock_api, mcp_client):
    route = mock_api.get(TASKS).respond(200, json={"items": [], "open_count": 0, "total": 0})
    async with mcp_client(["read"]) as client:
        result = await client.call_tool(
            "list_idea_tasks", {"idea_id": IDEA, "status": "unfinished", "step": "ship"}
        )
    assert result_json(result)["total"] == 0
    params = route.calls.last.request.url.params
    assert (params["status"], params["step"]) == ("unfinished", "ship")


async def test_list_idea_tasks_without_filters_sends_none(mock_api, mcp_client):
    route = mock_api.get(TASKS).respond(200, json={"items": [], "open_count": 0, "total": 0})
    async with mcp_client(["read"]) as client:
        await client.call_tool("list_idea_tasks", {"idea_id": IDEA})
    assert dict(route.calls.last.request.url.params) == {}


async def test_update_idea_task_ticks_it(mock_api, mcp_client):
    route = mock_api.patch(f"{TASKS}/{TASK}").respond(200, json={"id": TASK, "status": "done"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "update_idea_task", {"idea_id": IDEA, "task_id": TASK, "status": "done"}
        )
    assert result_json(result)["status"] == "done"
    assert _body(route) == {"status": "done"}


async def test_update_idea_task_clear_sends_nulls(mock_api, mcp_client):
    route = mock_api.patch(f"{TASKS}/{TASK}").respond(200, json={"id": TASK})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "update_idea_task",
            {
                "idea_id": IDEA,
                "task_id": TASK,
                "title": "Notice",
                "clear": ["step", "review_item_id"],
            },
        )
    assert _body(route) == {"title": "Notice", "step": None, "review_item_id": None}


async def test_unknown_task_reads_not_found(mock_api, mcp_client):
    mock_api.patch(f"{TASKS}/{TASK}").respond(404, json={"detail": "Task not found"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "update_idea_task", {"idea_id": IDEA, "task_id": TASK, "status": "done"}
        )
    assert "Task not found" in result_error(result)


async def test_review_item_refusal_is_readable(mock_api, mcp_client):
    mock_api.post(TASKS).respond(422, json={"detail": "Review item does not belong to this idea"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "add_idea_task", {"idea_id": IDEA, "title": "x", "review_item_id": ITEM}
        )
    assert "does not belong" in result_error(result)


def test_write_tools_need_the_write_scope():
    from app.mcp_server.client import BatchivoClient
    from app.mcp_server.server import tools_for_scopes

    client = BatchivoClient("http://unused.test", "bvt_unused")
    read = {s.name for s in tools_for_scopes(client, ["read"])}
    assert "list_idea_tasks" in read
    assert not {"add_idea_task", "update_idea_task"} & read
