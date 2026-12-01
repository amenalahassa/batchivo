"""The 017 migration: idea_tasks, its RLS, and « À faire » entries turned into tasks (T020)."""

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import text

from tests.integration.migration_support import (
    alembic_against,
    scratch_database_at,
    templates_needed,
)

PARENT = "preflight_review_carry_over_v1"
REVISION = "idea_tasks_v1"
MIGRATION = Path(__file__).resolve().parents[2] / "alembic/versions/20261130_idea_tasks.py"


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "")


pytestmark = pytest.mark.skipif(
    "postgres" not in _database_url(),
    reason="the 017 migration needs PostgreSQL (RLS policies); set DATABASE_URL",
)


templates_needed(PARENT)

ENTRIES = {
    "render": ("note", "À faire (render, après essais) : rendus PETG noir et gris", None),
    "ship": ("note", "À faire (ship) : notice + GPSR", None),
    "plain": ("decision", "À faire : vérifier la latte", None),
    "archived": ("note", "À faire (test) : vieux", "now()"),
    "other": ("note", "Mesure : 31 cm", None),
}


def _set_tenant(conn, tenant) -> None:
    conn.execute(text("SELECT set_config('app.current_tenant_id', :t, false)"), {"t": str(tenant)})


@pytest.fixture(scope="module")
def scratch():
    with scratch_database_at(PARENT, "idea_tasks_mig") as (engine, url):
        ids = {k: uuid.uuid4() for k in ("tenant", "other_tenant", "idea", "other_idea")}
        entries = {name: uuid.uuid4() for name in ENTRIES}
        with engine.connect() as conn:
            for key, slug in (("tenant", "tasks-shop"), ("other_tenant", "tasks-other")):
                conn.execute(
                    text(
                        "INSERT INTO tenants (id, name, slug, is_active, settings, created_at,"
                        " updated_at) VALUES (:id, 'Shop', :slug, true, CAST('{}' AS JSONB),"
                        " now(), now())"
                    ),
                    {"id": ids[key], "slug": slug},
                )
            for tenant_key, idea_key in (("tenant", "idea"), ("other_tenant", "other_idea")):
                _set_tenant(conn, ids[tenant_key])
                conn.execute(
                    text(
                        "INSERT INTO ideas (id, tenant_id, title, status, source, tags,"
                        " current_iteration, was_converted_to_model, was_converted_to_product,"
                        " created_at, updated_at) VALUES (:id, :tenant, 'Rack', 'exploring',"
                        " 'manual', CAST('[]' AS JSONB), 1, false, false, now(), now())"
                    ),
                    {"id": ids[idea_key], "tenant": ids[tenant_key]},
                )
            _set_tenant(conn, ids["tenant"])
            for name, (kind, body, archived) in ENTRIES.items():
                conn.execute(
                    text(
                        "INSERT INTO idea_entries (id, tenant_id, idea_id, kind, iteration, body,"
                        " pinned, archived_at, created_at, updated_at) VALUES (:id, :tenant,"
                        f" :idea, :kind, 1, :body, false, {archived or 'NULL'},"
                        " now() - interval '1 day', now())"
                    ),
                    {
                        "id": entries[name],
                        "tenant": ids["tenant"],
                        "idea": ids["idea"],
                        "kind": kind,
                        "body": body,
                    },
                )
            _set_tenant(conn, ids["other_tenant"])
            conn.execute(
                text(
                    "INSERT INTO idea_entries (id, tenant_id, idea_id, kind, iteration, body,"
                    " pinned, created_at, updated_at) VALUES (gen_random_uuid(), :tenant, :idea,"
                    " 'note', 1, 'À faire (ship) : autre boutique', false, now(), now())"
                ),
                {"tenant": ids["other_tenant"], "idea": ids["other_idea"]},
            )
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids, entries


def _tasks(conn, tenant) -> dict:
    # The test role may bypass RLS (superuser), so filter by tenant explicitly.
    _set_tenant(conn, tenant)
    rows = conn.execute(
        text(
            "SELECT source_entry_id, title, step, status, body, created_at < now() - interval"
            " '1 hour' FROM idea_tasks WHERE tenant_id = :t ORDER BY title"
        ),
        {"t": tenant},
    ).all()
    return {row[0]: row[1:] for row in rows}


def test_table_is_tenant_isolated(scratch):
    engine, _, _, _ = scratch
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class"
                " WHERE relname = 'idea_tasks'"
            )
        ).one()
        policy = conn.execute(
            text("SELECT count(*) FROM pg_policies WHERE tablename = 'idea_tasks'")
        ).scalar_one()
    assert row == (True, True)
    assert policy == 1


def test_todo_entries_became_open_tasks(scratch):
    engine, _, ids, entries = scratch
    with engine.connect() as conn:
        tasks = _tasks(conn, ids["tenant"])
    assert set(tasks) == {entries["render"], entries["ship"], entries["plain"]}
    assert tasks[entries["render"]][:3] == ("Rendus PETG noir et gris", "render", "open")
    assert tasks[entries["ship"]][:3] == ("Notice + GPSR", "ship", "open")
    assert tasks[entries["plain"]][:3] == ("Vérifier la latte", None, "open")
    assert tasks[entries["ship"]][3] == "À faire (ship) : notice + GPSR"
    # The task keeps the note's date.
    assert all(row[4] for row in tasks.values())


def test_each_shop_gets_its_own_tasks(scratch):
    engine, _, ids, _ = scratch
    with engine.connect() as conn:
        others = _tasks(conn, ids["other_tenant"])
    assert [row[0] for row in others.values()] == ["Autre boutique"]


def test_entries_are_kept(scratch):
    engine, _, ids, entries = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        count = conn.execute(
            text("SELECT count(*) FROM idea_entries WHERE id = ANY(:ids)"),
            {"ids": list(entries.values())},
        ).scalar_one()
    assert count == len(ENTRIES)


def test_running_the_data_step_again_adds_nothing(scratch):
    engine, _, ids, _ = scratch
    spec = importlib.util.spec_from_file_location("idea_tasks_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with engine.connect() as conn:
        assert module.migrate_todo_entries(conn) == 0
        assert len(_tasks(conn, ids["tenant"])) == 3


def test_status_and_step_checks(scratch):
    engine, _, ids, _ = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        for column, value, constraint in (
            ("status", "closed", "ck_idea_tasks_status"),
            ("step", "paint", "ck_idea_tasks_step"),
        ):
            with pytest.raises(Exception, match=constraint):
                conn.execute(
                    text(
                        f"INSERT INTO idea_tasks (id, tenant_id, idea_id, title, {column})"
                        " VALUES (gen_random_uuid(), :tenant, :idea, 'x', :value)"
                    ),
                    {"tenant": ids["tenant"], "idea": ids["idea"], "value": value},
                )


def test_downgrade_drops_the_table(scratch):
    engine, url, _, _ = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
        with engine.connect() as conn:
            exists = conn.execute(text("SELECT to_regclass('public.idea_tasks')")).scalar_one()
        command.upgrade(config, REVISION)
    assert exists is None
