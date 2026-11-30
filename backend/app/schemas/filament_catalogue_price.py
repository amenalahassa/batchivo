"""Schemas for filament catalogue prices (spec 017).

Decimals travel as strings (Constitution IV): Pydantic serialises ``Decimal``
as a JSON string, and a number typed by an agent is read through ``str`` so it
stays exact.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CatalogueUnit = Literal["per_spool", "per_kg"]
CatalogueProvenance = Literal["observed", "assumed", "policy", "measured"]


class CataloguePriceCreate(BaseModel):
    """One store price observed for one variant of a filament type."""

    amount: Decimal = Field(..., gt=0, description="Price asked, in currency_code")
    currency_code: str = Field(
        ..., pattern=r"^[A-Za-z]{3}$", description="ISO 4217 code of the amount, e.g. CAD"
    )
    unit: CatalogueUnit = Field(
        "per_spool",
        description="per_spool (give net_weight_grams) or per_kg",
    )
    net_weight_grams: Optional[Decimal] = Field(
        None, gt=0, description="Filament on one spool, in grams; required for per_spool"
    )
    variant: str = Field(
        "refill",
        min_length=1,
        max_length=30,
        description="What is sold: refill, with_spool, ...",
    )
    source_name: str = Field(..., min_length=1, max_length=200, description="Store name")
    source_url: Optional[str] = Field(None, max_length=500, description="Page the price is on")
    observed_at: date = Field(..., description="Day the price was seen")
    provenance: CatalogueProvenance = Field(
        "observed", description="observed for a store price; assumed for a guess"
    )
    notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("currency_code")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()

    @field_validator("variant")
    @classmethod
    def _variant(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("variant cannot be blank")
        return cleaned

    @field_validator("source_url")
    @classmethod
    def _url(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        value = value.strip()
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("source_url must be an http(s) URL")
        return value

    @model_validator(mode="after")
    def _spool_needs_weight(self) -> "CataloguePriceCreate":
        if self.unit == "per_spool" and self.net_weight_grams is None:
            raise ValueError("a per_spool price needs net_weight_grams, the filament on the spool")
        return self


class CataloguePriceResponse(BaseModel):
    """A recorded catalogue price, with its per-gram and per-kg figures."""

    id: UUID
    filament_type_id: UUID
    variant: str
    amount: Decimal
    currency_code: str
    unit: CatalogueUnit
    net_weight_grams: Optional[Decimal] = None
    source_name: str
    source_url: Optional[str] = None
    observed_at: date
    provenance: CatalogueProvenance
    effective_from: date
    effective_to: Optional[date] = None
    superseded_at: Optional[datetime] = None
    notes: Optional[str] = None
    is_current: bool
    per_gram: Optional[Decimal] = Field(None, description="Amount per gram, in currency_code")
    per_kg: Optional[Decimal] = Field(None, description="Amount per kilogram, in currency_code")
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CataloguePriceListResponse(BaseModel):
    """A filament type's catalogue prices, newest first."""

    items: list[CataloguePriceResponse]
    total: int
