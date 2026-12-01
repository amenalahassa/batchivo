"""Per-plate labor on an item a run prints across several plates (spec 018).

A shoe rack printed as 28 plates is prepared 28 times for every rack: the
per-plate figure is charged once per plate of the run, divided by what one
plate makes. Print time and material are the whole run's and do not multiply.
"""

from decimal import Decimal

import pytest

from app.services.costing import CostingService, _labor_hours
from app.services.provenance import FieldOrigin
from tests.unit.pricing.conftest import make_model, make_policy, make_printer

RATE = Decimal("25")


def _amounts(breakdown) -> dict[str, Decimal]:
    return {line.key: line.amount for line in breakdown.lines}


def _breakdown(**overrides):
    model = make_model(
        prints_per_plate=1,
        labor_hours_per_item=Decimal("0"),
        packing_hours_per_item=Decimal("0"),
        expected_yield=Decimal("1.0"),
        **overrides,
    )
    return model, CostingService.item_breakdown(
        model,
        policy=make_policy(print_labor_rate=RATE, finishing_labor_rate=RATE),
        printer=make_printer(),
    )


class TestHandlingHours:
    def test_per_plate_labor_is_charged_once_per_plate_of_the_run(self):
        model = make_model(
            prints_per_plate=1,
            plates_per_run=28,
            labor_hours_per_plate=Decimal("0.05"),
            labor_hours_per_item=Decimal("0.5"),
        )
        hours = _labor_hours(model, Decimal("1"))
        assert hours["handling"] == Decimal("0.5") + Decimal("0.05") * 28

    def test_run_labor_divides_across_what_one_plate_makes(self):
        model = make_model(
            prints_per_plate=4,
            plates_per_run=2,
            labor_hours_per_plate=Decimal("0.2"),
            labor_hours_per_item=Decimal("0"),
        )
        assert _labor_hours(model, Decimal("4"))["handling"] == Decimal("0.2") * 2 / 4

    @pytest.mark.parametrize("plates", [None, 0, -3, 1])
    def test_missing_or_nonsensical_count_is_one_plate(self, plates):
        model = make_model(
            prints_per_plate=1,
            plates_per_run=plates,
            labor_hours_per_plate=Decimal("0.1"),
            labor_hours_per_item=Decimal("0"),
        )
        assert _labor_hours(model, Decimal("1"))["handling"] == Decimal("0.1")

    def test_assembly_per_item_is_not_multiplied_by_plates(self):
        model = make_model(
            prints_per_plate=1,
            plates_per_run=28,
            labor_hours_per_plate=Decimal("0"),
            labor_hours_per_item=Decimal("0.75"),
            finishing_hours_per_item=Decimal("0.25"),
        )
        hours = _labor_hours(model, Decimal("1"))
        assert hours["handling"] == Decimal("0.75")
        assert hours["finishing"] == Decimal("0.25")


class TestTheCost:
    def test_handling_line_reflects_every_plate(self):
        _, one = _breakdown(plates_per_run=1, labor_hours_per_plate=Decimal("0.05"))
        _, many = _breakdown(plates_per_run=28, labor_hours_per_plate=Decimal("0.05"))
        assert _amounts(one)["labor_handling"] == (Decimal("0.05") * RATE).quantize(Decimal("0.01"))
        assert _amounts(many)["labor_handling"] == (Decimal("0.05") * 28 * RATE).quantize(
            Decimal("0.01")
        )

    def test_machine_material_and_overhead_do_not_multiply(self):
        _, one = _breakdown(plates_per_run=1, labor_hours_per_plate=Decimal("0.05"))
        _, many = _breakdown(plates_per_run=28, labor_hours_per_plate=Decimal("0.05"))
        for key in ("material", "waste", "machine", "overhead"):
            assert _amounts(one)[key] == _amounts(many)[key], key

    def test_one_plate_costs_exactly_as_before_the_field(self):
        _, before = _breakdown(labor_hours_per_plate=Decimal("0.05"))
        _, after = _breakdown(plates_per_run=1, labor_hours_per_plate=Decimal("0.05"))
        assert before.total_make_cost == after.total_make_cost

    def test_handling_line_is_as_weak_as_the_plate_count(self):
        model = make_model(
            prints_per_plate=1,
            plates_per_run=28,
            labor_hours_per_plate=Decimal("0.05"),
            labor_hours_per_item=Decimal("0"),
            packing_hours_per_item=Decimal("0"),
        )
        measured = {
            ("model", model.id, field): FieldOrigin(source="measured", as_of=None)
            for field in (
                "labor_hours_per_item",
                "prints_per_plate",
                "print_time_minutes",
            )
        }
        breakdown = CostingService.item_breakdown(
            model,
            policy=make_policy(),
            printer=make_printer(),
            origins=measured,
        )
        handling = next(line for line in breakdown.lines if line.key == "labor_handling")
        # plates_per_run has no recorded origin, so it is assumed and so is the line.
        assert handling.source == "assumed"
