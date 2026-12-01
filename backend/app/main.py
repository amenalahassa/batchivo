"""Main FastAPI application."""

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response

logger = logging.getLogger(__name__)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import get_settings
from app.core.rate_limit import limiter, rate_limiting_enabled
from app.database import close_db, get_db, init_db
from app.middleware.security import SecurityHeadersMiddleware

settings = get_settings()

CORS_ALLOW_HEADERS = [
    "Authorization",
    "Content-Type",
    "X-Tenant-ID",
    "X-Shop-Hostname",
    "Sentry-Trace",
    "Baggage",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager (startup and shutdown)."""
    # Startup
    # NOTE: these use logger.info (not print) with plain ASCII text because
    # print() with emoji crashes on startup on Windows terminals whose
    # console codepage (e.g. cp1252) can't encode them (UnicodeEncodeError).
    logger.info(f"Starting {settings.app_name} ({settings.environment})")

    # Initialize Sentry error monitoring (before other services)
    from app.observability.sentry import init_sentry

    if init_sentry():
        logger.info("Sentry error monitoring enabled")

    # Initialize database
    await init_db()
    logger.info("Database initialized")

    # Set up OpenTelemetry (if enabled)
    if settings.enable_tracing:
        from app.observability.tracing import instrument_app, setup_tracing

        setup_tracing()
        from app.database import engine

        instrument_app(app, engine)
        logger.info("OpenTelemetry tracing enabled")

    # Set up OpenTelemetry Metrics (if enabled)
    if settings.enable_metrics:
        from app.observability.metrics import setup_metrics

        setup_metrics(prometheus_port=9090)
        logger.info("OpenTelemetry metrics enabled")

    # Follow prints sent to Bambu printers through their MQTT status (spec 011)
    from app.services.bambu_mqtt import get_bambu_mqtt_service
    from app.services.print_send_tracker import register_print_send_tracker

    register_print_send_tracker(get_bambu_mqtt_service())

    yield

    # Shutdown
    logger.info("Shutting down...")
    await close_db()
    logger.info("Database connections closed")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="3D Print Business Management Platform",
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.is_development else None,  # Disable in production
    redoc_url="/redoc" if settings.is_development else None,
    openapi_url="/openapi.json"
    if settings.is_development
    else None,  # Disable schema in production
    redirect_slashes=False,  # Don't auto-redirect trailing slashes (causes CORS issues)
)

# Configure rate limiter (off only for local e2e runs; see rate_limiting_enabled)
limiter.enabled = rate_limiting_enabled(settings)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Early OPTIONS handler - bypass dependencies for CORS preflight
from starlette.middleware.base import BaseHTTPMiddleware


class CORSPreflightMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            # Handle preflight early
            origin = request.headers.get("origin", "")
            # Check if origin is allowed
            if origin in settings.cors_origins or "*" in settings.cors_origins:
                return Response(
                    status_code=200,
                    headers={
                        "Access-Control-Allow-Origin": origin,
                        "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, PATCH, OPTIONS",
                        "Access-Control-Allow-Headers": ", ".join(CORS_ALLOW_HEADERS),
                        "Access-Control-Allow-Credentials": "true"
                        if settings.cors_allow_credentials
                        else "false",
                        "Access-Control-Max-Age": "3600",
                    },
                )
        return await call_next(request)


app.add_middleware(CORSPreflightMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=CORS_ALLOW_HEADERS,
)

# Security headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# Metrics middleware (before tenant context to track all requests)
if settings.enable_metrics:
    from app.middleware.metrics import MetricsMiddleware

    app.add_middleware(MetricsMiddleware)

# Add tenant context middleware
from app.auth.middleware import TenantContextMiddleware

app.add_middleware(TenantContextMiddleware)


@app.get("/")
async def root():
    """Root endpoint - API information."""
    return {
        "name": settings.app_name,
        "version": "0.2.0",
        "environment": settings.environment,
        "docs": "/docs" if settings.is_development else "disabled",
        "build": {
            "sha": settings.build_sha or "unknown",
            "date": settings.build_date or "unknown",
        },
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "environment": settings.environment,
    }


@app.get("/health/ready")
async def ready():
    """Readiness check (for Kubernetes) - verifies database connectivity."""
    from sqlalchemy import text
    from app.database import engine

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return JSONResponse(
            status_code=200,
            content={"status": "ready", "database": "connected"},
        )
    except Exception as e:
        # Log the actual error for debugging, but don't expose it in the response
        logger.error(f"Health check failed: database connection error: {e}")
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "disconnected"},
        )


@app.get("/health/live")
async def live():
    """Liveness check (for Kubernetes)."""
    return JSONResponse(
        status_code=200,
        content={"status": "live"},
    )


# Include API routers
from app.api.v1 import (
    analytics,
    api_tokens,
    audit,
    auth,
    categories,
    consumables,
    customer_account,
    customer_auth,
    dashboard,
    designers,
    discounts,
    exports,
    fee_rules,
    fx_rates,
    ideas,
    provenance,
    scenarios,
    forecasting,
    model_file_notes,
    model_file_versions,
    model_files,
    models,
    modules,
    newsletter,
    onboarding,
    orders,
    packaging,
    packaging_catalogue,
    postage_catalogue,
    pages,
    payments,
    platform,
    pricing_policy,
    print_queue,
    recurring_costs,
    print_sends,
    printer_bambu,
    printer_ws,
    printers,
    products,
    production_runs,
    reconciliation,
    returns,
    reviews,
    sales_channels,
    settings as settings_api,
    shipping_profiles,
    shopify_webhooks,
    shipping,
    shop,
    shop_resolver,
    sku,
    spoolmandb,
    spools,
    filament_purchases,
    filament_types,
    tenant_members,
    test,
    users,
    webhooks,
)
from app.api.v1 import genai, genai_e2e, genai_platform, genai_settings  # spec 008
from app.api.v1 import calibrations, design_briefs, print_test_results  # spec 009
from app.api.v1 import preflight_reviews  # spec 012

app.include_router(auth.router, prefix=f"{settings.api_v1_prefix}/auth", tags=["auth"])
app.include_router(
    onboarding.router,
    prefix=f"{settings.api_v1_prefix}/onboarding",
    tags=["onboarding"],
)
app.include_router(users.router, prefix=f"{settings.api_v1_prefix}/users", tags=["users"])
if settings.environment != "production":
    app.include_router(test.router, prefix=f"{settings.api_v1_prefix}/test", tags=["test"])
app.include_router(spools.router, prefix=f"{settings.api_v1_prefix}/spools", tags=["spools"])
app.include_router(
    filament_types.router,
    prefix=f"{settings.api_v1_prefix}/filament-types",
    tags=["filament-types"],
)
app.include_router(
    filament_purchases.router,
    prefix=f"{settings.api_v1_prefix}/filament-purchases",
    tags=["filament-purchases"],
)
app.include_router(
    consumables.router, prefix=f"{settings.api_v1_prefix}/consumables", tags=["consumables"]
)
app.include_router(models.router, prefix=f"{settings.api_v1_prefix}/models", tags=["models"])
app.include_router(
    model_files.router, prefix=f"{settings.api_v1_prefix}/models", tags=["model-files"]
)
app.include_router(
    model_file_versions.router,
    prefix=f"{settings.api_v1_prefix}/models",
    tags=["model-file-versions"],
)
app.include_router(
    model_file_notes.router, prefix=f"{settings.api_v1_prefix}/models", tags=["model-file-notes"]
)
app.include_router(modules.router, prefix=f"{settings.api_v1_prefix}/modules", tags=["modules"])
app.include_router(printers.router, prefix=f"{settings.api_v1_prefix}/printers", tags=["printers"])
app.include_router(
    printer_bambu.router,
    prefix=f"{settings.api_v1_prefix}/printers",
    tags=["printers-bambu"],
)
app.include_router(
    print_sends.router,
    prefix=f"{settings.api_v1_prefix}/printers",
    tags=["printers-send"],
)
# WebSocket endpoint — mounted at /ws/printers (no /api/v1 prefix)
app.include_router(printer_ws.router, tags=["printers-ws"])
app.include_router(
    print_queue.router,
    prefix=settings.api_v1_prefix,
    tags=["print-queue"],
)
app.include_router(products.router, prefix=f"{settings.api_v1_prefix}/products", tags=["products"])
# Packaging spans products, variants and models (dimensions, suggestions), so
# it sits at the API root with the full paths in the router (feature 003).
app.include_router(packaging.router, prefix=settings.api_v1_prefix, tags=["packaging"])
# The standard packaging catalogue and carrier postage (spec 006): full paths
# in the routers (/packaging/catalogue, /postage/carriers, /settings/postage).
app.include_router(
    packaging_catalogue.router, prefix=settings.api_v1_prefix, tags=["packaging-catalogue"]
)
app.include_router(
    postage_catalogue.router, prefix=settings.api_v1_prefix, tags=["postage-catalogue"]
)
app.include_router(
    categories.router, prefix=f"{settings.api_v1_prefix}/categories", tags=["categories"]
)
app.include_router(
    sales_channels.router,
    prefix=f"{settings.api_v1_prefix}/sales-channels",
    tags=["sales-channels"],
)
# Fee rules hang off a channel, so they share its prefix: a rule has no
# meaning apart from the channel that charges it (FR-020).
app.include_router(
    fee_rules.router,
    prefix=f"{settings.api_v1_prefix}/sales-channels",
    tags=["fee-rules"],
)
app.include_router(
    reconciliation.router,
    prefix=f"{settings.api_v1_prefix}/reconciliation",
    tags=["reconciliation"],
)
app.include_router(
    fx_rates.router,
    prefix=f"{settings.api_v1_prefix}/fx-rates",
    tags=["fx-rates"],
)
# Provenance and estimate proposals sit at the API root rather than under an
# entity: `GET /provenance?entity_type=` answers for any of eleven entity
# types, and a prefix per type would be eleven near-identical routers
# (contracts/pricing-api.md).
app.include_router(
    provenance.router,
    prefix=settings.api_v1_prefix,
    tags=["provenance"],
)
# Scenarios sit at the API root for the same reason provenance does: a shock is
# asked of the whole catalogue, not of one product (contracts/pricing-api.md).
app.include_router(
    scenarios.router,
    prefix=settings.api_v1_prefix,
    tags=["scenarios"],
)
app.include_router(
    shipping_profiles.router,
    prefix=f"{settings.api_v1_prefix}/shipping-profiles",
    tags=["shipping-profiles"],
)
app.include_router(
    production_runs.router,
    prefix=f"{settings.api_v1_prefix}/production-runs",
    tags=["production-runs"],
)
app.include_router(orders.router, prefix=f"{settings.api_v1_prefix}/orders", tags=["orders"])
app.include_router(
    discounts.router, prefix=f"{settings.api_v1_prefix}/discounts", tags=["discounts"]
)
app.include_router(exports.router, prefix=f"{settings.api_v1_prefix}/exports", tags=["exports"])
app.include_router(pages.router, prefix=f"{settings.api_v1_prefix}/pages", tags=["pages"])
app.include_router(
    spoolmandb.router, prefix=f"{settings.api_v1_prefix}/spoolmandb", tags=["spoolmandb"]
)
app.include_router(sku.router, prefix=f"{settings.api_v1_prefix}/sku", tags=["sku"])
app.include_router(
    dashboard.router, prefix=f"{settings.api_v1_prefix}/dashboard", tags=["dashboard"]
)
app.include_router(
    analytics.router, prefix=f"{settings.api_v1_prefix}/analytics", tags=["analytics"]
)
app.include_router(payments.router, prefix=f"{settings.api_v1_prefix}/payments", tags=["payments"])
app.include_router(
    shopify_webhooks.router,
    prefix=f"{settings.api_v1_prefix}/shopify",
    tags=["shopify"],
)
app.include_router(shop.router, prefix=f"{settings.api_v1_prefix}/shop", tags=["shop"])
app.include_router(
    shop_resolver.router,
    prefix=f"{settings.api_v1_prefix}/shop-resolver",
    tags=["shop-resolver"],
)
app.include_router(
    designers.router, prefix=f"{settings.api_v1_prefix}/designers", tags=["designers"]
)
# Product ideas, their timeline and conversion (spec 007)
app.include_router(ideas.router, prefix=f"{settings.api_v1_prefix}/ideas", tags=["ideas"])
# Generative AI layer, Replicate first (spec 008)
app.include_router(genai.router, prefix=f"{settings.api_v1_prefix}/genai", tags=["genai"])
app.include_router(
    genai.webhook_router, prefix=f"{settings.api_v1_prefix}/genai", tags=["genai-webhooks"]
)
app.include_router(
    genai_settings.router,
    prefix=f"{settings.api_v1_prefix}/settings/replicate",
    tags=["genai"],
)
app.include_router(
    genai_platform.router, prefix=f"{settings.api_v1_prefix}/platform", tags=["genai"]
)
# Inert unless E2E test hooks are on (and never in production): a local fake provider.
app.include_router(
    genai_e2e.router, prefix=f"{settings.api_v1_prefix}/genai/e2e-fake", include_in_schema=False
)
# Preflight foundations (spec 009): full paths in the routers (/ideas/{id}/design-brief,
# /models/{id}/design-brief, /design-briefs, /printers/{id}/calibrations, /calibrations,
# /print-test-results).
app.include_router(design_briefs.router, prefix=settings.api_v1_prefix, tags=["design-briefs"])
app.include_router(calibrations.router, prefix=settings.api_v1_prefix, tags=["calibrations"])
app.include_router(
    print_test_results.router, prefix=settings.api_v1_prefix, tags=["print-test-results"]
)
# Preflight visual reviews (spec 012): full paths in the router (/preflight-reviews).
app.include_router(
    preflight_reviews.router, prefix=settings.api_v1_prefix, tags=["preflight-reviews"]
)
# Personal API tokens for scripts and AI agents (spec 010)
app.include_router(
    api_tokens.router, prefix=f"{settings.api_v1_prefix}/api-tokens", tags=["api-tokens"]
)
app.include_router(
    settings_api.router, prefix=f"{settings.api_v1_prefix}/settings", tags=["settings"]
)
# Pricing policy shares the /settings prefix: it is a settings screen to the
# operator, and a separate module only because its temporal write path has
# nothing in common with the rest of settings.
app.include_router(
    pricing_policy.router,
    prefix=f"{settings.api_v1_prefix}/settings",
    tags=["pricing-policy"],
)
# Recurring business costs (spec 018): their own prefix, outside /settings, so
# the operator's agent token can reach them (app/auth/api_token_policy.py).
app.include_router(
    recurring_costs.router,
    prefix=f"{settings.api_v1_prefix}/recurring-costs",
    tags=["recurring-costs"],
)
app.include_router(
    tenant_members.router,
    prefix=f"{settings.api_v1_prefix}/tenant/members",
    tags=["tenant-members"],
)
app.include_router(
    customer_auth.router,
    prefix=f"{settings.api_v1_prefix}/customer/auth",
    tags=["customer-auth"],
)
app.include_router(
    customer_account.router,
    prefix=f"{settings.api_v1_prefix}/customer/account",
    tags=["customer-account"],
)
app.include_router(
    reviews.router,
    prefix=f"{settings.api_v1_prefix}/reviews",
    tags=["reviews"],
)
app.include_router(
    returns.router,
    prefix=f"{settings.api_v1_prefix}/returns",
    tags=["returns"],
)
app.include_router(
    forecasting.router,
    prefix=f"{settings.api_v1_prefix}/forecasting",
    tags=["forecasting"],
)
app.include_router(
    shipping.router,
    prefix=f"{settings.api_v1_prefix}/shipping",
    tags=["shipping"],
)
app.include_router(
    audit.router,
    prefix=f"{settings.api_v1_prefix}/audit",
    tags=["audit"],
)
app.include_router(
    webhooks.router,
    prefix=f"{settings.api_v1_prefix}/webhooks",
    tags=["webhooks"],
)
app.include_router(
    newsletter.router,
    prefix=f"{settings.api_v1_prefix}/newsletter",
    tags=["newsletter"],
)

# Platform admin routes (cross-tenant operations)
app.include_router(
    platform.router,
    prefix=settings.api_v1_prefix,
    tags=["platform-admin"],
)


# Dynamic image serving endpoint (works with both local and S3 storage)
@app.get("/uploads/products/{product_id}/{filename}")
async def serve_uploaded_image(
    product_id: str,
    filename: str,
    request: Request,
    db=Depends(get_db),
):
    """
    Serve product images from storage (local or S3/MinIO).

    This endpoint handles /uploads/products/{product_id}/{filename} requests
    and works with both local filesystem and S3/MinIO storage backends.
    """
    from app.services.image_storage import get_image_storage, ImageStorageError
    from app.models.product_image import ProductImage
    from email.utils import formatdate, parsedate_to_datetime
    from sqlalchemy import select
    import calendar

    image_url = f"/uploads/products/{product_id}/{filename}"

    stmt = select(ProductImage).where(ProductImage.image_url == image_url)
    result = await db.execute(stmt)
    img_record = result.scalar_one_or_none()

    etag = None
    last_modified_dt = None
    if img_record:
        etag = '"' + str(img_record.id) + '"'
        last_modified_dt = img_record.created_at

    if etag and request.headers.get("if-none-match") == etag:
        return Response(status_code=304)
    if last_modified_dt and request.headers.get("if-modified-since"):
        try:
            ims = parsedate_to_datetime(request.headers["if-modified-since"])
            if last_modified_dt <= ims:
                return Response(status_code=304)
        except Exception:
            pass

    storage = get_image_storage()
    try:
        image_content, content_type = await storage.get_image(image_url)
        cache_headers = {"Cache-Control": "public, max-age=86400"}
        if etag:
            cache_headers["ETag"] = etag
        if last_modified_dt:
            cache_headers["Last-Modified"] = formatdate(
                calendar.timegm(last_modified_dt.timetuple()), usegmt=True
            )
        return Response(content=image_content, media_type=content_type, headers=cache_headers)
    except ImageStorageError:
        raise HTTPException(status_code=404, detail="Image not found")


# TODO: Include feature routers in future phases
# app.include_router(orders.router, prefix=settings.api_v1_prefix, tags=["orders"])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.is_development,
        log_level="debug" if settings.debug else "info",
    )
