"""Billable weight: the greater of actual and volumetric weight (spec 019).

A carrier bills a parcel at max(actual, L·W·H cm³ / divisor kg). The divisor
is data on the profile -- seeded from the carrier's tariff per service and
superseded with it -- never a constant in the engine. A container with no
outer size keeps the weight-only figure and says so.
"""

from datetime import date
from decimal import Decimal

from app.models.shipping_profile import ShippingProfile
from app.schemas.postage_weight import PostageWeightResponse
from app.services.catalogue_data import tariff
from app.services.dims import Dims, Parcel
from app.services.postage import (
    NO_PARCEL_DIMENSIONS,
    ParcelWeight,
    Postage,
    _price,
    price_parcels,
)

ON = date(2026, 12, 1)
#: The flat-packed rack's box: 38 × 30 × 38 cm outside = 43 320 cm³.
RACK_BOX = Dims(Decimal("380"), Decimal("300"), Decimal("380"))


def _profile(
    cost: str, low: str = "0", high: str | None = None, divisor: str | None = None
) -> ShippingProfile:
    return ShippingProfile(
        name="Parcel",
        destination_zone="domestic",
        weight_bracket_min_grams=Decimal(low),
        weight_bracket_max_grams=None if high is None else Decimal(high),
        postage_cost=Decimal(cost),
        effective_from=date(2026, 1, 1),
        volumetric_divisor=None if divisor is None else Decimal(divisor),
    )


def _parcel(grams: str, outer: Dims | None = RACK_BOX) -> Parcel:
    return Parcel(grams=Decimal(grams), outer=outer)


# ============================================
# The profile's arithmetic
# ============================================


class TestVolumetricWeight:
    def test_regular_parcel_divides_by_6000(self):
        profile = _profile("20", divisor="6000")
        assert profile.volumetric_grams(_parcel("4000")) == Decimal("7220")
        assert profile.chargeable_grams(_parcel("4000")) == Decimal("7220")

    def test_expedited_divides_by_5000(self):
        profile = _profile("20", divisor="5000")
        assert profile.volumetric_grams(_parcel("4000")) == Decimal("8664")

    def test_a_heavy_small_parcel_is_billed_on_its_actual_weight(self):
        profile = _profile("20", divisor="5000")
        small = Dims(Decimal("100"), Decimal("100"), Decimal("100"))  # 1000 cm³ → 200 g
        assert profile.chargeable_grams(_parcel("900", small)) == Decimal("900")

    def test_no_divisor_means_weight_only(self):
        assert _profile("20").volumetric_grams(_parcel("4000")) is None
        assert _profile("20").chargeable_grams(_parcel("4000")) == Decimal("4000")

    def test_no_outer_size_means_weight_only(self):
        profile = _profile("20", divisor="5000")
        assert profile.volumetric_grams(_parcel("4000", None)) is None
        assert profile.chargeable_grams(_parcel("4000", None)) == Decimal("4000")

    def test_exact_decimals_not_floats(self):
        odd = Dims(Decimal("333.3"), Decimal("222.2"), Decimal("111.1"))
        grams = _profile("1", divisor="6000").volumetric_grams(_parcel("1", odd))
        assert isinstance(grams, Decimal)
        assert grams == Decimal("333.3") * Decimal("222.2") * Decimal("111.1") / Decimal("6000")


# ============================================
# Pricing reads the bracket at the billable weight
# ============================================


class TestBillableWeightPicksTheBracket:
    PROFILES = [
        _profile("30.00", "0", "5000", divisor="5000"),
        _profile("50.00", "5000", "10000", divisor="5000"),
    ]

    def test_a_bulky_light_parcel_is_priced_on_its_volume(self):
        found = price_parcels(self.PROFILES, [_parcel("4000")], zone=None, as_of=ON)
        assert found.amount == Decimal("50.00")
        (weight,) = found.parcels
        assert weight.actual_grams == Decimal("4000")
        assert weight.volumetric_grams == Decimal("8664")
        assert weight.billable_grams == Decimal("8664")
        assert weight.volumetric_divisor == Decimal("5000")
        assert weight.volumetric_applies
        assert weight.outer == RACK_BOX
        assert found.notes == ()

    def test_without_dimensions_it_is_weight_only_with_a_note(self):
        found = price_parcels(self.PROFILES, [_parcel("4000", None)], zone=None, as_of=ON)
        assert found.amount == Decimal("30.00")
        assert found.notes == (NO_PARCEL_DIMENSIONS,)
        assert found.billable_grams == Decimal("4000")
        assert found.volumetric_grams is None

    def test_volume_beyond_every_bracket_is_a_gap_not_a_price(self):
        huge = Dims(Decimal("1000"), Decimal("1000"), Decimal("1000"))  # 200 kg volumetric
        found = price_parcels(self.PROFILES, [_parcel("4000", huge)], zone=None, as_of=ON)
        assert not found.known
        assert found.parcels == ()
        assert found.billable_grams is None
        assert "unknown rather than zero" in found.reason

    def test_several_parcels_sum_their_weights(self):
        found = price_parcels(
            self.PROFILES, [_parcel("4000"), _parcel("1000", None)], zone=None, as_of=ON
        )
        assert found.amount == Decimal("80.00")
        assert found.actual_grams == Decimal("5000")
        assert found.volumetric_grams == Decimal("8664")
        assert found.billable_grams == Decimal("9664")
        assert NO_PARCEL_DIMENSIONS in found.notes

    def test_a_single_price_carries_its_service(self):
        profile = _profile("12.00", divisor="6000")
        profile.catalogue_carrier, profile.service = "canada_post", "regular_parcel"
        profile.tariff_version = ON
        found = _price([profile], _parcel("4000"), zone=None, as_of=ON)
        assert found.parcels[0].service == "canada_post:regular_parcel"


