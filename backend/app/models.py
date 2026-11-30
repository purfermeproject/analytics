"""ORM models — the central relational schema.

PostgreSQL (Supabase) is the source of truth. The SQL migration in
``backend/migrations/0001_schema.sql`` is generated from this metadata by
``scripts/generate_schema_sql.py`` and checked by a test so they never drift.

Design notes
------------
* Every fact row has a deterministic ``record_key`` (unique) built from the
  report-specific natural key — the basis of idempotent upserts.
* ``granularity`` separates campaign / ad group / ad / keyword / search-term /
  product level advertising data (and order-line / product-day / city-day sales
  data). KPI queries pick ONE granularity per platform and period so the same
  activity is never summed twice.
* ``period_start``/``period_end`` support reports that only cover a range
  (e.g. a monthly business report without a date column). ``is_daily`` marks
  rows usable in daily trend charts.
* ``record_changes`` keeps the previous values of every touched row, enabling
  audit history and safe rollback of an import.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
BigId = BigInteger().with_variant(Integer(), "sqlite")


def Money() -> Numeric:  # noqa: N802 - type factory
    return Numeric(18, 4, asdecimal=False)


def Qty() -> Numeric:  # noqa: N802
    return Numeric(18, 4, asdecimal=False)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# --------------------------------------------------------------------------- users & audit
class AppUser(TimestampMixin, Base):
    """Application profile for a Supabase Auth user (id == auth.users.id)."""

    __tablename__ = "app_users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="management", nullable=False)  # admin|marketing|operations|management
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(300))  # built-in login only (scrypt)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    user_email: Mapped[str | None] = mapped_column(String(320))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity: Mapped[str | None] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict | None] = mapped_column(JSONType)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSONType)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(320))


# --------------------------------------------------------------------------- platforms
class PlatformAccount(TimestampMixin, Base):
    __tablename__ = "platform_accounts"
    __table_args__ = (UniqueConstraint("platform", "account_id", name="uq_platform_account"),)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    account_id: Mapped[str] = mapped_column(String(120), nullable=False)
    account_name: Mapped[str | None] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CampaignChannelRule(TimestampMixin, Base):
    """Maps ad campaigns (esp. Meta/Google) to the sales channel they drive."""

    __tablename__ = "campaign_channel_rules"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    ad_platform: Mapped[str] = mapped_column(String(40), nullable=False)
    match_type: Mapped[str] = mapped_column(String(20), nullable=False)  # campaign_id|name_contains|name_regex|account_id|all
    pattern: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    sales_channel: Mapped[str] = mapped_column(String(40), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PerformanceTarget(TimestampMixin, Base):
    """Per-ad-platform targets used for campaign performance indicators.

    All thresholds are nullable: an indicator is only evaluated once the user
    has configured the target for that platform (no universal thresholds).
    """

    __tablename__ = "performance_targets"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    ad_platform: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    target_roas: Mapped[float | None] = mapped_column(Qty())
    max_acos: Mapped[float | None] = mapped_column(Qty())
    min_ctr: Mapped[float | None] = mapped_column(Qty())
    min_cvr: Mapped[float | None] = mapped_column(Qty())
    max_cpc: Mapped[float | None] = mapped_column(Qty())
    min_spend_for_evaluation: Mapped[float | None] = mapped_column(Money())
    roas_decline_pct: Mapped[float | None] = mapped_column(Qty())
    cpc_increase_pct: Mapped[float | None] = mapped_column(Qty())
    scale_roas_multiplier: Mapped[float | None] = mapped_column(Qty())


# --------------------------------------------------------------------------- products
class Product(TimestampMixin, Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    internal_sku: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    weight_grams: Mapped[float | None] = mapped_column(Qty())
    pack_size: Mapped[int | None] = mapped_column(Integer)
    mrp: Mapped[float | None] = mapped_column(Money())
    cogs: Mapped[float | None] = mapped_column(Money())
    gst_rate: Mapped[float | None] = mapped_column(Qty())  # percent, e.g. 5 or 18
    is_bundle: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)

    identifiers: Mapped[list[ProductIdentifier]] = relationship(back_populates="product", cascade="all, delete-orphan")
    components: Mapped[list[BundleComponent]] = relationship(
        foreign_keys="BundleComponent.bundle_id", back_populates="bundle", cascade="all, delete-orphan"
    )


class ProductIdentifier(Base):
    """Marketplace identifiers; many identifiers can map to one internal product."""

    __tablename__ = "product_identifiers"
    __table_args__ = (UniqueConstraint("id_type", "value", name="uq_identifier_type_value"),)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    id_type: Mapped[str] = mapped_column(String(40), nullable=False)
    value: Mapped[str] = mapped_column(String(200), nullable=False)
    product: Mapped[Product] = relationship(back_populates="identifiers")


class BundleComponent(Base):
    """Bundle / multipack composition. Sales are counted once at the sold SKU;
    component units are derived from this table, never added to sales units."""

    __tablename__ = "bundle_components"
    __table_args__ = (UniqueConstraint("bundle_id", "component_id", name="uq_bundle_component"),)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    bundle_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[float] = mapped_column(Qty(), nullable=False, default=1)
    bundle: Mapped[Product] = relationship(foreign_keys=[bundle_id], back_populates="components")
    component: Mapped[Product] = relationship(foreign_keys=[component_id])


# --------------------------------------------------------------------------- report templates
class ReportTemplate(TimestampMixin, Base):
    """Configurable report definition: identification rules + column mapping.

    ``definition`` holds the JSON described in docs/MAPPING_ENGINE.md.
    ``verification`` is "unverified" for starter templates until validated
    against an original platform sample, "verified" after validation and
    "user" for templates created via the manual mapping interface.
    """

    __tablename__ = "report_templates"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_platform: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    dataset: Mapped[str] = mapped_column(String(40), nullable=False)
    granularity: Mapped[str] = mapped_column(String(40), nullable=False)
    verification: Mapped[str] = mapped_column(String(20), default="unverified", nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    definition: Mapped[dict] = mapped_column(JSONType, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(320))


# --------------------------------------------------------------------------- imports
class UploadBatch(Base):
    __tablename__ = "upload_batches"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    original_filename: Mapped[str] = mapped_column(String(400), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_path: Mapped[str | None] = mapped_column(String(600))
    uploaded_by: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(30), default="processed", nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSONType)  # ignored archive members etc.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    imports: Mapped[list[ImportRecord]] = relationship(back_populates="batch")


class ImportRecord(Base):
    """One report (file / worksheet) inside an upload — the Import History row."""

    __tablename__ = "imports"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(400), nullable=False)
    archive_path: Mapped[str] = mapped_column(String(600), nullable=False)
    sheet_name: Mapped[str | None] = mapped_column(String(200))
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(600))
    source_platform: Mapped[str | None] = mapped_column(String(40), index=True)
    report_type: Mapped[str | None] = mapped_column(String(120))  # template key
    template_id: Mapped[int | None] = mapped_column(ForeignKey("report_templates.id", ondelete="SET NULL"))
    dataset: Mapped[str | None] = mapped_column(String(40))
    granularity: Mapped[str | None] = mapped_column(String(40))
    uploaded_by: Mapped[str | None] = mapped_column(String(320))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    report_start: Mapped[date | None] = mapped_column(Date)
    report_end: Mapped[date | None] = mapped_column(Date)
    period_override_start: Mapped[date | None] = mapped_column(Date)
    period_override_end: Mapped[date | None] = mapped_column(Date)
    header_row: Mapped[int | None] = mapped_column(Integer)
    column_overrides: Mapped[dict | None] = mapped_column(JSONType)
    total_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    inserted_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unchanged_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    confidence: Mapped[float | None] = mapped_column(Qty())
    preview: Mapped[dict | None] = mapped_column(JSONType)
    error_details: Mapped[str | None] = mapped_column(Text)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    batch: Mapped[UploadBatch] = relationship(back_populates="imports")


class ImportError_(Base):
    __tablename__ = "import_errors"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(400), nullable=False)
    sheet_name: Mapped[str | None] = mapped_column(String(200))
    row_number: Mapped[int | None] = mapped_column(Integer)
    column_name: Mapped[str | None] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10), default="error", nullable=False)  # error|warning|skipped
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    raw_value: Mapped[str | None] = mapped_column(Text)


class RecordChange(Base):
    """Audit trail of every fact row an import inserted, updated or superseded."""

    __tablename__ = "record_changes"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True)
    table_name: Mapped[str] = mapped_column(String(60), nullable=False)
    record_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(12), nullable=False)  # insert|update|delete
    previous: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --------------------------------------------------------------------------- facts
class FactMixin:
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    record_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source_platform: Mapped[str] = mapped_column(String(40), nullable=False)
    granularity: Mapped[str] = mapped_column(String(40), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    is_daily: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    product_ref: Mapped[str | None] = mapped_column(String(200))
    product_ref_type: Mapped[str | None] = mapped_column(String(40))
    product_name_raw: Mapped[str | None] = mapped_column(String(400))
    source_report: Mapped[str | None] = mapped_column(String(400))
    import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # import that first created the row
    last_import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)  # import that last changed it
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AdPerformance(FactMixin, Base):
    __tablename__ = "ad_performance"
    __table_args__ = (
        Index("ix_ad_perf_period", "period_start", "ad_platform"),
        Index("ix_ad_perf_campaign", "ad_platform", "campaign_id"),
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    ad_platform: Mapped[str] = mapped_column(String(40), nullable=False)
    sales_channel: Mapped[str | None] = mapped_column(String(40))  # as reported / template default; rules applied at query time
    account_id: Mapped[str | None] = mapped_column(String(120))
    account_name: Mapped[str | None] = mapped_column(String(200))
    campaign_id: Mapped[str | None] = mapped_column(String(120))
    campaign_name: Mapped[str | None] = mapped_column(String(400))
    campaign_status: Mapped[str | None] = mapped_column(String(40))
    campaign_type: Mapped[str | None] = mapped_column(String(80))
    ad_group_id: Mapped[str | None] = mapped_column(String(120))
    ad_group_name: Mapped[str | None] = mapped_column(String(400))
    ad_id: Mapped[str | None] = mapped_column(String(120))
    ad_name: Mapped[str | None] = mapped_column(String(400))
    keyword: Mapped[str | None] = mapped_column(String(400))
    match_type: Mapped[str | None] = mapped_column(String(40))
    search_term: Mapped[str | None] = mapped_column(String(400))
    targeting_type: Mapped[str | None] = mapped_column(String(80))
    impressions: Mapped[float | None] = mapped_column(Qty())
    clicks: Mapped[float | None] = mapped_column(Qty())
    spend: Mapped[float | None] = mapped_column(Money())
    attributed_orders: Mapped[float | None] = mapped_column(Qty())
    attributed_units: Mapped[float | None] = mapped_column(Qty())
    attributed_revenue: Mapped[float | None] = mapped_column(Money())
    new_to_brand_orders: Mapped[float | None] = mapped_column(Qty())
    attribution_window: Mapped[str | None] = mapped_column(String(200))


class SalesPerformance(FactMixin, Base):
    __tablename__ = "sales_performance"
    __table_args__ = (Index("ix_sales_period", "period_start", "platform"),)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)  # sales channel
    order_id: Mapped[str | None] = mapped_column(String(120))
    order_line_id: Mapped[str | None] = mapped_column(String(120))
    sku: Mapped[str | None] = mapped_column(String(200))
    order_status: Mapped[str | None] = mapped_column(String(60))
    gross_sales: Mapped[float | None] = mapped_column(Money())
    discounts: Mapped[float | None] = mapped_column(Money())
    refunds: Mapped[float | None] = mapped_column(Money())
    net_sales: Mapped[float | None] = mapped_column(Money())
    taxes: Mapped[float | None] = mapped_column(Money())
    shipping_charged: Mapped[float | None] = mapped_column(Money())
    orders: Mapped[float | None] = mapped_column(Qty())
    units_sold: Mapped[float | None] = mapped_column(Qty())
    returned_units: Mapped[float | None] = mapped_column(Qty())
    cancelled_units: Mapped[float | None] = mapped_column(Qty())
    sessions: Mapped[float | None] = mapped_column(Qty())
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str | None] = mapped_column(String(80))
    customer_hash: Mapped[str | None] = mapped_column(String(64))  # salted hash, never raw PII


class InventorySnapshot(FactMixin, Base):
    __tablename__ = "inventory_snapshots"
    __table_args__ = (Index("ix_inventory_snapshot", "snapshot_date", "platform"),)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(200))
    warehouse: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(120))
    available_qty: Mapped[float | None] = mapped_column(Qty())
    reserved_qty: Mapped[float | None] = mapped_column(Qty())
    in_transit_qty: Mapped[float | None] = mapped_column(Qty())
    damaged_qty: Mapped[float | None] = mapped_column(Qty())
    out_of_stock: Mapped[bool | None] = mapped_column(Boolean)


class FinancialTransaction(FactMixin, Base):
    __tablename__ = "financial_transactions"
    __table_args__ = (Index("ix_fin_period", "period_start", "platform"),)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_date: Mapped[date | None] = mapped_column(Date)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    transaction_id: Mapped[str | None] = mapped_column(String(160))
    transaction_type: Mapped[str | None] = mapped_column(String(120))
    order_id: Mapped[str | None] = mapped_column(String(120))
    sku: Mapped[str | None] = mapped_column(String(200))
    revenue: Mapped[float | None] = mapped_column(Money())
    product_cost: Mapped[float | None] = mapped_column(Money())
    marketplace_commission: Mapped[float | None] = mapped_column(Money())
    shipping_charges: Mapped[float | None] = mapped_column(Money())
    fulfilment_charges: Mapped[float | None] = mapped_column(Money())
    packaging_cost: Mapped[float | None] = mapped_column(Money())
    advertising_cost: Mapped[float | None] = mapped_column(Money())
    other_deductions: Mapped[float | None] = mapped_column(Money())
    refunds: Mapped[float | None] = mapped_column(Money())
    taxes: Mapped[float | None] = mapped_column(Money())
    settlement_amount: Mapped[float | None] = mapped_column(Money())


# --------------------------------------------------------------------------- ad wallet recharges
class Recharge(TimestampMixin, Base):
    """Money added to an advertising account / wallet (entered manually)."""

    __tablename__ = "recharges"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    recharge_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    ad_platform: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Money(), nullable=False)  # amount paid, incl. GST
    payment_mode: Mapped[str | None] = mapped_column(String(40))
    reference: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(320))


# --------------------------------------------------------------------------- physical events (entered manually)
class Event(TimestampMixin, Base):
    """A physical event (exhibition, pop-up, sampling...). Costs are the event_expenses lines."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date | None] = mapped_column(Date)
    city: Mapped[str | None] = mapped_column(String(120))
    venue: Mapped[str | None] = mapped_column(String(200))
    event_type: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="done", nullable=False)  # planned|done|cancelled
    sales_amount: Mapped[float | None] = mapped_column(Money())  # sales made at the event (₹, as billed)
    orders: Mapped[float | None] = mapped_column(Qty())
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(320))


