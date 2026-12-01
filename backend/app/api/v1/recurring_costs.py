"""Recurring business cost endpoints: subscriptions absorbed into overhead (spec 018).

Reading is open to every role: a viewer cannot read a price without knowing
what overhead is in it. Recording, superseding and ending a cost need admin or
owner, because each is a monetary input to every price (FR-007a). A cost is
never edited in place: a change of price is a new version from a date, and the
old version stays readable (Constitution VI).
"""

import logging
from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.auth.dependencies import CurrentTenant, CurrentUser, RequireAdmin, TenantDB
from app.core import clock
from app.models.recurring_cost import RecurringCost
from app.schemas.recurring_cost import (
    RecurringCostCreate,
    RecurringCostEnd,
    RecurringCostInForceResponse,
    RecurringCostListResponse,
    RecurringCostResponse,
    RecurringCostSupersede,
    RecurringOverheadResponse,
)
from app.services import recurring_cost as recurring
from app.services.currency_edge import books_currency
from app.services.pricing_policy import CostPolicy, resolve_cost_policy

logger = logging.getLogger(__name__)

router = APIRouter()


def _overhead_response(policy: CostPolicy, as_of: date, currency: str) -> RecurringOverheadResponse:
    """What the recurring costs add to overhead, read from the same policy prices use."""
    resolved = policy.recurring or recurring.RecurringOverhead(as_of=as_of)
    rate = policy.recurring_rate_per_machine_hour
    return RecurringOverheadResponse(
        as_of=as_of,
        books_currency=currency,
        items=[
            RecurringCostInForceResponse(
                cost_id=item.cost_id,
                series_id=item.series_id,
                name=item.name,
                amount=item.amount,
                currency_code=item.currency_code,
                period=item.period,  # type: ignore[arg-type]
                monthly_amount=item.monthly_amount,
                monthly_books=item.monthly_books,
                fx_rate=item.fx_rate,
                fx_note=item.fx_note,
                provenance=item.provenance,  # type: ignore[arg-type]
                effective_from=item.effective_from,
                reasons=list(item.reasons),
            )
            for item in resolved.items
        ],
        monthly_total=resolved.monthly_books,
        overhead_method=policy.overhead_method,
        expected_monthly_machine_hours=policy.expected_monthly_machine_hours,
        rate_per_machine_hour=rate,
        absorbed=rate is not None,
        incomplete_reasons=list(resolved.reasons),
    )


async def _version(db: TenantDB, tenant: CurrentTenant, cost_id: UUID) -> RecurringCost:
    cost = (
        await db.execute(
            select(RecurringCost).where(
                RecurringCost.id == cost_id, RecurringCost.tenant_id == tenant.id
            )
        )
    ).scalar_one_or_none()
    if cost is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Recurring cost not found"
        )
    return cost


@router.get("", response_model=RecurringCostListResponse)
async def list_recurring_costs(
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
    include_history: bool = Query(False, description="True: every version, closed ones too"),
    as_of: Optional[date] = Query(None, description="Read the overhead in force on this date"),
) -> RecurringCostListResponse:
    """The tenant's recurring costs and what they add to overhead on ``as_of`` (today)."""
    reference = as_of or clock.today()
    costs = await recurring.list_costs(db, tenant, include_history=include_history)
    policy = await resolve_cost_policy(db, tenant, reference)
    return RecurringCostListResponse(
        costs=[RecurringCostResponse.model_validate(cost) for cost in costs],
        overhead=_overhead_response(policy, reference, books_currency(tenant)),
    )


@router.get("/{cost_id}", response_model=RecurringCostResponse)
async def get_recurring_cost(
    cost_id: UUID,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> RecurringCostResponse:
    """One version of a recurring cost."""
    return RecurringCostResponse.model_validate(await _version(db, tenant, cost_id))


@router.post("", response_model=RecurringCostResponse, status_code=status.HTTP_201_CREATED)
async def create_recurring_cost(
    data: RecurringCostCreate,
    user: CurrentUser,
    tenant: CurrentTenant,
    _admin: RequireAdmin,
    db: TenantDB,
) -> RecurringCostResponse:
    """Record a new recurring cost. Requires admin or owner."""
    cost = await recurring.record_cost(db, tenant, data, user=user)
    await db.commit()
    await db.refresh(cost)
    return RecurringCostResponse.model_validate(cost)


@router.post(
    "/{cost_id}/supersede",
    response_model=RecurringCostResponse,
    status_code=status.HTTP_201_CREATED,
)
async def supersede_recurring_cost(
    cost_id: UUID,
    data: RecurringCostSupersede,
    user: CurrentUser,
    tenant: CurrentTenant,
    _admin: RequireAdmin,
    db: TenantDB,
) -> RecurringCostResponse:
    """A new version of a recurring cost from ``effective_from``. Requires admin or owner.

    The version in force is closed, never edited. A change dated before it, or
    a change to a version already closed, is a 409.
    """
    try:
        cost = await recurring.supersede_cost(db, tenant, cost_id, data, user=user)
    except recurring.RecurringCostNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Recurring cost not found"
        ) from None
    except recurring.RecurringCostConflict as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    await db.commit()
    await db.refresh(cost)
    return RecurringCostResponse.model_validate(cost)


@router.post("/{cost_id}/end", response_model=RecurringCostResponse)
async def end_recurring_cost(
    cost_id: UUID,
    data: RecurringCostEnd,
    user: CurrentUser,
    tenant: CurrentTenant,
    _admin: RequireAdmin,
    db: TenantDB,
) -> RecurringCostResponse:
    """Stop a recurring cost on ``effective_to``. Requires admin or owner."""
    try:
        cost = await recurring.end_cost(db, tenant, cost_id, data.effective_to)
    except recurring.RecurringCostNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Recurring cost not found"
        ) from None
    except recurring.RecurringCostConflict as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    await db.commit()
    await db.refresh(cost)
    return RecurringCostResponse.model_validate(cost)
