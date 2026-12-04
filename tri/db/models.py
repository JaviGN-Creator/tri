"""TRI Product Master relational schema (SQLAlchemy 2.0).

Portable between SQLite (local development) and PostgreSQL / Supabase (shared platform):
set TRI_DATABASE_URL to switch. See docs/schema.md for the diagram and field notes.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, Numeric, String, Text,
                        UniqueConstraint, Index)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class Base(DeclarativeBase):
    pass


class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)


class Category(Base):
    """Hierarchy: level 0 = main section (Redes / Smart Home), 1 = category, 2 = subcategory."""
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("source", "path", name="uq_category_source_path"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id"))
    level: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))           # Spanish name as shown on the site
    path: Mapped[str] = mapped_column(String(600))           # "Redes > Extensión de Red > Repetidores Wi-Fi"
    url: Mapped[Optional[str]] = mapped_column(Text)
    is_filter: Mapped[bool] = mapped_column(Boolean, default=False)  # ?filterby= pages
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    parent = relationship("Category", remote_side=[id])


class Product(Base):
    """One official product page (model), e.g. 'Deco BE65' or 'Tapo C200'."""
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("source", "product_key", name="uq_product_source_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    product_key: Mapped[str] = mapped_column(String(300))    # canonical official URL path
    brand_id: Mapped[Optional[int]] = mapped_column(ForeignKey("brands.id"))
    brand_rule: Mapped[Optional[str]] = mapped_column(String(64))  # how the brand was derived
    main_section: Mapped[Optional[str]] = mapped_column(String(64))
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id"))
    subcategory_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id"))
    model: Mapped[str] = mapped_column(String(200))
    name: Mapped[Optional[str]] = mapped_column(Text)        # full product name / title
    official_url: Mapped[str] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="active")  # active | eol | not_listed
    site_tags: Mapped[Optional[list]] = mapped_column(JSON)   # e.g. ["Nuevo", "TOP VENTAS"]
    ean: Mapped[Optional[str]] = mapped_column(String(32))
    # Retail remodels (e.g. TC70) point to the product they are equivalent to (Tapo C200).
    canonical_product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"))
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    brand = relationship("Brand")
    canonical = relationship("Product", remote_side=[id], foreign_keys=[canonical_product_id])
    category = relationship("Category", foreign_keys=[category_id])
    subcategory = relationship("Category", foreign_keys=[subcategory_id])
    variants = relationship("ProductVariant", back_populates="product", cascade="all, delete-orphan")


class ModelEquivalence(Base):
    """Business-provided equivalences: an alias model is sold as the same product as the canonical one."""
    __tablename__ = "model_equivalences"
    id: Mapped[int] = mapped_column(primary_key=True)
    alias_model: Mapped[str] = mapped_column(String(200), unique=True)
    canonical_model: Mapped[str] = mapped_column(String(200))
    relation: Mapped[str] = mapped_column(String(32), default="retail_remodel")
    source: Mapped[Optional[str]] = mapped_column(String(120))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProductCategory(Base):
    """Every listing page where a product appears (a product can sit in several)."""
    __tablename__ = "product_categories"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), primary_key=True)


class ProductVariant(Base):
    """Sellable variant: hardware version and/or pack size, with its own official id."""
    __tablename__ = "product_variants"
    __table_args__ = (UniqueConstraint("product_id", "variant_key", name="uq_variant_product_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    variant_key: Mapped[str] = mapped_column(String(200))    # official data-id, or "default"
    source_variant_id: Mapped[Optional[str]] = mapped_column(String(32))
    hardware_version: Mapped[Optional[str]] = mapped_column(String(64))
    pack_label: Mapped[Optional[str]] = mapped_column(String(64))  # "Paquete de 2"
    pack_size: Mapped[Optional[int]] = mapped_column(Integer)
    official_url: Mapped[Optional[str]] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    wtb_status: Mapped[str] = mapped_column(String(32), default="unknown")  # has_links | no_links | failed
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    product = relationship("Product", back_populates="variants")
    listings = relationship("RetailerListing", back_populates="variant")


class Retailer(Base):
    __tablename__ = "retailers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    domain: Mapped[str] = mapped_column(String(200), unique=True)
    is_official_store: Mapped[bool] = mapped_column(Boolean, default=False)
    identified_by: Mapped[str] = mapped_column(String(32), default="domain")  # domain | icon | unknown


class RetailerListing(Base):
    """A Where to Buy link published on the official site for one variant."""
    __tablename__ = "retailer_listings"
    __table_args__ = (
        UniqueConstraint("variant_id", "original_url", name="uq_listing_variant_url"),
        Index("ix_listing_retailer", "retailer_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    retailer_id: Mapped[int] = mapped_column(ForeignKey("retailers.id"))
    original_url: Mapped[str] = mapped_column(Text)          # exactly as on tp-link.com (tracking kept)
    clean_url: Mapped[Optional[str]] = mapped_column(Text)    # tracking params removed
    final_url: Mapped[Optional[str]] = mapped_column(Text)    # after redirects, when accessible
    retailer_product_id: Mapped[Optional[str]] = mapped_column(Text)  # some retailer slugs exceed 120 chars
    asin: Mapped[Optional[str]] = mapped_column(String(10))
    link_type: Mapped[str] = mapped_column(String(32))        # product | search | category | homepage | other
    found_on: Mapped[str] = mapped_column(String(32))         # detail | listing | both | manual | search
    source_note: Mapped[Optional[str]] = mapped_column(Text)  # evidence for manual/search links (query, title)
    icon_url: Mapped[Optional[str]] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(String(32), default="not_checked")
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    variant = relationship("ProductVariant", back_populates="listings")
    retailer = relationship("Retailer")


class UrlHistory(Base):
    """Every change to a listing (new, removed, final URL changed, status changed)."""
    __tablename__ = "url_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("retailer_listings.id"))
    run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scraping_runs.id"))
    event: Mapped[str] = mapped_column(String(32))            # added | removed | reappeared | final_url_changed | status_changed
    old_value: Mapped[Optional[str]] = mapped_column(Text)
    new_value: Mapped[Optional[str]] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ListingObservation(Base):
    """What a retailer product page showed at one moment: price, availability, reviews and content signals.

    Append-only history (one row per visit). A row is also written when the page could not be read
    (blocked, robots.txt, no data source yet) so the scorecard can say *why* a pillar has no data; those
    "no data" rows are only repeated when the reason changes. Values the page does not show stay NULL.
    """
    __tablename__ = "listing_observations"
    __table_args__ = (Index("ix_observation_listing_time", "listing_id", "observed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("retailer_listings.id"))
    run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scraping_runs.id"))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # ok | partial | blocked | robots | not_found | error | no_source (retailer without an allowed source yet)
    status: Mapped[str] = mapped_column(String(32))
    status_detail: Mapped[Optional[str]] = mapped_column(Text)
    method: Mapped[Optional[str]] = mapped_column(String(64))       # parser / source used, e.g. shopify_tapo
    page_url: Mapped[Optional[str]] = mapped_column(Text)            # URL actually read
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    # Price
    currency: Mapped[Optional[str]] = mapped_column(String(8))
    price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))           # price a shopper pays now
    regular_price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))   # struck-through price, if any
    recommended_price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))  # PVPR shown on the page
    availability: Mapped[Optional[str]] = mapped_column(String(32))  # in_stock | out_of_stock | preorder | unknown
    # Trust & social proof
    rating: Mapped[Optional[float]] = mapped_column(Float)            # 0-5
    review_count: Mapped[Optional[int]] = mapped_column(Integer)
    # Content & conversion
    title: Mapped[Optional[str]] = mapped_column(Text)
    image_count: Mapped[Optional[int]] = mapped_column(Integer)
    description_chars: Mapped[Optional[int]] = mapped_column(Integer)
    bullet_count: Mapped[Optional[int]] = mapped_column(Integer)
    has_specs: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_video: Mapped[Optional[bool]] = mapped_column(Boolean)
    gtin: Mapped[Optional[str]] = mapped_column(String(32))           # EAN shown by the retailer
    extra: Mapped[Optional[dict]] = mapped_column(JSON)               # promo labels, raw values kept as evidence
    listing = relationship("RetailerListing")


class ScrapingRun(Base):
    __tablename__ = "scraping_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="running")  # running | completed | failed | partial
    params: Mapped[Optional[dict]] = mapped_column(JSON)
    stats: Mapped[Optional[dict]] = mapped_column(JSON)


class PageCheckpoint(Base):
    """Pages already processed in a run, so an interrupted run can resume."""
    __tablename__ = "page_checkpoints"
    __table_args__ = (UniqueConstraint("run_id", "url", "stage", name="uq_checkpoint"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("scraping_runs.id"))
    stage: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    done_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExtractionError(Base):
    __tablename__ = "extraction_errors"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scraping_runs.id"))
    stage: Mapped[str] = mapped_column(String(32))            # nav | listing | detail | wtb | verify | data_quality
    severity: Mapped[str] = mapped_column(String(16))          # error | warning | info
    url: Mapped[Optional[str]] = mapped_column(Text)
    product_model: Mapped[Optional[str]] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- Amazon Vendor Central (SP-API) -------------------------------------------------------------------
# Data of TP-Link's own vendor accounts. Commercially sensitive: never committed to the (public) repository;
# stored only in the database configured with TRI_DATABASE_URL (Supabase).

class AmazonReportRequest(Base):
    """Every SP-API report request: the record of which reports each account is authorised for."""
    __tablename__ = "amazon_report_requests"
    __table_args__ = (Index("ix_amazon_req_account_type", "account", "report_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scraping_runs.id"))
    account: Mapped[str] = mapped_column(String(64))                 # label of the refresh token, e.g. "spain"
    marketplace_id: Mapped[str] = mapped_column(String(16))
    report_key: Mapped[str] = mapped_column(String(48))              # TRI name, e.g. sales_manufacturing
    report_type: Mapped[str] = mapped_column(String(80))
    options: Mapped[Optional[dict]] = mapped_column(JSON)
    data_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    data_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    report_id: Mapped[Optional[str]] = mapped_column(String(64))
    # authorised + DONE | FATAL | CANCELLED | IN_PROGRESS (timeout) ; unauthorised | error before creation
    status: Mapped[str] = mapped_column(String(32))
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    error_code: Mapped[Optional[str]] = mapped_column(String(120))
    error_message: Mapped[Optional[str]] = mapped_column(Text)        # Amazon's error text, never credentials
    rows: Mapped[Optional[int]] = mapped_column(Integer)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class AmazonVendorMetric(Base):
    """One row per account / report / view / period / ASIN, as Amazon reports it.

    Re-running a period overwrites the values (Amazon restates recent days); `first_fetched_at` and
    `fetched_at` show when the row was first and last read. All original fields are kept in `metrics`.
    """
    __tablename__ = "amazon_vendor_metrics"
    __table_args__ = (
        UniqueConstraint("account", "marketplace_id", "report_type", "distributor_view", "selling_program",
                         "report_period", "asin", "start_date", "end_date", name="uq_amazon_metric"),
        Index("ix_amazon_metric_asin", "asin"),
        Index("ix_amazon_metric_start", "start_date"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    account: Mapped[str] = mapped_column(String(64))
    marketplace_id: Mapped[str] = mapped_column(String(16))
    report_type: Mapped[str] = mapped_column(String(80))
    distributor_view: Mapped[str] = mapped_column(String(16), default="")   # MANUFACTURING | SOURCING | ""
    selling_program: Mapped[str] = mapped_column(String(16), default="")    # RETAIL | BUSINESS | FRESH | ""
    report_period: Mapped[str] = mapped_column(String(16))                  # DAY | WEEK | ... | HOUR
    asin: Mapped[str] = mapped_column(String(16))
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    currency: Mapped[Optional[str]] = mapped_column(String(8))
    ordered_revenue: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    ordered_units: Mapped[Optional[int]] = mapped_column(Integer)
    shipped_revenue: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    shipped_cogs: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    shipped_units: Mapped[Optional[int]] = mapped_column(Integer)
    customer_returns: Mapped[Optional[int]] = mapped_column(Integer)
    glance_views: Mapped[Optional[int]] = mapped_column(Integer)
    net_ppm: Mapped[Optional[float]] = mapped_column(Float)
    sellable_on_hand_units: Mapped[Optional[int]] = mapped_column(Integer)
    sellable_on_hand_cost: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    unsellable_on_hand_units: Mapped[Optional[int]] = mapped_column(Integer)
    open_po_units: Mapped[Optional[int]] = mapped_column(Integer)
    unfilled_customer_ordered_units: Mapped[Optional[int]] = mapped_column(Integer)
    sourceable_oos_rate: Mapped[Optional[float]] = mapped_column(Float)
    procurable_oos_rate: Mapped[Optional[float]] = mapped_column(Float)
    sell_through_rate: Mapped[Optional[float]] = mapped_column(Float)
    receive_fill_rate: Mapped[Optional[float]] = mapped_column(Float)
    forecast_units: Mapped[Optional[float]] = mapped_column(Float)         # mean forecast (forecasting report)
    metrics: Mapped[Optional[dict]] = mapped_column(JSON)                  # every field of the report row
    request_id: Mapped[Optional[int]] = mapped_column(ForeignKey("amazon_report_requests.id"))
    first_fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AmazonCatalogItem(Base):
    """Catalog data of an ASIN (Catalog Items API) and its link to the Product Master."""
    __tablename__ = "amazon_catalog_items"
    __table_args__ = (UniqueConstraint("marketplace_id", "asin", name="uq_amazon_item"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    marketplace_id: Mapped[str] = mapped_column(String(16))
    asin: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), default="pending")  # ok | not_found | failed | pending
    status_detail: Mapped[Optional[str]] = mapped_column(Text)
    title: Mapped[Optional[str]] = mapped_column(Text)
    brand: Mapped[Optional[str]] = mapped_column(String(120))
    manufacturer: Mapped[Optional[str]] = mapped_column(String(200))
    model_number: Mapped[Optional[str]] = mapped_column(String(200))
    part_number: Mapped[Optional[str]] = mapped_column(String(200))
    eans: Mapped[Optional[list]] = mapped_column(JSON)
    product_type: Mapped[Optional[str]] = mapped_column(String(120))
    browse_classification: Mapped[Optional[str]] = mapped_column(String(300))
    package_quantity: Mapped[Optional[int]] = mapped_column(Integer)
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    image_count: Mapped[Optional[int]] = mapped_column(Integer)
    bullet_count: Mapped[Optional[int]] = mapped_column(Integer)
    sales_rank: Mapped[Optional[int]] = mapped_column(Integer)                 # best classification rank
    sales_rank_category: Mapped[Optional[str]] = mapped_column(String(300))
    raw: Mapped[Optional[dict]] = mapped_column(JSON)
    # Product Master link. method: wtb_link (ASIN in an official Where to Buy link) | ean | model_number
    # | manual | unmapped. Never guessed from the title alone.
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"))
    variant_id: Mapped[Optional[int]] = mapped_column(ForeignKey("product_variants.id"))
    mapping_method: Mapped[str] = mapped_column(String(32), default="unmapped")
    mapping_note: Mapped[Optional[str]] = mapped_column(Text)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class AmazonCatalogObservation(Base):
    """Append-only history of what Amazon showed for an ASIN: sales rank and content signals."""
    __tablename__ = "amazon_catalog_observations"
    __table_args__ = (Index("ix_amazon_catobs_asin_time", "asin", "observed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    marketplace_id: Mapped[str] = mapped_column(String(16))
    asin: Mapped[str] = mapped_column(String(16))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    title: Mapped[Optional[str]] = mapped_column(Text)
    image_count: Mapped[Optional[int]] = mapped_column(Integer)
    bullet_count: Mapped[Optional[int]] = mapped_column(Integer)
    sales_rank: Mapped[Optional[int]] = mapped_column(Integer)
    sales_rank_category: Mapped[Optional[str]] = mapped_column(String(300))
    sales_ranks: Mapped[Optional[list]] = mapped_column(JSON)


# --- Amazon.es product pages (public pages, read in a browser) --------------------------------------------
# What any visitor sees on amazon.es/dp/<ASIN>. Stored only in TRI_DATABASE_URL (Supabase), never committed.

class AmazonPageObservation(Base):
    """One visit to an Amazon.es product page: featured offer (Buy Box), other offers, content and ratings.

    Append-only history. A visit that hit a captcha or a missing page is also recorded (status) so a gap is
    never mistaken for "no listing". Values the page did not show stay NULL.
    """
    __tablename__ = "amazon_page_observations"
    __table_args__ = (Index("ix_amazon_pageobs_asin_time", "asin", "observed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scraping_runs.id"))
    marketplace_id: Mapped[str] = mapped_column(String(16), default="A1RKKUPIHCS9HS")
    asin: Mapped[str] = mapped_column(String(16))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(32))     # ok | captcha | not_found | error
    status_detail: Mapped[Optional[str]] = mapped_column(Text)
    page_url: Mapped[Optional[str]] = mapped_column(Text)
    delivery_location: Mapped[Optional[str]] = mapped_column(String(200))
    # Featured offer (Buy Box)
    title: Mapped[Optional[str]] = mapped_column(Text)
    currency: Mapped[Optional[str]] = mapped_column(String(8))
    price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    list_price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    list_price_type: Mapped[Optional[str]] = mapped_column(String(16))   # recommended | previous
    unit_price: Mapped[Optional[str]] = mapped_column(String(120))
    availability: Mapped[Optional[str]] = mapped_column(Text)
    availability_status: Mapped[Optional[str]] = mapped_column(String(32))  # in_stock | out_of_stock | limited | preorder | other
    has_buybox: Mapped[Optional[bool]] = mapped_column(Boolean)
    buybox_seller: Mapped[Optional[str]] = mapped_column(String(300))
    buybox_seller_id: Mapped[Optional[str]] = mapped_column(String(32))
    buybox_ships_from: Mapped[Optional[str]] = mapped_column(String(300))
    sold_by_amazon: Mapped[Optional[bool]] = mapped_column(Boolean)
    # Other offers
    other_offers_count: Mapped[Optional[int]] = mapped_column(Integer)
    other_offers_from: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    other_offers_label: Mapped[Optional[str]] = mapped_column(String(120))
    offers_read: Mapped[Optional[int]] = mapped_column(Integer)          # offers stored in amazon_offer_observations
    # Promotions & badges
    coupon: Mapped[Optional[str]] = mapped_column(Text)
    promotion: Mapped[Optional[str]] = mapped_column(Text)
    deal_badge: Mapped[Optional[str]] = mapped_column(Text)
    amazons_choice: Mapped[Optional[bool]] = mapped_column(Boolean)
    best_seller_badge: Mapped[Optional[str]] = mapped_column(Text)
    bought_last_month: Mapped[Optional[int]] = mapped_column(Integer)
    # Ratings
    rating: Mapped[Optional[float]] = mapped_column(Float)
    rating_count: Mapped[Optional[int]] = mapped_column(Integer)
    rating_histogram: Mapped[Optional[dict]] = mapped_column(JSON)
    review_summary: Mapped[Optional[str]] = mapped_column(Text)
    # Content
    bullet_count: Mapped[Optional[int]] = mapped_column(Integer)
    bullets: Mapped[Optional[list]] = mapped_column(JSON)
    description_chars: Mapped[Optional[int]] = mapped_column(Integer)
    has_aplus: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_brand_story: Mapped[Optional[bool]] = mapped_column(Boolean)
    image_count: Mapped[Optional[int]] = mapped_column(Integer)
    video_count: Mapped[Optional[int]] = mapped_column(Integer)
    has_video: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_variations: Mapped[Optional[bool]] = mapped_column(Boolean)
    main_image: Mapped[Optional[str]] = mapped_column(Text)
    brand: Mapped[Optional[str]] = mapped_column(String(120))
    model_number: Mapped[Optional[str]] = mapped_column(String(200))
    first_available: Mapped[Optional[str]] = mapped_column(String(64))
    sales_rank: Mapped[Optional[int]] = mapped_column(Integer)
    sales_rank_category: Mapped[Optional[str]] = mapped_column(String(300))
    sales_ranks: Mapped[Optional[list]] = mapped_column(JSON)
    breadcrumbs: Mapped[Optional[list]] = mapped_column(JSON)


class AmazonOfferObservation(Base):
    """One offer of the 'Otros vendedores' panel at one visit (Amazon, the brand store or a third party)."""
    __tablename__ = "amazon_offer_observations"
    __table_args__ = (Index("ix_amazon_offerobs_asin_time", "asin", "observed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("amazon_page_observations.id", ondelete="CASCADE"))
    asin: Mapped[str] = mapped_column(String(16))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    position: Mapped[Optional[int]] = mapped_column(Integer)
    is_buybox: Mapped[bool] = mapped_column(Boolean, default=False)
    seller: Mapped[Optional[str]] = mapped_column(String(300))
    seller_id: Mapped[Optional[str]] = mapped_column(String(32))
    price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    condition: Mapped[Optional[str]] = mapped_column(String(120))
    ships_from: Mapped[Optional[str]] = mapped_column(String(300))
    fba: Mapped[Optional[bool]] = mapped_column(Boolean)
    seller_rating: Mapped[Optional[float]] = mapped_column(Float)
    seller_ratings_count: Mapped[Optional[int]] = mapped_column(Integer)
    seller_positive_pct: Mapped[Optional[int]] = mapped_column(Integer)
    delivery: Mapped[Optional[str]] = mapped_column(Text)


class AmazonReview(Base):
    """A customer review shown on the product page. One row per review (deduplicated); reviewer names are not
    stored. Amazon shows ~8-13 reviews per page without signing in; the full list is not read."""
    __tablename__ = "amazon_reviews"
    __table_args__ = (UniqueConstraint("asin", "review_id", name="uq_amazon_review"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    asin: Mapped[str] = mapped_column(String(16))
    review_id: Mapped[str] = mapped_column(String(32))
    rating: Mapped[Optional[float]] = mapped_column(Float)
    title: Mapped[Optional[str]] = mapped_column(Text)
    body: Mapped[Optional[str]] = mapped_column(Text)
    review_date: Mapped[Optional[str]] = mapped_column(String(10))       # YYYY-MM-DD
    country: Mapped[Optional[str]] = mapped_column(String(80))
    verified: Mapped[Optional[bool]] = mapped_column(Boolean)
    helpful_votes: Mapped[Optional[int]] = mapped_column(Integer)
    variant: Mapped[Optional[str]] = mapped_column(String(300))
    translated: Mapped[Optional[bool]] = mapped_column(Boolean)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
