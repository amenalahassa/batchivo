"""Recurring business costs absorbed into overhead per machine-hour (spec 018).

A subscription's monthly cost joins the overhead pool, spread over the same
expected capacity, as its own line so the operator sees how much of an item's
overhead it is. A cost billed in a currency with no rate is reported missing,
never costed at parity.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.services.costing import AT_RISK_KEYS, CostingService
from app.services.provenance import FieldOrigin
from app.services.recurring_cost import RecurringCostInForce, RecurringOverhead, in_force
from tests.fixtures import golden_case as golden
from tests.unit.pricing.conftest import make_model, make_policy, make_printer

CENT = Decimal("0.01")
DAY = date(2026, 12, 1)


def _item(
    name: str = "Tooling subscription",
    monthly_books: Decimal | None = Decimal("100"),
    provenance: str = "observed",
    reasons: tuple[str, ...] = (),
) -> RecurringCostInForce:
    cost_id = uuid4()
    return RecurringCostInForce(
        cost_id=cost_id,
        series_id=cost_id,
        name=name,
        amount=Decimal("100"),
        currency_code="CAD",
        period="monthly",
        monthly_amount=Decimal("100"),
        monthly_books=monthly_books,
        fx_rate=Decimal("1") if monthly_books is not None else None,
        provenance=provenance,
        effective_from=DAY,
        reasons=reasons,
    )


def _breakdown(*items: RecurringCostInForce, **policy_overrides):
    recurring = RecurringOverhead(as_of=DAY, items=tuple(items)) if items else None
    policy = make_policy(recurring=recurring, **policy_overrides)
    return CostingService.item_breakdown(make_model(), policy=policy, printer=make_printer())


def _line(breakdown, key):
    return next((line for line in breakdown.lines if line.key == key), None)


def _hours_per_item() -> Decimal:
    return golden.PRINT_HOURS / Decimal(golden.PRINTS_PER_PLATE)


class TestTheSubscriptionsLine:
    def test_monthly_sum_is_spread_over_expected_capacity(self):
        breakdown = _breakdown(
            _item(monthly_books=Decimal("100")), _item(monthly_books=Decimal("40"))
        )
        expected = Decimal("140") / golden.EXPECTED_MONTHLY_MACHINE_HOURS * _hours_per_item()
        assert _line(breakdown, "overhead_subscriptions").amount == expected.quantize(CENT)

    def test_pool_line_is_unchanged_beside_it(self):
        without = _breakdown()
        with_subs = _breakdown(_item())
        assert _line(without, "overhead").amount == _line(with_subs, "overhead").amount
        assert with_subs.total_make_cost > without.total_make_cost

    def test_no_recurring_costs_adds_no_line(self):
        assert _line(_breakdown(), "overhead_subscriptions") is None
        assert _breakdown().recurring_costs == []

    def test_it_is_at_risk_like_the_rest_of_overhead(self):
        assert "overhead_subscriptions" in AT_RISK_KEYS

    def test_each_cost_reports_its_share(self):
        a, b = (
            _item(name="A", monthly_books=Decimal("90")),
            _item(name="B", monthly_books=Decimal("30")),
        )
        breakdown = _breakdown(a, b)
        shares = {source.name: source.per_item for source in breakdown.recurring_costs}
        rate = Decimal("120") / golden.EXPECTED_MONTHLY_MACHINE_HOURS
        assert shares["A"] == (rate * _hours_per_item() * Decimal("0.75")).quantize(CENT)
        assert shares["B"] == (rate * _hours_per_item() * Decimal("0.25")).quantize(CENT)

    def test_line_is_as_weak_as_the_weakest_subscription(self):
        def costed(*items):
            model = make_model()
            measured = {
                ("model", model.id, field): FieldOrigin(source="measured", as_of=None)
                for field in ("print_time_minutes", "prints_per_plate")
            }
            policy = make_policy(recurring=RecurringOverhead(as_of=DAY, items=items))
            breakdown = CostingService.item_breakdown(
                model, policy=policy, printer=make_printer(), origins=measured
            )
            return _line(breakdown, "overhead_subscriptions").source

        # Observed invoice + decided capacity + measured time: as weak as the policy.
        assert costed(_item(provenance="observed")) == "policy"
        assert costed(_item(provenance="observed"), _item(provenance="assumed")) == "assumed"


class TestWhenItCannotBeCosted:
    def test_missing_rate_is_reported_not_parity(self):
        reason = "Tooling subscription: no exchange rate from USD to CAD is recorded"
        breakdown = _breakdown(_item(monthly_books=None, reasons=(reason,)))
        assert _line(breakdown, "overhead_subscriptions") is None
        assert reason in breakdown.incomplete_reasons

    def test_convertible_costs_still_charge_beside_an_unconvertible_one(self):
        breakdown = _breakdown(
            _item(monthly_books=Decimal("80")),
            _item(monthly_books=None, reasons=("no rate",)),
        )
        expected = Decimal("80") / golden.EXPECTED_MONTHLY_MACHINE_HOURS * _hours_per_item()
        assert _line(breakdown, "overhead_subscriptions").amount == expected.quantize(CENT)
        assert "no rate" in breakdown.incomplete_reasons
        assert len(breakdown.recurring_costs) == 1

    def test_percentage_method_does_not_absorb_them(self):
        breakdown = _breakdown(_item(), overhead_method="percentage")
        assert _line(breakdown, "overhead_subscriptions") is None

    def test_no_pool_charges_subscriptions_and_says_the_pool_is_missing(self):
        breakdown = _breakdown(_item(), overhead_monthly_pool=None)
        assert _line(breakdown, "overhead") is None
        assert _line(breakdown, "overhead_subscriptions") is not None
        assert any("declares no monthly pool" in r for r in breakdown.incomplete_reasons)

    def test_no_capacity_charges_nothing(self):
        breakdown = _breakdown(_item(), expected_monthly_machine_hours=None)
        assert _line(breakdown, "overhead_subscriptions") is None
        assert any("no pool and capacity" in r for r in breakdown.incomplete_reasons)

    def test_no_print_time_charges_no_subscriptions(self):
        policy = make_policy(recurring=RecurringOverhead(as_of=DAY, items=(_item(),)))
        breakdown = CostingService.item_breakdown(
            make_model(print_time_minutes=None), policy=policy, printer=make_printer()
        )
        assert _line(breakdown, "overhead_subscriptions") is None


class TestTheFlatShape:
    def test_flat_overhead_includes_subscriptions(self):
        model = make_model()
        plain = CostingService.calculate_model_cost(model, policy=make_policy())
        with_subs = CostingService.calculate_model_cost(
            model,
            policy=make_policy(recurring=RecurringOverhead(as_of=DAY, items=(_item(),))),
        )
        added = Decimal("100") / golden.EXPECTED_MONTHLY_MACHINE_HOURS * _hours_per_item()
        assert with_subs.overhead_cost - plain.overhead_cost == added.quantize(Decimal("0.001"))


class TestPolicyRate:
    def test_rate_needs_per_machine_hour_and_capacity(self):
        overhead = RecurringOverhead(as_of=DAY, items=(_item(monthly_books=Decimal("80")),))
        assert make_policy(recurring=overhead).recurring_rate_per_machine_hour == (
            Decimal("80") / golden.EXPECTED_MONTHLY_MACHINE_HOURS
        )
        assert (
            make_policy(
                recurring=overhead, overhead_method="percentage"
            ).recurring_rate_per_machine_hour
            is None
        )
        assert make_policy().recurring_rate_per_machine_hour is None
        assert make_policy().recurring_monthly_total == Decimal("0")


def _row(series, start, end=None, superseded=None, created=None, name="X"):
    return SimpleNamespace(
        series_id=series,
        name=name,
        effective_from=start,
        effective_to=end,
        superseded_at=superseded,
        created_at=created or datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


class TestInForce:
    def test_latest_started_version_wins(self):
        series = uuid4()
        old = _row(series, date(2026, 1, 1), date(2026, 5, 31), datetime.now(timezone.utc))
        new = _row(series, date(2026, 6, 1))
        assert in_force([old, new], date(2026, 3, 1)) == [old]
        assert in_force([old, new], date(2026, 6, 1)) == [new]

    def test_not_started_and_ended_are_out(self):
        series = uuid4()
        future = _row(series, date(2027, 1, 1))
        ended = _row(uuid4(), date(2026, 1, 1), date(2026, 2, 1), datetime.now(timezone.utc))
        assert in_force([future, ended], date(2026, 6, 1)) == []

    def test_same_day_correction_takes_the_open_version(self):
        series = uuid4()
        stamp = datetime(2026, 6, 1, tzinfo=timezone.utc)
        closed = _row(series, date(2026, 6, 1), date(2026, 6, 1), stamp, created=stamp)
        open_ = _row(series, date(2026, 6, 1), created=stamp)
        assert in_force([closed, open_], date(2026, 6, 1)) == [open_]
