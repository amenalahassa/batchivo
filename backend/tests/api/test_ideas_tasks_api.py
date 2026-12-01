"""The task backlog of an idea (spec 017, US1–US2)."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.idea import IdeaTask
from app.models.preflight_review import PreflightReview, PreflightReviewItem
from app.models.tenant import Tenant
from app.models.user import UserRole
from tests.utils.ideas import IDEAS, create_idea, idea_in, other_tenant, signed_out


@pytest.fixture(autouse=True)
def _storage(image_storage_fixture):
    """Converting an idea copies images; keep storage temporary."""
    return image_storage_fixture


def _tasks(idea_id: str) -> str:
    return f"{IDEAS}/{idea_id}/tasks"


async def _add(client: AsyncClient, idea_id: str, **body) -> dict:
    body.setdefault("title", "Rendus de vente")
    response = await client.post(_tasks(idea_id), json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def _review_item(
    db: AsyncSession, tenant: Tenant, *, idea_id=None, model_id=None
) -> PreflightReviewItem:
    review = PreflightReview(
        id=uuid.uuid4(), tenant_id=tenant.id, idea_id=idea_id, model_id=model_id, title="Revue"
    )
    item = PreflightReviewItem(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        review_id=review.id,
        kind="finding",
        number=1,
        title="Latte trop fine",
    )
    db.add(review)
    await db.flush()
    db.add(item)
    await db.commit()
    return item


# ============================================
# Create and list
# ============================================


class TestCreateAndList:
    async def test_new_task_is_open_with_author(self, client: AsyncClient):
        idea = await create_idea(client)
        task = await _add(client, idea["id"], title="  Notice  ", step="ship", body="GPSR")
        assert task["title"] == "Notice"
        assert (task["status"], task["step"], task["body"]) == ("open", "ship", "GPSR")
        assert task["closed_at"] is None and task["source_entry_id"] is None
        assert task["created_by"]["name"] == "Test User"
        assert task["idea_id"] == idea["id"]

    async def test_created_done_is_closed(self, client: AsyncClient):
        idea = await create_idea(client)
        task = await _add(client, idea["id"], status="done")
        assert task["status"] == "done" and task["closed_at"] is not None

    async def test_unfinished_first_then_creation_order_and_counts(self, client: AsyncClient):
        idea = await create_idea(client)
        first = await _add(client, idea["id"], title="A", step="render")
        second = await _add(client, idea["id"], title="B", step="ship")
        third = await _add(client, idea["id"], title="C", step="render")
        await client.patch(f"{_tasks(idea['id'])}/{first['id']}", json={"status": "done"})
        await client.patch(f"{_tasks(idea['id'])}/{third['id']}", json={"status": "in_progress"})

        body = (await client.get(_tasks(idea["id"]))).json()
        assert [t["title"] for t in body["items"]] == ["B", "C", "A"]
        assert (body["open_count"], body["total"]) == (2, 3)

        unfinished = (await client.get(_tasks(idea["id"]), params={"status": "unfinished"})).json()
        assert [t["id"] for t in unfinished["items"]] == [second["id"], third["id"]]
        assert (unfinished["open_count"], unfinished["total"]) == (2, 3)

        done = (await client.get(_tasks(idea["id"]), params={"status": "done"})).json()
        assert [t["title"] for t in done["items"]] == ["A"]

        render = (await client.get(_tasks(idea["id"]), params={"step": "render"})).json()
        assert [t["title"] for t in render["items"]] == ["C", "A"]

    async def test_idea_detail_and_list_carry_open_count(self, client: AsyncClient):
        idea = await create_idea(client)
        other = await create_idea(client, title="Other")
        await _add(client, idea["id"])
        dropped = await _add(client, idea["id"])
        await _add(client, idea["id"])
        await client.patch(f"{_tasks(idea['id'])}/{dropped['id']}", json={"status": "dropped"})

        assert (await client.get(f"{IDEAS}/{idea['id']}")).json()["open_task_count"] == 2
        listed = {i["id"]: i["open_task_count"] for i in (await client.get(IDEAS)).json()["items"]}
        assert listed == {idea["id"]: 2, other["id"]: 0}

    async def test_task_bumps_idea_updated_at(self, client: AsyncClient):
        idea = await create_idea(client)
        await _add(client, idea["id"])
        assert (await client.get(f"{IDEAS}/{idea['id']}")).json()["updated_at"] > idea["updated_at"]

    async def test_archived_idea_keeps_an_editable_backlog(self, client: AsyncClient):
        idea = await create_idea(client)
        assert (await client.delete(f"{IDEAS}/{idea['id']}")).status_code == 200
        task = await _add(client, idea["id"])
        response = await client.patch(f"{_tasks(idea['id'])}/{task['id']}", json={"status": "done"})
        assert response.status_code == 200

    @pytest.mark.parametrize(
        "body, field",
        [
            ({"title": "   "}, "title"),
            ({"title": "x" * 201}, "title"),
            ({}, "title"),
            ({"title": "x", "step": "paint"}, "step"),
            ({"title": "x", "status": "closed"}, "status"),
            ({"title": "x", "body": "y" * 20001}, "body"),
        ],
    )
    async def test_validation(self, client: AsyncClient, body, field):
        idea = await create_idea(client)
        response = await client.post(_tasks(idea["id"]), json=body)
        assert response.status_code == 422
        assert field in response.text

    async def test_list_filter_validation(self, client: AsyncClient):
        idea = await create_idea(client)
        assert (await client.get(_tasks(idea["id"]), params={"step": "paint"})).status_code == 422
        assert (
            await client.get(_tasks(idea["id"]), params={"status": "closed"})
        ).status_code == 422


# ============================================
# Update, status and closed time
# ============================================


class TestUpdate:
    async def test_tick_untick_and_drop_move_closed_at(self, client: AsyncClient):
        idea = await create_idea(client)
        task = await _add(client, idea["id"])
        url = f"{_tasks(idea['id'])}/{task['id']}"

        done = (await client.patch(url, json={"status": "done"})).json()
        assert done["status"] == "done" and done["closed_at"] is not None

        same = (await client.patch(url, json={"status": "done", "title": "Rendus"})).json()
        assert same["closed_at"] == done["closed_at"] and same["title"] == "Rendus"

        dropped = (await client.patch(url, json={"status": "dropped"})).json()
        assert dropped["closed_at"] is not None and dropped["closed_at"] >= done["closed_at"]

        reopened = (await client.patch(url, json={"status": "open"})).json()
        assert reopened["closed_at"] is None

        started = (await client.patch(url, json={"status": "in_progress"})).json()
        assert started["status"] == "in_progress" and started["closed_at"] is None

    async def test_null_clears_body_and_step_but_not_title(self, client: AsyncClient):
        idea = await create_idea(client)
        task = await _add(client, idea["id"], body="x", step="test")
        url = f"{_tasks(idea['id'])}/{task['id']}"
        cleared = (await client.patch(url, json={"body": None, "step": None})).json()
        assert cleared["body"] is None and cleared["step"] is None
        assert (await client.patch(url, json={"title": None})).status_code == 422
        assert (await client.patch(url, json={"status": None})).status_code == 422
        assert (await client.patch(url, json={"title": "  "})).status_code == 422

    async def test_review_item_of_the_idea_is_linked_and_cleared(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant: Tenant
    ):
        idea = await create_idea(client)
        item = await _review_item(db_session, test_tenant, idea_id=uuid.UUID(idea["id"]))
        task = await _add(client, idea["id"], review_item_id=str(item.id))
        assert task["review_item_id"] == str(item.id)
        url = f"{_tasks(idea['id'])}/{task['id']}"
        cleared = (await client.patch(url, json={"review_item_id": None})).json()
        assert cleared["review_item_id"] is None

    async def test_review_item_of_the_converted_model_is_accepted(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant: Tenant
    ):
        idea = await create_idea(client)
        converted = await client.post(f"{IDEAS}/{idea['id']}/convert", json={"target": "model"})
        assert converted.status_code == 201, converted.text
        item = await _review_item(
            db_session, test_tenant, model_id=uuid.UUID(converted.json()["model_id"])
        )
        task = await _add(client, idea["id"], review_item_id=str(item.id))
        assert task["review_item_id"] == str(item.id)

    async def test_review_item_elsewhere_is_refused(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant: Tenant
    ):
        idea = await create_idea(client)
        other = await create_idea(client, title="Other")
        item = await _review_item(db_session, test_tenant, idea_id=uuid.UUID(other["id"]))
        response = await client.post(
            _tasks(idea["id"]), json={"title": "x", "review_item_id": str(item.id)}
        )
        assert response.status_code == 422
        assert "does not belong" in response.text

        task = await _add(client, idea["id"])
        for item_id in (item.id, uuid.uuid4()):
            response = await client.patch(
                f"{_tasks(idea['id'])}/{task['id']}", json={"review_item_id": str(item_id)}
            )
            assert response.status_code == 422

    async def test_deleted_review_item_leaves_the_task(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant: Tenant
    ):
        idea = await create_idea(client)
        item = await _review_item(db_session, test_tenant, idea_id=uuid.UUID(idea["id"]))
        task = await _add(client, idea["id"], review_item_id=str(item.id))
        await db_session.execute(
            delete(PreflightReviewItem).where(PreflightReviewItem.id == item.id)
        )
        await db_session.commit()
        listed = (await client.get(_tasks(idea["id"]))).json()["items"]
        assert [(t["id"], t["review_item_id"]) for t in listed] == [(task["id"], None)]


# ============================================
# Delete
# ============================================


class TestDelete:
    async def test_delete_removes_the_task(self, client: AsyncClient):
        idea = await create_idea(client)
        task = await _add(client, idea["id"])
        url = f"{_tasks(idea['id'])}/{task['id']}"
        assert (await client.delete(url)).status_code == 204
        assert (await client.get(_tasks(idea["id"]))).json()["items"] == []
        assert (await client.delete(url)).status_code == 404


# ============================================
# Access: auth, roles, 404, tenants
# ============================================


class TestAccess:
    async def test_requires_authentication(
        self, client: AsyncClient, unauthenticated_client: AsyncClient
    ):
        idea = await create_idea(client)
        task = await _add(client, idea["id"])
        url = f"{_tasks(idea['id'])}/{task['id']}"
        with signed_out():
            assert (await unauthenticated_client.get(_tasks(idea["id"]))).status_code == 401
            assert (
                await unauthenticated_client.post(_tasks(idea["id"]), json={"title": "x"})
            ).status_code == 401
            assert (
                await unauthenticated_client.patch(url, json={"status": "done"})
            ).status_code == 401
            assert (await unauthenticated_client.delete(url)).status_code == 401

    async def test_viewer_reads_but_cannot_write(
        self, as_role, db_session: AsyncSession, test_tenant: Tenant
    ):
        idea = await idea_in(db_session, test_tenant)
        task = IdeaTask(id=uuid.uuid4(), tenant_id=test_tenant.id, idea_id=idea.id, title="Notice")
        db_session.add(task)
        await db_session.commit()
        url = f"{_tasks(str(idea.id))}/{task.id}"
        async with as_role(UserRole.VIEWER) as viewer:
            listed = await viewer.get(_tasks(str(idea.id)))
            assert listed.status_code == 200 and listed.json()["total"] == 1
            assert (await viewer.post(_tasks(str(idea.id)), json={"title": "x"})).status_code == 403
            assert (await viewer.patch(url, json={"status": "done"})).status_code == 403
            assert (await viewer.delete(url)).status_code == 403
        async with as_role(UserRole.MEMBER) as member:
            assert (await member.patch(url, json={"status": "done"})).status_code == 200

    async def test_unknown_idea_and_task_are_404(self, client: AsyncClient):
        idea = await create_idea(client)
        missing = uuid.uuid4()
        assert (await client.get(_tasks(str(missing)))).status_code == 404
        assert (await client.post(_tasks(str(missing)), json={"title": "x"})).status_code == 404
        url = f"{_tasks(idea['id'])}/{missing}"
        assert (await client.patch(url, json={"status": "done"})).status_code == 404
        assert (await client.delete(url)).status_code == 404

    async def test_task_under_another_idea_is_404(self, client: AsyncClient):
        idea = await create_idea(client)
        other = await create_idea(client, title="Other")
        task = await _add(client, other["id"])
        url = f"{_tasks(idea['id'])}/{task['id']}"
        assert (await client.patch(url, json={"status": "done"})).status_code == 404

    async def test_other_tenants_tasks_are_invisible(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        foreign_tenant = await other_tenant(db_session)
        foreign = await idea_in(db_session, foreign_tenant)
        task = IdeaTask(
            id=uuid.uuid4(), tenant_id=foreign_tenant.id, idea_id=foreign.id, title="Secret"
        )
        db_session.add(task)
        await db_session.commit()
        url = f"{_tasks(str(foreign.id))}/{task.id}"
        assert (await client.get(_tasks(str(foreign.id)))).status_code == 404
        assert (await client.patch(url, json={"status": "done"})).status_code == 404
        assert (await client.delete(url)).status_code == 404
