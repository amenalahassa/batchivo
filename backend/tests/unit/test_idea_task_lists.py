"""The step and status lists of idea tasks are one list, wherever they are repeated (017)."""

from typing import get_args

from app.mcp_server.tools import ideas as mcp_ideas
from app.models.idea import IDEA_TASK_STATUSES, IDEA_TASK_STEPS
from app.schemas.idea import IdeaTaskFilter, IdeaTaskStatus, IdeaTaskStep


def test_api_schema_lists_match_the_model():
    assert get_args(IdeaTaskStep) == IDEA_TASK_STEPS
    assert get_args(IdeaTaskStatus) == IDEA_TASK_STATUSES
    assert get_args(IdeaTaskFilter) == (*IDEA_TASK_STATUSES, "unfinished")


def test_mcp_tool_lists_match_the_model():
    assert get_args(mcp_ideas.TaskStep) == IDEA_TASK_STEPS
    assert get_args(mcp_ideas.TaskStatus) == IDEA_TASK_STATUSES
    assert get_args(mcp_ideas.TaskFilter) == (*IDEA_TASK_STATUSES, "unfinished")
