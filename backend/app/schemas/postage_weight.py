"""The weights a postage was charged on, for the margin and solve screens (spec 019).

A carrier bills a parcel at the greater of its actual weight and its
volumetric weight (outer L·W·H in cm³ over the service's divisor). A bulky,
light parcel -- a flat-packed rack in a 38 cm box -- is priced on its volume,
and a screen that showed only the item's weight could not explain the postage.
These figures come from :mod:`app.services.postage`; nothing is computed here
but the rounding at the edge.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Optional

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from app.services.postage import ParcelWeight, Postage

TENTH = Decimal("0.1")


def _grams(value: Optional[Decimal]) -> Optional[Decimal]:
    return value.quantize(TENTH, rounding=ROUND_HALF_UP) if value is not None else None


class ParcelWeightResponse(BaseModel):
    """One priced parcel: its actual, volumetric and billable weight."""

    service: Optional[str] = Field(
        None, description="The service that priced it, e.g. canada_post:expedited_parcel"
    )
    actual_grams: Decimal = Field(..., description="Packed weight: items plus packaging")
    volumetric_grams: Optional[Decimal] = Field(
        None,
        description=(
            "Outer volume over the service's divisor; null when the service charges "
            "by weight only or the container has no outer size recorded"
        ),
    )
    billable_grams: Decimal = Field(..., description="The greater of the two: what was charged")
    volumetric_divisor: Optional[Decimal] = Field(
        None, description="cm³ per kg, e.g. 6000 (Regular Parcel) or 5000 (Expedited)"
    )
    outer_length_mm: Optional[Decimal] = None
    outer_width_mm: Optional[Decimal] = None
    outer_height_mm: Optional[Decimal] = None
    volumetric_applies: bool = Field(
        False, description="True when the volume, not the weight, set the price"
    )

    @classmethod
    def of(cls, weight: "ParcelWeight") -> "ParcelWeightResponse":
        outer = weight.outer
        return cls(
            service=weight.service,
            actual_grams=_grams(weight.actual_grams),  # type: ignore[arg-type]
            volumetric_grams=_grams(weight.volumetric_grams),
            billable_grams=_grams(weight.billable_grams),  # type: ignore[arg-type]
            volumetric_divisor=weight.volumetric_divisor,
            outer_length_mm=outer.length if outer is not None else None,
            outer_width_mm=outer.width if outer is not None else None,
            outer_height_mm=outer.height if outer is not None else None,
            volumetric_applies=weight.volumetric_applies,
        )


class PostageWeightResponse(BaseModel):
    """The weights behind ``postage_paid``, summed over the parcels."""

    actual_grams: Decimal
    volumetric_grams: Optional[Decimal] = None
    billable_grams: Decimal
    parcels: list[ParcelWeightResponse] = Field(default_factory=list)

    @classmethod
    def of(cls, postage: "Postage") -> Optional["PostageWeightResponse"]:
        """The weights of a priced postage; None for a gap."""
        if not postage.parcels:
            return None
        return cls(
            actual_grams=_grams(postage.actual_grams),  # type: ignore[arg-type]
            volumetric_grams=_grams(postage.volumetric_grams),
            billable_grams=_grams(postage.billable_grams),  # type: ignore[arg-type]
            parcels=[ParcelWeightResponse.of(p) for p in postage.parcels],
        )


__all__ = ["ParcelWeightResponse", "PostageWeightResponse"]