class EventExpense(TimestampMixin, Base):
    """One charge for an event. paid_by = "Company" or the person who paid (for reimbursements)."""

    __tablename__ = "event_expenses"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    expense_date: Mapped[date | None] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    amount: Mapped[float] = mapped_column(Money(), nullable=False)  # total paid, incl. GST
    gst_amount: Mapped[float | None] = mapped_column(Money())  # GST included in amount, if known
    payment_mode: Mapped[str | None] = mapped_column(String(40))
    paid_by: Mapped[str] = mapped_column(String(120), default="Company", nullable=False)
    reference: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(320))


# --------------------------------------------------------------------------- file storage in PostgreSQL
class StoredFile(Base):
    """Original uploaded reports when STORAGE_BACKEND=database (no separate file storage needed)."""

    __tablename__ = "stored_files"
    path: Mapped[str] = mapped_column(String(600), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream", nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --------------------------------------------------------------------------- Google Sheets
class SheetSyncRun(Base):
    __tablename__ = "sheet_sync_runs"
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    spreadsheet_id: Mapped[str | None] = mapped_column(String(200))
    trigger: Mapped[str] = mapped_column(String(20), nullable=False)  # auto|manual|retry
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # running|success|failed|skipped
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tabs: Mapped[dict | None] = mapped_column(JSONType)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


FACT_MODELS = {
    "ad_performance": AdPerformance,
    "sales_performance": SalesPerformance,
    "inventory_snapshots": InventorySnapshot,
    "financial_transactions": FinancialTransaction,
}
