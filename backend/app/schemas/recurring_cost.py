"""Recurring business costs: request and response shapes (spec 018).

Money travels as decimal strings (Constitution IV): ``amount`` is a
``Decimal`` and is refused if it arrives as a float-looking value with more
precision than the column stores.
"""

from datetime import date
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

RecurringPeriod = Literal["monthly", "yearly"]
RecurringProvenance = Literal["observed", "assumed", "policy"]


def _currency(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    code = value.strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise ValueError("currency_code must be a three-letter ISO 4217 code")
    return code


class RecurringCostCreate(BaseModel):
    """A new recurring cost: its first version."""

    name: str = Field(..., min_length=1, max_length=200, description="What is paid for")
    amount: Decimal = Field(
        ..., gt=0, max_digits=12, decimal_places=4, description="Billed each period"
    )
    currency_code: str = Field(..., description="ISO 4217 currency it is billed in")
    period: RecurringPeriod = Field(..., description="monthly or yearly")
    provenance: RecurringProvenance = Field(
        "observed",
        description="observed (an invoice or price page), policy (a decision), assumed (an estimate)",
    )
    effective_from: date = Field(..., description="First day the cost is in force")
    notes: Optional[str] = Field(None, max_length=2000)

    model_config = ConfigDict(extra="forbid")

    _check_currency = field_validator("currency_code")(_currency)


class RecurringCostSupersede(BaseModel):
    """A new version of a recurring cost from ``effective_from``; unnamed fields carry forward."""

    effective_from: date = Field(..., description="First day the new version is in force")
    amount: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=4)
    currency_code: Optional[str] = None
    period: Optional[RecurringPeriod] = None
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    provenance: Optional[RecurringProvenance] = None
    notes: Optional[str] = Field(None, max_length=2000)

    model_config = ConfigDict(extra="forbid")

    _check_currency = field_validator("currency_code")(_currency)


class RecurringCostEnd(BaseModel):
    """Stop a recurring cost: its version in force closes on ``effective_to``."""

    effective_to: date = Field(..., description="Last day the cost is in force")

    model_config = ConfigDict(extra="forbid")


class RecurringCostResponse(BaseModel):
    """One version of a recurring cost."""

    id: UUID
    series_id: UUID
    name: str
    amount: Decimal
    currency_code: str
    period: RecurringPeriod
    monthly_amount: Decimal = Field(..., description="Per month, in currency_code")
    provenance: RecurringProvenance
    effective_from: date
    effective_to: Optional[date] = None
    is_current: bool
    notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class RecurringCostInForceResponse(BaseModel):
    """One recurring cost in force on the costing date, in the books currency."""

    cost_id: UUID
    series_id: UUID
    name: str
    amount: Decimal
    currency_code: str
    period: RecurringPeriod
    monthly_amount: Decimal
    monthly_books: Optional[Decimal] = Field(
        None, description="Per month in the books currency; null when no rate converts it"
    )
    fx_rate: Optional[Decimal] = None
    fx_note: Optional[str] = None
    provenance: RecurringProvenance
    effective_from: date
    reasons: list[str] = Field(default_factory=list)


class RecurringOverheadResponse(BaseModel):
    """What the recurring costs add to overhead on one date (spec 018)."""

    as_of: date
    books_currency: str
    items: list[RecurringCostInForceResponse] = Field(default_factory=list)
    monthly_total: Decimal = Field(
        ..., description="Monthly sum in the books currency, of the costs that convert"
    )
    overhead_method: str
    expected_monthly_machine_hours: Optional[Decimal] = None
    rate_per_machine_hour: Optional[Decimal] = Field(
        None,
        description=(
            "What the recurring costs add per machine-hour; null unless overhead is "
            "absorbed per machine-hour with a capacity"
        ),
    )
    absorbed: bool = Field(
        ..., description="Whether these costs reach prices under the current overhead method"
    )
    incomplete_reasons: list[str] = Field(default_factory=list)


class RecurringCostListResponse(BaseModel):
    """The tenant's recurring costs and what they add to overhead today."""

    costs: list[RecurringCostResponse]
    overhead: RecurringOverheadResponse
