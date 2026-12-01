"""The task backlog of an idea (spec 017).

Every rule about tasks lives here: ordering, filters, the closed-time rule and the
check that a linked Preflight review item belongs to the idea (or to the model made
from it). Route handlers and MCP tools only call this service.
"""

import logging
import uuid
from typing import Optional

from fastapi import status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.idea import IDEA_TASK_CLOSED, IDEA_TASK_UNFINISHED, Idea, IdeaTask
from app.models.preflight_review import PreflightReview, PreflightReviewItem
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.idea import (
    IdeaTaskCreate,
    IdeaTaskList,
    IdeaTaskResponse,
    IdeaTaskUpdate,
)
from app.services.idea_service import IdeaService, _http, _now, _user_ref

logger = logging.getLogger(__name__)


class IdeaTaskService:
    """Tasks of one tenant's ideas; instantiated per request."""

    def __init__(self, db: AsyncSession, tenant: Tenant, user: Optional[User] = None):
        self.db = db
        self.tenant = tenant
        self.user = user
        self.ideas = IdeaService(db, tenant, user)

    # ============================================
    # Loading and responses
    # ============================================

    async def _get_task(self, idea: Idea, task_id: uuid.UUID) -> IdeaTask:
        task = await self.db.scalar(
            select(IdeaTask)
            .where(
                IdeaTask.id == task_id,
                IdeaTask.idea_id == idea.id,
                IdeaTask.tenant_id == self.tenant.id,
            )
            .execution_options(populate_existing=True)
        )
        if task is None:
            raise _http(status.HTTP_404_NOT_FOUND, "Task not found")
        return task

    @staticmethod
    def to_response(task: IdeaTask) -> IdeaTaskResponse:
        """Response for one task."""
        return IdeaTaskResponse(
            id=task.id,
            idea_id=task.idea_id,
            title=task.title,
            body=task.body,
            status=task.status,
            step=task.step,
            review_item_id=task.review_item_id,
            source_entry_id=task.source_entry_id,
            created_by=_user_ref(task.created_by),
            created_at=task.created_at,
            updated_at=task.updated_at,
            closed_at=task.closed_at,
        )

    async def _check_review_item(self, idea: Idea, item_id: Optional[uuid.UUID]) -> None:
        """A linked item must be of a review of this idea or of the model made from it."""
        if item_id is None:
            return
        review = await self.db.scalar(
            select(PreflightReview)
            .join(PreflightReviewItem, PreflightReviewItem.review_id == PreflightReview.id)
            .where(
                PreflightReviewItem.id == item_id,
                PreflightReviewItem.tenant_id == self.tenant.id,
                PreflightReview.tenant_id == self.tenant.id,
            )
        )
        belongs = review is not None and (
            review.idea_id == idea.id
            or (idea.converted_model_id is not None and review.model_id == idea.converted_model_id)
        )
        if not belongs:
            raise _http(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Review item does not belong to this idea",
            )

    @staticmethod
    def _set_status(task: IdeaTask, new_status: str) -> None:
        """Closed time follows the status: set when closing, cleared when re-opening."""
        if new_status == task.status:
            return
        task.status = new_status
        task.closed_at = _now() if new_status in IDEA_TASK_CLOSED else None

    async def _commit(self, idea: Idea, task: IdeaTask) -> IdeaTaskResponse:
        idea.updated_at = _now()
        await self.db.commit()
        await self.db.refresh(task)
        return self.to_response(task)

    # ============================================
    # Operations
    # ============================================

    async def list_tasks(
        self,
        idea_id: uuid.UUID,
        status_filter: Optional[str] = None,
        step: Optional[str] = None,
    ) -> IdeaTaskList:
        """An idea's tasks: unfinished first, then by creation."""
        idea = await self.ideas.get_idea(idea_id)
        of_idea = (IdeaTask.idea_id == idea.id, IdeaTask.tenant_id == self.tenant.id)
        counts = (
            await self.db.execute(
                select(
                    func.count(IdeaTask.id),
                    func.count(case((IdeaTask.status.in_(IDEA_TASK_UNFINISHED), 1))),
                ).where(*of_idea)
            )
        ).one()
        query = select(IdeaTask).where(*of_idea).execution_options(populate_existing=True)
        if status_filter == "unfinished":
            query = query.where(IdeaTask.status.in_(IDEA_TASK_UNFINISHED))
        elif status_filter:
            query = query.where(IdeaTask.status == status_filter)
        if step:
            query = query.where(IdeaTask.step == step)
        finished_last = case((IdeaTask.status.in_(IDEA_TASK_UNFINISHED), 0), else_=1)
        rows = await self.db.scalars(
            query.order_by(finished_last, IdeaTask.created_at, IdeaTask.id)
        )
        return IdeaTaskList(
            items=[self.to_response(t) for t in rows.unique()],
            total=counts[0] or 0,
            open_count=counts[1] or 0,
        )

    async def create(self, idea_id: uuid.UUID, data: IdeaTaskCreate) -> IdeaTaskResponse:
        """Add a task to an idea."""
        idea = await self.ideas.get_idea(idea_id)
        await self._check_review_item(idea, data.review_item_id)
        task = IdeaTask(
            tenant_id=self.tenant.id,
            idea_id=idea.id,
            title=data.title,
            body=data.body,
            step=data.step,
            status="open",
            review_item_id=data.review_item_id,
            created_by_user_id=self.user.id if self.user else None,
        )
        self._set_status(task, data.status)
        self.db.add(task)
        response = await self._commit(idea, task)
        logger.info(f"Added task {task.id} to idea {idea.id}")
        return response

    async def update(
        self, idea_id: uuid.UUID, task_id: uuid.UUID, data: IdeaTaskUpdate
    ) -> IdeaTaskResponse:
        """Edit a task; status changes move its closed time."""
        idea = await self.ideas.get_idea(idea_id)
        task = await self._get_task(idea, task_id)
        fields = data.model_fields_set
        if "review_item_id" in fields:
            await self._check_review_item(idea, data.review_item_id)
            task.review_item_id = data.review_item_id
        if "title" in fields:
            task.title = data.title
        if "body" in fields:
            task.body = data.body
        if "step" in fields:
            task.step = data.step
        if "status" in fields:
            self._set_status(task, data.status)
        task.updated_at = _now()
        return await self._commit(idea, task)

    async def delete(self, idea_id: uuid.UUID, task_id: uuid.UUID) -> None:
        """Remove a task for good."""
        idea = await self.ideas.get_idea(idea_id)
        task = await self._get_task(idea, task_id)
        await self.db.delete(task)
        idea.updated_at = _now()
        await self.db.commit()
        logger.info(f"Deleted task {task_id} of idea {idea.id}")
