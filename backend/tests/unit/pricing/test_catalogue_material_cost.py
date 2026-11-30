"""A spool-less bill-of-materials line costs at its filament type's catalogue price (spec 017).

Pure engine tests: the catalogue map is what ``resolve_cost_policy`` hands the
engine on ``CostPolicy.catalogue``; here it is built by hand so the resolution
order, the variant choice, the provenance and the labelling are pinned without
a database.
"""

import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.schemas.model import CostBreakdown
from app.services.catalogue_price import CataloguePerGram, choose_price
from app.services.costing import CostingService, _item_lines
from app.services.landed_cost import material_cost_per_gram

from tests.unit.pricing.conftest import make_policy

TYPE = uuid.uuid4()


def _price(
    per_gram_books="0.02",
    variant="refill",
    provenance="observed",
    observed=date(2026, 11, 30),
    reasons=(),
) -> CataloguePerGram:
    books = Decimal(per_gram_books) if per_gram_books is not None else None
    return CataloguePerGram(
        price_id=uuid.uuid4(),
        filament_type_id=TYPE,
        label="Bambu Lab PETG Black",
        variant=variant,
        amount=Decimal("20.00"),
        currency_code="CAD",
        unit="per_spool",
        net_weight_grams=Decimal("1000"),
        per_gram=Decimal("0.02"),
        per_gram_books=books,
        fx_rate=Decimal("1") if books is not None else None,
        source_name="Bambu Lab CA store",
        source_url="https://ca.store.bambulab.com/",
        observed_at=observed,
        provenance=provenance,
        reasons=tuple(reasons),
    )


def _spool(price="30.00", weight="1000"):
    return SimpleNamespace(
        id=uuid.uuid4(),
        spool_id="S-1",
        purchase_price=Decimal(price),
        initial_weight=Decimal(weight),
        unusable_remainder_grams=None,
        filament_purchase_id=None,
    )


def _line(grams="1000", spool=None, filament_type_id=TYPE, variant=None, override=None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        spool=spool,
        spool_id=getattr(spool, "id", None),
        filament_type_id=filament_type_id,
        filament_type=SimpleNamespace(brand="Bambu Lab", color="Black"),
        catalogue_variant=variant,
        weight_grams=Decimal(grams),
        cost_per_gram=Decimal(override) if override is not None else None,
    )


def _model(*lines, waste="0", per_plate=1):
    return SimpleNamespace(
        id=uuid.uuid4(),
        materials=list(lines),
        prints_per_plate=per_plate,
        print_time_minutes=60,
        waste_grams=Decimal(waste),
    )


# ============================================
# Resolution order
# ============================================


class TestResolutionOrder:
    def test_a_spool_less_line_costs_at_the_catalogue_price(self) -> None:
        resolved = material_cost_per_gram(_line(), {TYPE: (_price(),)})
        assert resolved.cost_per_gram == Decimal("0.02")
        assert resolved.basis == "catalogue"
        assert resolved.catalogue is not None

    def test_a_spool_wins_over_the_catalogue(self) -> None:
        resolved = material_cost_per_gram(_line(spool=_spool("30.00")), {TYPE: (_price(),)})
        assert resolved.cost_per_gram == Decimal("30.00") / Decimal("1000")
        assert resolved.basis == "spool"
        assert resolved.catalogue is None

    def test_an_override_wins_over_both(self) -> None:
        resolved = material_cost_per_gram(_line(override="0.05"), {TYPE: (_price(),)})
        assert resolved.cost_per_gram == Decimal("0.05")
        assert resolved.basis == "override"

    def test_no_price_in_force_is_incomplete_not_zero(self) -> None:
        resolved = material_cost_per_gram(_line(), {})
        assert resolved.cost_per_gram is None
        assert "Bambu Lab Black" in resolved.incomplete_reasons[0]

    def test_no_catalogue_given_is_incomplete(self) -> None:
        resolved = material_cost_per_gram(_line())
        assert resolved.cost_per_gram is None
        assert resolved.incomplete_reasons

    def test_an_unconvertible_price_carries_its_reason(self) -> None:
        price = _price(per_gram_books=None, reasons=("no exchange rate from CAD to GBP",))
        resolved = material_cost_per_gram(_line(), {TYPE: (price,)})
        assert resolved.cost_per_gram is None
        assert resolved.incomplete_reasons == ("no exchange rate from CAD to GBP",)


# ============================================
# Variant choice
# ============================================


