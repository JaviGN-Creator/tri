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
    retailer_product_id: Mapped[Optional[str]] = mapped_column(String(120))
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