# ============================================
# The breakdown the margin screen reads
# ============================================


class TestPostageWeightResponse:
    def test_rounded_once_at_the_edge(self):
        weight = ParcelWeight(
            actual_grams=Decimal("4000"),
            volumetric_grams=Decimal("7220.04"),
            billable_grams=Decimal("7220.04"),
            volumetric_divisor=Decimal("6000"),
            service="canada_post:regular_parcel",
            outer=RACK_BOX,
        )
        body = PostageWeightResponse.of(Postage(Decimal("20"), parcels=(weight,)))
        assert body is not None
        assert body.billable_grams == Decimal("7220.0")
        assert body.parcels[0].outer_length_mm == Decimal("380")
        assert body.parcels[0].volumetric_applies is True

    def test_a_gap_has_no_weights(self):
        assert PostageWeightResponse.of(Postage(None, reason="no weight")) is None


# ============================================
# The Canada Post tariff carries the divisors as data
# ============================================


def test_canada_post_expedited_divisor_is_superseded_to_5000():
    old = tariff("canada_post", date(2026, 9, 7))
    new = tariff("canada_post", date(2026, 12, 1))
    divisor = {s.key: s.volumetric_divisor for s in new.services}
    assert divisor["expedited_parcel"] == Decimal("5000")
    assert {s.key: s.volumetric_divisor for s in old.services}["expedited_parcel"] == Decimal(
        "6000"
    )
    # The services both editions price are unchanged: only the divisor moved.
    assert [z.brackets for s in old.services for z in s.zones] == [
        z.brackets for s in new.services if old.service(s.key) for z in s.zones
    ]


def test_canada_post_regular_parcel_is_priced_by_rate_code():
    """Domestic parcels (2026-12-01 edition): 128 rate codes, 0-30 kg, divisor 6000."""
    service = tariff("canada_post", date(2026, 12, 1)).service("regular_parcel")
    assert service is not None
    assert service.volumetric_divisor == Decimal("6000")
    zones = {z.zone: z for z in service.zones}
    assert len(zones) == 128
    assert {"A01", "C05", "N05", "T02"} <= set(zones)

    def price(code: str, grams: str) -> Decimal:
        return next(b.price for b in zones[code].brackets if b.max_grams == Decimal(grams))

    # Spot checks against the consumer guide, printed pages 18 and 21.
    assert price("A01", "500") == Decimal("11.24")
    assert price("C05", "10000") == Decimal("23.20")
    assert price("N05", "30000") == Decimal("71.97")
    assert all(z.brackets[-1].max_grams == Decimal("30000") for z in service.zones)


class TestQuoteZone:
    """A quote with no destination uses the shop's quote zone, when one is set."""

    def test_read_from_settings(self):
        from types import SimpleNamespace

        from app.services.postage import quote_zone_for

        assert quote_zone_for(SimpleNamespace(settings={"postage": {"quote_zone": "A3"}})) == "A3"
        assert quote_zone_for(SimpleNamespace(settings={"postage": {}})) is None
        assert quote_zone_for(SimpleNamespace(settings=None)) is None
        assert quote_zone_for(None) is None

    async def test_a_product_quote_passes_it_and_an_explicit_zone_wins(self, monkeypatch):
        from types import SimpleNamespace

        from app.services import postage

        seen: list = []

        async def fake_order(db, tenant, lines, *, as_of, destination, zone):
            seen.append(zone)
            return postage.Postage(None, reason="test")

        monkeypatch.setattr(postage, "postage_for_order", fake_order)
        tenant = SimpleNamespace(settings={"postage": {"quote_zone": "A3"}})
        await postage.postage_for_product(None, tenant, object())
        await postage.postage_for_product(None, tenant, object(), zone="us")
        assert seen == ["A3", "us"]