class TestVariantChoice:
    def test_no_variant_takes_the_cheapest_per_gram(self) -> None:
        refill = _price("0.018", "refill")
        spooled = _price("0.022", "with_spool")
        assert choose_price((spooled, refill), None) is refill

    def test_a_named_variant_is_used(self) -> None:
        refill = _price("0.018", "refill")
        spooled = _price("0.022", "with_spool")
        resolved = material_cost_per_gram(_line(variant="with_spool"), {TYPE: (refill, spooled)})
        assert resolved.cost_per_gram == Decimal("0.022")

    def test_a_named_variant_without_a_price_is_incomplete(self) -> None:
        resolved = material_cost_per_gram(_line(variant="with_spool"), {TYPE: (_price(),)})
        assert resolved.cost_per_gram is None
        assert "with_spool" in resolved.incomplete_reasons[0]

    def test_a_tie_goes_to_the_alphabetically_first_variant(self) -> None:
        a = _price("0.02", "a_variant")
        b = _price("0.02", "b_variant")
        assert choose_price((b, a), None) is a

    def test_uncostable_prices_are_skipped_when_choosing(self) -> None:
        dead = _price(None, "a_variant", reasons=("no rate",))
        live = _price("0.03", "b_variant")
        assert choose_price((dead, live), None) is live
        assert choose_price((dead,), None) is dead
        assert choose_price((), None) is None


# ============================================
# The engine
# ============================================


class TestTheEngine:
    def test_material_line_amount_provenance_and_basis(self) -> None:
        policy = make_policy(catalogue={TYPE: (_price("0.02"),)})
        lines = _item_lines(_model(_line("1000")), policy)
        assert lines.amount("material") == Decimal("20.00")
        material = next(line for line in lines.lines if line.key == "material")
        assert material.basis == "catalogue"
        # The weakest origin of plate count (assumed) and price (observed).
        assert material.source == "assumed"
        assert list(lines.catalogue_sources.values())[0].source_name == "Bambu Lab CA store"

    def test_divided_by_items_per_plate(self) -> None:
        policy = make_policy(catalogue={TYPE: (_price("0.02"),)})
        lines = _item_lines(_model(_line("1000"), per_plate=4), policy)
        assert lines.amount("material") == Decimal("5.00")

    def test_purge_is_charged_at_the_catalogue_average(self) -> None:
        policy = make_policy(catalogue={TYPE: (_price("0.02"),)})
        lines = _item_lines(_model(_line("1000"), waste="50"), policy)
        assert lines.amount("waste") == Decimal("1.00")
        waste = next(line for line in lines.lines if line.key == "waste")
        assert waste.basis == "catalogue"

    def test_a_spool_and_a_catalogue_line_make_a_mixed_line(self) -> None:
        policy = make_policy(catalogue={TYPE: (_price("0.02"),)})
        model = _model(_line("1000"), _line("1000", spool=_spool("30.00")))
        breakdown = CostingService.item_breakdown(model, policy=policy)
        material = next(line for line in breakdown.lines if line.key == "material")
        assert material.basis == "mixed"
        assert material.amount == Decimal("50.00")
        assert len(breakdown.catalogue_sources) == 1

    def test_breakdown_carries_the_catalogue_source(self) -> None:
        policy = make_policy(catalogue={TYPE: (_price("0.02"),)})
        breakdown: CostBreakdown = CostingService.item_breakdown(
            _model(_line("1000")), policy=policy
        )
        source = breakdown.catalogue_sources[0]
        assert source.observed_at == date(2026, 11, 30)
        assert source.provenance == "observed"
        assert source.cost_per_gram == Decimal("0.02")
        assert not any(reason.startswith("material:") for reason in breakdown.incomplete_reasons)

    def test_a_missing_price_makes_the_breakdown_incomplete(self) -> None:
        breakdown = CostingService.item_breakdown(_model(_line("1000")), policy=make_policy())
        assert not any(line.key == "material" for line in breakdown.lines)
        assert any("catalogue" in reason for reason in breakdown.incomplete_reasons)

    def test_a_spool_only_model_is_unchanged(self) -> None:
        model = _model(_line("1000", spool=_spool("30.00"), filament_type_id=None))
        without = CostingService.item_breakdown(model, policy=make_policy())
        with_catalogue = CostingService.item_breakdown(
            model, policy=make_policy(catalogue={TYPE: (_price("0.02"),)})
        )
        assert without == with_catalogue
        material = next(line for line in without.lines if line.key == "material")
        assert material.basis == "spool"
        assert without.catalogue_sources == []

    def test_a_product_bundle_carries_its_items_catalogue_sources(self) -> None:
        price = _price("0.02")
        policy = make_policy(catalogue={TYPE: (price,)})
        model = _model(_line("1000"))
        product = SimpleNamespace(
            id=uuid.uuid4(),
            product_models=[SimpleNamespace(model=model, quantity=2)],
            child_products=[],
            packaging_consumable=None,
            assembly_minutes=0,
        )
        breakdown = CostingService.product_breakdown(product, policy=policy)
        material = next(line for line in breakdown.lines if line.key == "material")
        assert material.amount == Decimal("40.00")
        assert material.basis == "catalogue"
        assert [s.price_id for s in breakdown.catalogue_sources] == [price.price_id]
