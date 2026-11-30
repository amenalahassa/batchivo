"""FilamentType inventory API endpoints."""

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import case, func, select, text
from sqlalchemy.exc import IntegrityError

from app.auth.dependencies import CurrentTenant, CurrentUser, RequireAdmin, RequireMember, TenantDB
from app.config import get_settings

settings = get_settings()
from app.models.filament_type import FilamentType
from app.models.material import MaterialType
from app.models.model_material import ModelMaterial
from app.models.spool import Spool
from app.schemas.filament_catalogue_price import (
    CataloguePriceCreate,
    CataloguePriceListResponse,
    CataloguePriceResponse,
)
from app.schemas.filament_type import (
    BatchCreateRequest,
    BatchEntryRequest,
    BatchCreateResponse,
    BulkCreateRequest,
    BulkCreateResponse,
    FilamentTypeAggregatedListResponse,
    FilamentTypeAggregatedResponse,
    FilamentTypeBatchRequest,
    FilamentTypeBatchResponse,
    FilamentTypeBatchResult,
    FilamentTypeCreate,
    FilamentTypeListResponse,
    FilamentTypeResponse,
    FilamentTypeUpdate,
    SpoolInSheetResponse,
)
from app.services import catalogue_price as catalogue

logger = logging.getLogger(__name__)

router = APIRouter()


def filament_type_to_response(ft: FilamentType, prices=()) -> dict:
    """Convert FilamentType model to response dict, with its current catalogue prices."""
    data = {key: value for key, value in ft.__dict__.items() if key != "catalogue_prices"}
    return {
        **data,
        "material_type_code": ft.material_type.code if ft.material_type else "UNKNOWN",
        "material_type_name": ft.material_type.name if ft.material_type else "Unknown",
        "catalogue_prices": [CataloguePriceResponse.model_validate(p) for p in prices],
    }


async def _respond(db, tenant_id: UUID, ft: FilamentType) -> FilamentTypeResponse:
    """One filament type as the API returns it, current catalogue prices included."""
    prices = await catalogue.current_prices_by_type(db, tenant_id, [ft.id])
    return FilamentTypeResponse(**filament_type_to_response(ft, prices.get(ft.id, [])))


