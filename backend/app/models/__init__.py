"""Database models."""

from app.models.base import TimestampMixin, UUIDMixin
from app.models.consumable import ConsumablePurchase, ConsumableType, ConsumableUsage
from app.models.material import MaterialType

# Model (printed items) - renamed from Product
from app.models.model import Model
from app.models.model_file import ModelFile, ModelFileType
from app.models.model_file_note import ModelFileNote
from app.models.model_file_version import ModelFileVersion
from app.models.model_material import ModelMaterial
from app.models.model_component import ModelComponent

# Ideas (feature 007)
from app.models.idea import Idea, IdeaEntry, IdeaTask

# Generative AI (feature 008)
from app.models.generation_job import GenAIAdoption, GenAIAsset, GenerationJob
from app.models.genai_library import GenAILibraryItem

# Printers and printer-specific configurations
from app.models.printer import Printer
from app.models.printer_connection import ConnectionType, PrinterConnection
from app.models.ams_slot_mapping import AMSSlotMapping
from app.models.model_printer_config import ModelPrinterConfig

# Print queue
from app.models.print_job import JobPriority, JobStatus, PrintJob
from app.models.print_send import PrintSend

# Personal API tokens (spec 010)
from app.models.api_token import ApiToken

# Product (sellable items composed of models and/or other products)
from app.models.category import Category, product_categories
from app.models.designer import Designer
from app.models.product import Product
from app.models.product_component import ProductComponent
from app.models.product_image import ProductImage
from app.models.product_model import ProductModel
from app.models.product_pricing import ProductPricing
from app.models.product_variant import FulfilmentType, ProductSizeSystem, ProductVariant

# Sales channels
from app.models.sales_channel import SalesChannel
from app.models.sales_channel_economics import (
    ECONOMICS_FIELDS,
    SalesChannelEconomics,
)

# External listings (marketplace integrations)
from app.models.external_listing import ExternalListing

# Orders
from app.models.order import Order, OrderItem, OrderStatus
from app.models.order_parcel import OrderParcel, OrderParcelItem

# Discounts
from app.models.discount import DiscountCode, DiscountType, DiscountUsage

# Payment logging
from app.models.payment_log import PaymentLog, PaymentLogOperation, PaymentLogStatus

# Production runs
from app.models.production_run import ProductionRun, ProductionRunItem, ProductionRunMaterial
from app.models.production_run_plate import ProductionRunPlate

# Inventory
from app.models.filament_purchase import FilamentPurchase
from app.models.filament_catalogue_price import FilamentCataloguePrice
from app.models.recurring_cost import RecurringCost
from app.models.filament_type import FilamentType
from app.models.spool import Spool
from app.models.inventory_transaction import InventoryTransaction, TransactionType
from app.models.spoolmandb import SpoolmanDBFilament, SpoolmanDBManufacturer

# Content pages
from app.models.page import Page, PageType

# Customer accounts
from app.models.customer import Customer, CustomerAddress

# Reviews
from app.models.review import Review

# Returns (RMA)
from app.models.return_request import (
    ReturnAction,
    ReturnItem,
    ReturnReason,
    ReturnRequest,
    ReturnStatus,
)

# Audit logging
from app.models.audit_log import AuditAction, AuditLog

# Webhooks (outbound)
from app.models.webhook import (
    DeliveryStatus,
    WebhookDelivery,
    WebhookEventType,
    WebhookSubscription,
)

# Webhook Events (inbound)
from app.models.webhook_event import (
    WebhookDeadLetter,
    WebhookEvent,
    WebhookEventSource,
    WebhookEventStatus,
)

# Pricing policy and provenance (Tier 1)
from app.models.pricing_input_provenance import (
    PROVENANCE_ENTITY_TYPES,
    PROVENANCE_SOURCES,
    PricingInputProvenance,
)
from app.models.tenant_pricing_policy import (
    MARGIN_BASES,
    OVERHEAD_METHODS,
    TenantPricingPolicy,
)

# Channel economics (Tier 2)
from app.models.fee_actual import FEE_ACTUAL_SOURCES, FeeActual
from app.models.refund_actual import REFUND_ACTUAL_SOURCES, RefundActual
from app.models.fee_rule import COUNT_BASES, FEE_BASES, PERIODIC_BASES, FeeRule
from app.models.shipping_profile import ShippingProfile

# Exchange rates (Tier 3). Deliberately NOT tenant-scoped -- a published rate
# is not tenant data; the exception is argued in the model's docstring.
from app.models.estimate_revision import REVISION_STATES, EstimateRevision
from app.models.scenario_run import SCENARIO_STATES, ScenarioRun
from app.models.fx_rate import FX_RATE_SOURCES, FxRate

# Multi-tenancy
from app.models.tenant import Tenant
from app.models.tenant_module import TenantModule
from app.models.user import User, UserRole, UserTenant

