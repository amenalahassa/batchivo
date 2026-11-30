"""The 017 migration: catalogue prices table, RLS, and spool-less BOM lines (T005/T006/T007).

Existing bill-of-materials lines must come through untouched -- same spool,
same weight, same override -- so every existing cost is unchanged and no
per-record difference needs reporting (Constitution, Additional Constraints).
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

PARENT = "preflight_review_carry_over_v1"
REVISION = "filament_catalogue_price_v1"
TABLE = "filament_catalogue_prices"

pytestmark = pytest.mark.skipif(
    "postgres" not in os.environ.get("DATABASE_URL", ""),
    reason="the 017 migration needs PostgreSQL (RLS policies, partial index); set DATABASE_URL",
)


templates_needed(PARENT)


def _set_tenant(conn, tenant) -> None:
    conn.execute(text("SELECT set_config('app.current_tenant_id', :t, false)"), {"t": str(tenant)})


@pytest.fixture(scope="module")
def scratch():
    with scratch_database_at(PARENT, "catalogue_mig") as (engine, url):
        ids = {k: uuid.uuid4() for k in ("tenant", "type", "spool", "model", "line")}
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO tenants (id, name, slug, is_active, settings, created_at, updated_at)"
                    " VALUES (:tenant, 'Cat', 'cat-shop', true, CAST('{}' AS JSONB), now(), now())"
                ),
                ids,
            )
            _set_tenant(conn, ids["tenant"])
            material = conn.execute(text("SELECT id FROM material_types LIMIT 1")).scalar()
            if material is None:
                material = uuid.uuid4()
                conn.execute(
                    text(
                        "INSERT INTO material_types (id, name, code, created_at, updated_at)"
                        " VALUES (:id, 'PLA', 'PLA', now(), now())"
                    ),
                    {"id": material},
                )
            conn.execute(
                text(
                    "INSERT INTO filament_types (id, tenant_id, material_type_id, brand, color,"
                    " diameter, translucent, glow, has_sample, created_at, updated_at)"
                    " VALUES (:type, :tenant, :material, 'Bambu Lab', 'Black', 1.75, false, false,"
                    " false, now(), now())"
                ),
                {**ids, "material": material},
            )
            conn.execute(
                text(
                    "INSERT INTO spools (id, tenant_id, spool_id, filament_type_id, initial_weight,"
                    " current_weight, purchase_price, is_active, is_labeled, created_at, updated_at)"
                    " VALUES (:spool, :tenant, 'FIL-001', :type, 1000, 1000, 25.00, true, false,"
                    " now(), now())"
                ),
                ids,
            )
            conn.execute(
                text(
                    "INSERT INTO models (id, tenant_id, sku, name, is_active, created_at, updated_at)"
                    " VALUES (:model, :tenant, 'M-1', 'Rack', true, now(), now())"
                ),
                ids,
            )
            conn.execute(
                text(
                    "INSERT INTO model_materials (id, model_id, spool_id, weight_grams,"
                    " cost_per_gram, created_at, updated_at)"
                    " VALUES (:line, :model, :spool, 123.45, 0.0310, now(), now())"
                ),
                ids,
            )
        with alembic_against(url) as config:
            command.upgrade(config, REVISION)
        yield engine, url, ids


def test_existing_lines_are_untouched(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT spool_id, weight_grams, cost_per_gram, filament_type_id, catalogue_variant"
                " FROM model_materials WHERE id = :line"
            ),
            ids,
        ).one()
    assert row.spool_id == ids["spool"]
    assert str(row.weight_grams) == "123.45"
    assert str(row.cost_per_gram) == "0.0310"
    assert row.filament_type_id is None and row.catalogue_variant is None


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


def _insert_price(conn, ids, *, price_id=None, amount="17.99", unit="per_spool", weight="1000",
                  provenance="observed", superseded=False, variant="refill"):  # fmt: skip
    conn.execute(
        text(
            "INSERT INTO filament_catalogue_prices (id, tenant_id, filament_type_id, variant,"
            " amount, currency_code, unit, net_weight_grams, source_name, observed_at,"
            " provenance, effective_from, superseded_at)"
            " VALUES (:id, :tenant, :type, :variant, :amount, 'CAD', :unit, :weight, 'Store',"
            " '2026-11-30', :provenance, '2026-11-30',"
            " CASE WHEN :superseded THEN now() ELSE NULL END)"
        ),
        {
            **ids,
            "id": price_id or uuid.uuid4(),
            "amount": amount,
            "unit": unit,
            "weight": weight,
            "provenance": provenance,
            "superseded": superseded,
            "variant": variant,
        },
    )


@pytest.mark.parametrize(
    "kwargs,constraint",
    [
        ({"amount": "0"}, "ck_filament_catalogue_prices_amount_positive"),
        ({"unit": "per_box"}, "ck_filament_catalogue_prices_unit"),
        ({"weight": None}, "ck_filament_catalogue_prices_spool_weight"),
        ({"provenance": "rumour"}, "ck_filament_catalogue_prices_provenance"),
    ],
)
def test_check_constraints(scratch, kwargs, constraint):
    engine, _, ids = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        with pytest.raises(Exception, match=constraint):
            _insert_price(conn, ids, variant=f"v-{uuid.uuid4().hex[:6]}", **kwargs)
        conn.rollback()


def test_one_current_price_per_variant(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        _set_tenant(conn, ids["tenant"])
        _insert_price(conn, ids, variant="only-one")
        _insert_price(conn, ids, variant="only-one", superseded=True)
        with pytest.raises(Exception, match="uq_filament_catalogue_prices_current"):
            _insert_price(conn, ids, variant="only-one")
        conn.rollback()


def test_a_line_needs_a_spool_or_a_type(scratch):
    engine, _, ids = scratch
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO model_materials (id, model_id, filament_type_id, weight_grams,"
                " created_at, updated_at) VALUES (:id, :model, :type, 10, now(), now())"
            ),
            {**ids, "id": uuid.uuid4()},
        )
        with pytest.raises(Exception, match="ck_model_materials_spool_or_filament_type"):
            conn.execute(
                text(
                    "INSERT INTO model_materials (id, model_id, weight_grams, created_at,"
                    " updated_at) VALUES (:id, :model, 10, now(), now())"
                ),
                {**ids, "id": uuid.uuid4()},
            )
        conn.rollback()


def test_downgrade_removes_only_spool_less_lines(scratch):
    engine, url, ids = scratch
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO model_materials (id, model_id, filament_type_id, weight_grams,"
                " created_at, updated_at) VALUES (:id, :model, :type, 10, now(), now())"
            ),
            {**ids, "id": uuid.uuid4()},
        )
        conn.commit()
    with alembic_against(url) as config:
        command.downgrade(config, PARENT)
        with engine.connect() as conn:
            table = conn.execute(text(f"SELECT to_regclass('public.{TABLE}')")).scalar_one()
            lines = conn.execute(text("SELECT id FROM model_materials")).scalars().all()
            nullable = conn.execute(
                text(
                    "SELECT is_nullable FROM information_schema.columns"
                    " WHERE table_name = 'model_materials' AND column_name = 'spool_id'"
                )
            ).scalar_one()
        command.upgrade(config, REVISION)
    assert table is None
    assert lines == [ids["line"]]
    assert nullable == "NO"
