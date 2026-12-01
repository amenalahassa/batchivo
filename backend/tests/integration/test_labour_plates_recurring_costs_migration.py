"""The 018 migration: plates per run on models, and the recurring costs table.

Every existing model comes through with one plate per run, which is how it was
costed before, so no cost moves. The new table is tenant-isolated with forced
row-level security, and its CHECKs refuse what could not be costed.
"""

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import text

from tests.integration.migration_support import (
    alembic_against,
    scratch_database_at,
    templates_needed,
)

PARENT = "merge_idea_tasks_catalogue_v1"
REVISION = "labour_plates_recurring_costs_v1"
TABLE = "recurring_costs"

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the 018 migration needs PostgreSQL (RLS policies, partial index); set DATABASE_URL",
)


templates_needed(PARENT)


def _set_tenant(conn, tenant) -> None:
    conn.execute(text("SELECT set_config('app.current_tenant_id', :t, false)"), {"t": str(tenant)})


@pytest.fixture(scope="module")
def scratch():
    with scratch_database_at(PARENT, "recurring_mig") as (engine, url):
        ids = {k: uuid.uuid4() for k in ("tenant", "model")}
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO tenants (id, name, slug, is_active, settings, created_at, updated_at)"
                    " VALUES (:tenant, 'Rec', 'rec-shop', true, CAST('{}' AS JSONB), now(), now())"
                ),
                ids,
            )
            _set_tenant(conn, ids["tenant"])
            conn.execute(
                text(
                    "INSERT INTO models (id, tenant_id, sku, name, is_active, created_at, updated_at)"
                    " VALUES (:model, :tenant, 'SCH', 'Rack', true, now(), now())"
                ),
                ids,
            )
            conn.commit()
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids


def test_existing_models_get_one_plate_per_run(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        plates = conn.execute(
            text("SELECT plates_per_run FROM models WHERE id = :model"), ids
        ).scalar_one()
    assert plates == 1


def test_plates_per_run_below_one_is_refused(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        with pytest.raises(Exception, match="check_model_plates_per_run_positive"):
            conn.execute(text("UPDATE models SET plates_per_run = 0 WHERE id = :model"), ids)
        conn.rollback()


def test_table_is_tenant_isolated(scratch):
    engine, _, _ = scratch
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"),
            {"t": TABLE},
        ).one()
        policies = conn.execute(
            text("SELECT count(*) FROM pg_policies WHERE tablename = :t"), {"t": TABLE}
        ).scalar_one()
    assert row == (True, True)
    assert policies == 1


def _insert(conn, ids, *, series=None, amount="20", period="monthly", provenance="observed",
            superseded=False):  # fmt: skip
    conn.execute(
        text(
            "INSERT INTO recurring_costs (id, tenant_id, series_id, name, amount, currency_code,"
            " period, provenance, effective_from, superseded_at)"
            " VALUES (:id, :tenant, :series, 'Tooling', :amount, 'USD', :period, :provenance,"
            " '2026-12-01', CASE WHEN :superseded THEN now() ELSE NULL END)"
        ),
        {
            **ids,
            "id": uuid.uuid4(),
            "series": series or uuid.uuid4(),
            "amount": amount,
            "period": period,
            "provenance": provenance,
            "superseded": superseded,
        },
    )


@pytest.mark.parametrize(
    "kwargs,constraint",
    [
        ({"amount": "0"}, "ck_recurring_costs_amount_positive"),
        ({"period": "weekly"}, "ck_recurring_costs_period"),
        ({"provenance": "rumour"}, "ck_recurring_costs_provenance"),
    ],
)
def test_check_constraints(scratch, kwargs, constraint):
    engine, _, ids = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        with pytest.raises(Exception, match=constraint):
            _insert(conn, ids, **kwargs)
        conn.rollback()


def test_one_current_version_per_series(scratch):
    engine, _, ids = scratch
    series = uuid.uuid4()
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        _insert(conn, ids, series=series)
        _insert(conn, ids, series=series, superseded=True)
        with pytest.raises(Exception, match="uq_recurring_costs_current"):
            _insert(conn, ids, series=series)
        conn.rollback()


def test_downgrade_removes_table_and_column(scratch):
    engine, url, _ = scratch
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
        with engine.connect() as conn:
            table = conn.execute(text(f"SELECT to_regclass('public.{TABLE}')")).scalar_one()
            column = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.columns"
                    " WHERE table_name = 'models' AND column_name = 'plates_per_run'"
                )
            ).scalar_one()
        assert table is None
        assert column == 0
        command.upgrade(config, REVISION)