# Preflight foundations (spec 009)
from app.models.design_brief import DesignBrief, DesignBriefRevision
from app.models.print_test_result import PrintTestResult
from app.models.calibration import Calibration

# Preflight visual reviews (spec 012)
from app.models.preflight_review import (
    PreflightReview,
    PreflightReviewAnchor,
    PreflightReviewEvent,
    PreflightReviewItem,
    PreflightReviewPart,
    PreflightReviewPlate,
    PreflightReviewSliceFile,
    PreflightReviewVideo,
)

# Platform admin
from app.models.platform_admin import PlatformAdminAuditLog, PlatformSetting

__all__ = [
    # Mixins
    "UUIDMixin",
    "TimestampMixin",
    # Models (printed items)
    "Model",
    "ModelFile",
    "ModelFileType",
    "ModelFileNote",
    "ModelFileVersion",
    "ModelMaterial",
    "ModelComponent",
    # Ideas
    "Idea",
    "IdeaEntry",
    "IdeaTask",
    # Generative AI
    "GenerationJob",
    "GenAIAsset",
    "GenAIAdoption",
    "GenAILibraryItem",
    # Preflight foundations
    "DesignBrief",
    "DesignBriefRevision",
    "Calibration",
    "PrintTestResult",
    # Preflight visual reviews
    "PreflightReview",
    "PreflightReviewPart",
    "PreflightReviewSliceFile",
    "PreflightReviewPlate",
    "PreflightReviewItem",
    "PreflightReviewAnchor",
    "PreflightReviewEvent",
    "PreflightReviewVideo",
    # Printers
    "Printer",
    "PrinterConnection",
    "ConnectionType",
    "AMSSlotMapping",
    "ModelPrinterConfig",
    # Print queue
    "PrintJob",
    "PrintSend",
    "ApiToken",
    "JobPriority",
    "JobStatus",
    # Products (sellable items)
    "Category",
    "product_categories",
    "Designer",
    "Product",
    "ProductComponent",
    "ProductImage",
    "ProductModel",
    "ProductPricing",
    "ProductVariant",
    "FulfilmentType",
    "ProductSizeSystem",
    # Sales
    "SalesChannel",
    "SalesChannelEconomics",
    "ECONOMICS_FIELDS",
    # External listings
    "ExternalListing",
    # Orders
    "Order",
    "OrderItem",
    "OrderParcel",
    "OrderParcelItem",
    "OrderStatus",
    # Discounts
    "DiscountCode",
    "DiscountType",
    "DiscountUsage",
    # Payment logging
    "PaymentLog",
    "PaymentLogOperation",
    "PaymentLogStatus",
    # Production
    "ProductionRun",
    "ProductionRunItem",
    "ProductionRunMaterial",
    "ProductionRunPlate",
    # Inventory
    "FilamentPurchase",
    "FilamentType",
    "FilamentCataloguePrice",
    "RecurringCost",
    "Spool",
    "InventoryTransaction",
    "TransactionType",
    "MaterialType",
    # Consumables
    "ConsumableType",
    "ConsumablePurchase",
    "ConsumableUsage",
    # SpoolmanDB reference data
    "SpoolmanDBManufacturer",
    "SpoolmanDBFilament",
    # Content pages
    "Page",
    "PageType",
    # Customer accounts
    "Customer",
    "CustomerAddress",
    # Reviews
    "Review",
    # Returns (RMA)
    "ReturnAction",
    "ReturnItem",
    "ReturnReason",
    "ReturnRequest",
    "ReturnStatus",
    # Audit logging
    "AuditAction",
    "AuditLog",
    # Webhooks (outbound)
    "DeliveryStatus",
    "WebhookDelivery",
    "WebhookEventType",
    "WebhookSubscription",
    # Webhook Events (inbound)
    "WebhookDeadLetter",
    "WebhookEvent",
    "WebhookEventSource",
    "WebhookEventStatus",
    # Pricing policy and provenance
    "TenantPricingPolicy",
    "MARGIN_BASES",
    "OVERHEAD_METHODS",
    "PricingInputProvenance",
    "PROVENANCE_SOURCES",
    "PROVENANCE_ENTITY_TYPES",
    # Channel economics
    "FeeRule",
    "FEE_BASES",
    "COUNT_BASES",
    "PERIODIC_BASES",
    "FeeActual",
    "REFUND_ACTUAL_SOURCES",
    "RefundActual",
    "FEE_ACTUAL_SOURCES",
    "ShippingProfile",
    # Exchange rates
    "EstimateRevision",
    # Scenario runs (Tier 4). Holds no authoritative cost or price (FR-044d).
    "ScenarioRun",
    "SCENARIO_STATES",
    "REVISION_STATES",
    "FxRate",
    "FX_RATE_SOURCES",
    # Multi-tenancy
    "Tenant",
    "TenantModule",
    "User",
    "UserTenant",
    "UserRole",
    # Platform admin
    "PlatformAdminAuditLog",
    "PlatformSetting",
]