async def _tenant_filament_type(db, tenant_id: UUID, filament_type_id: UUID) -> FilamentType:
    """The tenant's filament type, or 404."""
    ft = (
        await db.execute(
            select(FilamentType).where(
                FilamentType.id == filament_type_id,
                FilamentType.tenant_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not ft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FilamentType {filament_type_id} not found",
        )
    return ft


async def _next_spool_ids(db, tenant_id: UUID, count: int) -> list[str]:
    """Return `count` sequential FIL-NNN spool IDs. Must be called within an open transaction."""
    max_query = select(func.max(Spool.spool_id)).where(
        Spool.tenant_id == tenant_id,
        Spool.spool_id.like("FIL-%"),
    )
    max_result = await db.execute(max_query)
    max_spool_id = max_result.scalar_one_or_none()
    current_num = 0
    if max_spool_id:
        try:
            current_num = int(max_spool_id.split("-")[1])
        except (ValueError, IndexError):
            current_num = 0
    return [f"FIL-{current_num + i + 1:03d}" for i in range(count)]


async def _find_or_create_filament_type(db, tenant_id: UUID, data) -> FilamentType:
    """Find existing FilamentType by (tenant_id, brand, color, material_type_id) or create new one."""
    stmt = select(FilamentType).where(
        FilamentType.tenant_id == tenant_id,
        FilamentType.brand == data.brand,
        FilamentType.color == data.color,
        FilamentType.material_type_id == data.material_type_id,
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()
    if existing:
        optional_fields = [
            "color_hex",
            "finish",
            "pattern",
            "spool_type",
            "notes",
            "density",
            "extruder_temp",
            "bed_temp",
        ]
        for field in optional_fields:
            incoming_value = getattr(data, field, None)
            if getattr(existing, field) is None and incoming_value is not None:
                setattr(existing, field, incoming_value)
                db.add(existing)
        return existing
    exclude_fields = {"quantity", "initial_weight"}
    ft = FilamentType(
        tenant_id=tenant_id,
        has_sample=False,
        **data.model_dump(exclude=exclude_fields),
    )
    db.add(ft)
    await db.flush()
    await db.refresh(ft)
    return ft


@router.post("", response_model=FilamentTypeResponse, status_code=status.HTTP_201_CREATED)
async def create_filament_type(
    data: FilamentTypeCreate,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> FilamentTypeResponse:
    """
    Create a new filament type definition.

    Requires authentication.
    FilamentType will be associated with current tenant.
    """
    ft = FilamentType(
        tenant_id=tenant.id,
        **data.model_dump(),
    )

    db.add(ft)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid foreign key reference — check material_type_id exists.",
        )
    await db.refresh(ft)

    logger.info(f"Created FilamentType {ft.id} for tenant {tenant.id}")
    return await _respond(db, tenant.id, ft)


@router.get("", response_model=FilamentTypeListResponse)
async def list_filament_types(
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by brand or colour"),
    material_type_id: Optional[UUID] = Query(None, description="Filter by material type"),
) -> FilamentTypeListResponse:
    """
    List all filament types for current tenant with pagination.

    Supports:
    - Pagination (page, page_size)
    - Search (brand, colour)
    - Filter by material type
    """
    query = select(FilamentType).where(FilamentType.tenant_id == tenant.id)

    if search:
        query = query.where(
            FilamentType.brand.ilike(f"%{search}%") | FilamentType.color.ilike(f"%{search}%")
        )

    if material_type_id:
        query = query.where(FilamentType.material_type_id == material_type_id)

    # Count total (before pagination)
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Apply pagination
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(FilamentType.created_at.desc())

    result = await db.execute(query)
    filament_types = result.scalars().all()

    prices = await catalogue.current_prices_by_type(db, tenant.id, [ft.id for ft in filament_types])
    responses = [
        FilamentTypeResponse(**filament_type_to_response(ft, prices.get(ft.id, [])))
        for ft in filament_types
    ]

    return FilamentTypeListResponse(
        total=total,
        filament_types=responses,
        page=page,
        page_size=page_size,
    )


@router.get("/aggregated", response_model=FilamentTypeAggregatedListResponse)
async def list_filament_types_aggregated(
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    brand: Optional[str] = Query(None),
    color: Optional[str] = Query(None),
    material_type_id: Optional[UUID] = Query(None),
    needs_labels: Optional[bool] = Query(None),
    needs_sample: Optional[bool] = Query(None),
) -> FilamentTypeAggregatedListResponse:
    """Aggregated FilamentType list with spool/labeled counts for the list view."""
    query = (
        select(
            FilamentType.id,
            FilamentType.brand,
            FilamentType.color,
            FilamentType.color_hex,
            FilamentType.has_sample,
            MaterialType.name.label("material_type_name"),
            MaterialType.code.label("material_type_code"),
            func.count(Spool.id).label("spool_count"),
            func.count(case((Spool.is_labeled == True, Spool.id))).label("labeled_count"),  # noqa: E712
        )
        .outerjoin(
            Spool, (Spool.filament_type_id == FilamentType.id) & (Spool.tenant_id == tenant.id)
        )
        .outerjoin(MaterialType, MaterialType.id == FilamentType.material_type_id)
        .where(FilamentType.tenant_id == tenant.id)
        .group_by(
            FilamentType.id,
            FilamentType.brand,
            FilamentType.color,
            FilamentType.color_hex,
            FilamentType.has_sample,
            MaterialType.name,
            MaterialType.code,
        )
    )

    if brand:
        query = query.where(FilamentType.brand.ilike(f"%{brand}%"))
    if color:
        query = query.where(FilamentType.color.ilike(f"%{color}%"))
    if material_type_id:
        query = query.where(FilamentType.material_type_id == material_type_id)
    if needs_sample is True:
        query = query.where(FilamentType.has_sample == False)  # noqa: E712
    if needs_labels is True:
        query = query.having(func.count(case((Spool.is_labeled == False, Spool.id))) > 0)  # noqa: E712

    # Count total before pagination
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Apply pagination and ordering
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(FilamentType.brand, FilamentType.color)

    result = await db.execute(query)
    rows = result.mappings().all()

    prices = await catalogue.current_prices_by_type(db, tenant.id, [row["id"] for row in rows])

    logger.info(f"Listed {total} filament types aggregated for tenant {tenant.id}")
    return FilamentTypeAggregatedListResponse(
        total=total,
        filament_types=[
            FilamentTypeAggregatedResponse(
                **dict(row),
                catalogue_prices=[
                    CataloguePriceResponse.model_validate(p) for p in prices.get(row["id"], [])
                ],
            )
            for row in rows
        ],
        page=page,
        page_size=page_size,
    )


@router.post("/bulk-create", response_model=BulkCreateResponse, status_code=status.HTTP_201_CREATED)
async def bulk_create(
    data: BulkCreateRequest,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> BulkCreateResponse:
    """Create multiple identical spools, auto-generating sequential FIL-NNN IDs."""
    ft = await _find_or_create_filament_type(db, tenant.id, data)
    spool_ids = await _next_spool_ids(db, tenant.id, data.quantity)
    spools = [
        Spool(
            tenant_id=tenant.id,
            spool_id=sid,
            filament_type_id=ft.id,
            initial_weight=data.initial_weight,
            current_weight=data.initial_weight,
            is_active=True,
            is_labeled=False,
        )
        for sid in spool_ids
    ]
    db.add_all(spools)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Re-establish RLS context — SET LOCAL is transaction-scoped and is cleared by rollback.
        if settings.rls_enabled:
            await db.execute(
                text("SET LOCAL app.current_tenant_id = :tenant_id"),
                {"tenant_id": str(tenant.id)},
            )
        ft = await _find_or_create_filament_type(db, tenant.id, data)
        spool_ids = await _next_spool_ids(db, tenant.id, data.quantity)
        spools = [
            Spool(
                tenant_id=tenant.id,
                spool_id=sid,
                filament_type_id=ft.id,
                initial_weight=data.initial_weight,
                current_weight=data.initial_weight,
                is_active=True,
                is_labeled=False,
            )
            for sid in spool_ids
        ]
        db.add_all(spools)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Spool ID collision — please retry.",
            )
    logger.info(
        "bulk_create: created %d spools for FilamentType %s (tenant %s)",
        data.quantity,
        ft.id,
        tenant.id,
    )
    return BulkCreateResponse(filament_type_id=ft.id, spool_ids=spool_ids)


@router.post(
    "/batch-create", response_model=BatchCreateResponse, status_code=status.HTTP_201_CREATED
)
async def batch_create(
    data: BatchCreateRequest,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> BatchCreateResponse:
    """Create one spool per entry, supporting multiple color variants in one call."""
    all_spool_ids = await _next_spool_ids(db, tenant.id, len(data.entries))
    results = []
    for i, entry in enumerate(data.entries):
        ft = await _find_or_create_filament_type(db, tenant.id, entry)
        db.add(
            Spool(
                tenant_id=tenant.id,
                spool_id=all_spool_ids[i],
                filament_type_id=ft.id,
                initial_weight=data.initial_weight,
                current_weight=data.initial_weight,
                is_active=True,
                is_labeled=False,
            )
        )
        results.append({"filament_type_id": str(ft.id), "spool_id": all_spool_ids[i]})
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Re-establish RLS context — SET LOCAL is transaction-scoped and is cleared by rollback.
        if settings.rls_enabled:
            await db.execute(
                text("SET LOCAL app.current_tenant_id = :tenant_id"),
                {"tenant_id": str(tenant.id)},
            )
        all_spool_ids = await _next_spool_ids(db, tenant.id, len(data.entries))
        results = []
        for i, entry in enumerate(data.entries):
            ft = await _find_or_create_filament_type(db, tenant.id, entry)
            db.add(
                Spool(
                    tenant_id=tenant.id,
                    spool_id=all_spool_ids[i],
                    filament_type_id=ft.id,
                    initial_weight=data.initial_weight,
                    current_weight=data.initial_weight,
                    is_active=True,
                    is_labeled=False,
                )
            )
            results.append({"filament_type_id": str(ft.id), "spool_id": all_spool_ids[i]})
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Spool ID collision — please retry.",
            )
    logger.info("batch_create: created %d spools for tenant %s", len(data.entries), tenant.id)
    return BatchCreateResponse(results=results)


@router.post(
    "/types-batch",
    response_model=FilamentTypeBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
async def batch_create_filament_types(
    data: FilamentTypeBatchRequest,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> FilamentTypeBatchResponse:
    """Find or create filament types in one call, without creating spools (spec 017).

    The key is brand + colour + material, as everywhere else (DATA-04): a type
    that already exists is reported, and its empty optional fields filled, not
    duplicated. A material may be named by id or by code.
    """
    materials = (await db.execute(select(MaterialType))).scalars().all()
    by_code = {m.code.upper(): m for m in materials}
    by_id = {m.id: m for m in materials}

    resolved = []
    for index, item in enumerate(data.items):
        if item.material_type_id is not None:
            material = by_id.get(item.material_type_id)
        else:
            material = by_code.get((item.material_type_code or "").strip().upper())
        if material is None:
            wanted = item.material_type_id or item.material_type_code
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"items[{index}]: unknown material {wanted}; known codes: "
                    f"{', '.join(sorted(by_code))}"
                ),
            )
        resolved.append((item, material))

    results: list[FilamentTypeBatchResult] = []
    for item, material in resolved:
        existing = (
            await db.execute(
                select(FilamentType.id).where(
                    FilamentType.tenant_id == tenant.id,
                    FilamentType.brand == item.brand,
                    FilamentType.color == item.color,
                    FilamentType.material_type_id == material.id,
                )
            )
        ).scalar_one_or_none()
        fields = item.model_dump(exclude={"material_type_id", "material_type_code"})
        fields["material_type_id"] = material.id
        ft = await _find_or_create_filament_type(db, tenant.id, BatchEntryRequest(**fields))
        results.append(
            FilamentTypeBatchResult(
                filament_type_id=ft.id,
                brand=ft.brand,
                color=ft.color,
                material_type_code=material.code,
                created=existing is None,
            )
        )
    await db.commit()

    created = sum(1 for result in results if result.created)
    logger.info(
        f"types-batch: {created} created, {len(results) - created} existing for tenant {tenant.id}"
    )
    return FilamentTypeBatchResponse(
        items=results, created=created, existing=len(results) - created
    )


@router.post(
    "/{filament_type_id}/catalogue-prices",
    response_model=CataloguePriceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_catalogue_price(
    filament_type_id: UUID,
    data: CataloguePriceCreate,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> CataloguePriceResponse:
    """Record a store price for a filament type variant (spec 017, FR-001/002).

    Supersedes the current price of the same variant; never edits one. An
    observation older than the price in force is a 409.
    """
    ft = await _tenant_filament_type(db, tenant.id, filament_type_id)
    try:
        price = await catalogue.record_price(db, tenant, ft, data, user=user)
    except catalogue.CataloguePriceConflict as exc:
        # Raised before anything is written, so there is nothing to roll back.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    await db.commit()
    await db.refresh(price)
    return CataloguePriceResponse.model_validate(price)


@router.get(
    "/{filament_type_id}/catalogue-prices",
    response_model=CataloguePriceListResponse,
)
async def list_catalogue_prices(
    filament_type_id: UUID,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
    variant: Optional[str] = Query(None, description="Only this variant"),
    include_history: bool = Query(True, description="False: current prices only"),
) -> CataloguePriceListResponse:
    """A filament type's catalogue prices, newest first (spec 017, FR-003)."""
    await _tenant_filament_type(db, tenant.id, filament_type_id)
    prices = await catalogue.list_prices(
        db, tenant, filament_type_id, variant=variant, include_history=include_history
    )
    return CataloguePriceListResponse(
        items=[CataloguePriceResponse.model_validate(p) for p in prices], total=len(prices)
    )


@router.get("/{filament_type_id}/spools", response_model=list[SpoolInSheetResponse])
async def list_spools_for_filament_type(
    filament_type_id: UUID,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> list[SpoolInSheetResponse]:
    """List child spools for a FilamentType. Used by the read-only spool drill-down sheet."""
    # Check FilamentType exists and belongs to tenant
    ft_result = await db.execute(
        select(FilamentType).where(
            FilamentType.id == filament_type_id,
            FilamentType.tenant_id == tenant.id,
        )
    )
    ft = ft_result.scalar_one_or_none()
    if not ft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FilamentType {filament_type_id} not found",
        )

    result = await db.execute(
        select(Spool)
        .where(Spool.filament_type_id == filament_type_id, Spool.tenant_id == tenant.id)
        .order_by(Spool.spool_id)
    )
    spools = result.scalars().all()

    logger.info(f"Listed {len(spools)} spools for FilamentType {filament_type_id}")
    return [SpoolInSheetResponse.model_validate(s) for s in spools]


@router.get("/{filament_type_id}", response_model=FilamentTypeResponse)
async def get_filament_type(
    filament_type_id: UUID,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> FilamentTypeResponse:
    """
    Get a specific filament type by ID.

    Requires authentication.
    Only returns filament types belonging to current tenant.
    """
    result = await db.execute(
        select(FilamentType).where(
            FilamentType.id == filament_type_id,
            FilamentType.tenant_id == tenant.id,
        )
    )
    ft = result.scalar_one_or_none()

    if not ft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FilamentType {filament_type_id} not found",
        )

    return await _respond(db, tenant.id, ft)


@router.put("/{filament_type_id}", response_model=FilamentTypeResponse)
async def update_filament_type(
    filament_type_id: UUID,
    data: FilamentTypeUpdate,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> FilamentTypeResponse:
    """
    Update a filament type.

    Requires authentication.
    Only updates filament types belonging to current tenant.
    All fields are optional.
    """
    result = await db.execute(
        select(FilamentType).where(
            FilamentType.id == filament_type_id,
            FilamentType.tenant_id == tenant.id,
        )
    )
    ft = result.scalar_one_or_none()

    if not ft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FilamentType {filament_type_id} not found",
        )

    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(ft, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid foreign key reference — check material_type_id exists.",
        )
    await db.refresh(ft)

    logger.info(f"Updated FilamentType {filament_type_id} for tenant {tenant.id}")
    return await _respond(db, tenant.id, ft)


@router.delete("/{filament_type_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_filament_type(
    filament_type_id: UUID,
    user: CurrentUser,
    tenant: CurrentTenant,
    _admin: RequireAdmin,
    db: TenantDB,
) -> None:
    """
    Delete a filament type.

    Requires authentication.
    Only deletes filament types belonging to current tenant.
    """
    result = await db.execute(
        select(FilamentType).where(
            FilamentType.id == filament_type_id,
            FilamentType.tenant_id == tenant.id,
        )
    )
    ft = result.scalar_one_or_none()

    if not ft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FilamentType {filament_type_id} not found",
        )

    referenced = (
        await db.execute(
            select(func.count())
            .select_from(ModelMaterial)
            .where(ModelMaterial.filament_type_id == filament_type_id)
        )
    ).scalar_one()
    if referenced:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"FilamentType {filament_type_id} is used by {referenced} bill-of-materials "
                f"line(s); remove those lines first"
            ),
        )

    await db.delete(ft)
    await db.commit()

    logger.info(f"Deleted FilamentType {filament_type_id} for tenant {tenant.id}")
