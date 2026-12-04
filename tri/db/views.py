"""Read-only SQL views consumed by the TRI web platform (web/).

The same view definitions run on SQLite (local snapshot export) and PostgreSQL / Supabase (live data),
so the web app receives identical rows from both sources. Only active, in-scope products and active
listings are exposed, matching the Excel/CSV exports. On PostgreSQL the views are created with
``security_invoker`` so the Row Level Security policies of the underlying tables apply to web users.
"""
from __future__ import annotations

from sqlalchemy import text

WEB_VIEWS: dict[str, str] = {
    "web_variants": """
        SELECT v.id AS variant_id, p.id AS product_id,
               COALESCE(p.canonical_product_id, p.id) AS canonical_product_id,
               COALESCE(cb.name, b.name) AS brand, p.main_section AS section,
               c.name AS category, sc.name AS subcategory,
               COALESCE(cp.model, p.model) AS model, p.model AS web_model,
               cp.model AS retail_equivalent_of,
               p.name AS product_name, p.official_url, p.image_url, p.site_tags, p.status AS product_status,
               v.pack_label AS variant_label, COALESCE(v.pack_size, 1) AS pack_size, v.hardware_version,
               v.official_url AS variant_url, COALESCE(v.image_url, p.image_url) AS variant_image_url,
               v.source_variant_id, v.wtb_status, p.extracted_at, v.first_seen, v.last_seen
        FROM product_variants v
        JOIN products p ON p.id = v.product_id
        LEFT JOIN products cp ON cp.id = p.canonical_product_id
        LEFT JOIN brands b ON b.id = p.brand_id
        LEFT JOIN brands cb ON cb.id = cp.brand_id
        LEFT JOIN categories c ON c.id = p.category_id
        LEFT JOIN categories sc ON sc.id = p.subcategory_id
        WHERE p.status = 'active'
    """,
    "web_listings": """
        SELECT l.id AS listing_id, l.variant_id, r.name AS retailer, r.domain AS retailer_domain,
               r.is_official_store, l.original_url, l.clean_url, l.final_url, l.retailer_product_id, l.asin,
               l.link_type, l.found_on, l.source_note, l.verification_status, l.http_status,
               COALESCE(l.last_verified_at, l.last_seen) AS last_checked, l.first_seen, l.last_seen
        FROM retailer_listings l
        JOIN retailers r ON r.id = l.retailer_id
        JOIN product_variants v ON v.id = l.variant_id
        JOIN products p ON p.id = v.product_id
        WHERE l.active = TRUE AND p.status = 'active'
    """,
    # Latest state of each listing's retailer page: the last attempt (status, why there is no data) and the
    # values of the last successful read, so one blocked visit does not erase the last known data.
    "web_observations": """
        SELECT l.id AS listing_id, a.status AS last_status, a.status_detail AS last_status_detail,
               a.observed_at AS last_attempt_at, a.method,
               d.observed_at AS data_observed_at, d.status AS data_status, d.page_url,
               d.currency, d.price, d.regular_price, d.recommended_price, d.availability,
               d.rating, d.review_count, d.title, d.image_count, d.description_chars, d.bullet_count,
               d.has_specs, d.has_video, d.gtin
        FROM retailer_listings l
        JOIN product_variants v ON v.id = l.variant_id
        JOIN products p ON p.id = v.product_id
        JOIN (SELECT listing_id, MAX(id) AS id FROM listing_observations GROUP BY listing_id) la
             ON la.listing_id = l.id
        JOIN listing_observations a ON a.id = la.id
        LEFT JOIN (SELECT listing_id, MAX(id) AS id FROM listing_observations
                   WHERE status IN ('ok', 'partial') GROUP BY listing_id) ld ON ld.listing_id = l.id
        LEFT JOIN listing_observations d ON d.id = ld.id
        WHERE l.active = TRUE AND p.status = 'active'
    """,
    "web_runs": """
        SELECT id AS run_id, module, status, started_at, finished_at
        FROM scraping_runs
    """,
}


def _recent_days(pg: bool, days: int) -> str:
    """Rows of the last `days` days of DAY data (relative to the newest day stored, not to today)."""
    newest = "(SELECT MAX(start_date) FROM amazon_vendor_metrics WHERE report_period = 'DAY')"
    if pg:
        return f"m.start_date >= {newest} - INTERVAL '{days - 1} days'"
    return f"datetime(m.start_date) >= datetime({newest}, '-{days - 1} days')"


def _pick(col: str, report: str, view: str | None = None) -> str:
    cond = f"m.report_type = '{report}'" + (f" AND m.distributor_view = '{view}'" if view else "")
    return f"MAX(CASE WHEN {cond} THEN m.{col} END)"


SALES, TRAFFIC, INV, PPM = ("GET_VENDOR_SALES_REPORT", "GET_VENDOR_TRAFFIC_REPORT", "GET_VENDOR_INVENTORY_REPORT",
                            "GET_VENDOR_NET_PURE_PRODUCT_MARGIN_REPORT")


def amazon_views(pg: bool) -> dict[str, str]:
    """Amazon Vendor views: one row per account / ASIN / day (last 8 weeks), catalog + mapping, access."""
    return {
        "web_amazon_daily": f"""
            SELECT m.account, m.asin, m.start_date AS day, MAX(m.currency) AS currency,
                   {_pick("ordered_revenue", SALES, "MANUFACTURING")} AS ordered_revenue,
                   {_pick("ordered_units", SALES, "MANUFACTURING")} AS ordered_units,
                   {_pick("shipped_revenue", SALES, "MANUFACTURING")} AS shipped_revenue,
                   {_pick("shipped_units", SALES, "MANUFACTURING")} AS shipped_units,
                   {_pick("customer_returns", SALES, "MANUFACTURING")} AS customer_returns,
                   {_pick("shipped_cogs", SALES, "SOURCING")} AS sourcing_shipped_cogs,
                   {_pick("shipped_units", SALES, "SOURCING")} AS sourcing_shipped_units,
                   {_pick("glance_views", TRAFFIC)} AS glance_views,
                   {_pick("net_ppm", PPM)} AS net_ppm,
                   COALESCE({_pick("sellable_on_hand_units", INV, "SOURCING")},
                            {_pick("sellable_on_hand_units", INV, "MANUFACTURING")}) AS sellable_on_hand_units,
                   COALESCE({_pick("open_po_units", INV, "SOURCING")},
                            {_pick("open_po_units", INV, "MANUFACTURING")}) AS open_po_units,
                   COALESCE({_pick("sourceable_oos_rate", INV, "SOURCING")},
                            {_pick("sourceable_oos_rate", INV, "MANUFACTURING")}) AS sourceable_oos_rate,
                   COALESCE({_pick("sell_through_rate", INV, "SOURCING")},
                            {_pick("sell_through_rate", INV, "MANUFACTURING")}) AS sell_through_rate
            FROM amazon_vendor_metrics m
            WHERE m.report_period = 'DAY' AND {_recent_days(pg, 56)}
            GROUP BY m.account, m.asin, m.start_date
        """,
        "web_amazon_items": """
            SELECT i.asin, i.marketplace_id, i.status, i.title, i.brand AS amazon_brand, i.model_number,
                   i.part_number, i.package_quantity, i.image_url, i.image_count, i.bullet_count,
                   i.sales_rank, i.sales_rank_category, i.mapping_method, i.mapping_note,
                   COALESCE(p.canonical_product_id, p.id) AS product_id, i.variant_id,
                   COALESCE(cp.model, p.model) AS model, COALESCE(cb.name, b.name) AS brand,
                   p.main_section AS section, i.fetched_at, i.first_seen, i.last_seen
            FROM amazon_catalog_items i
            LEFT JOIN products p ON p.id = i.product_id
            LEFT JOIN products cp ON cp.id = p.canonical_product_id
            LEFT JOIN brands b ON b.id = p.brand_id
            LEFT JOIN brands cb ON cb.id = cp.brand_id
        """,
        "web_amazon_access": """
            SELECT r.account, r.report_key, r.report_type, r.status, r.http_status, r.error_code, r.rows,
                   r.data_start, r.data_end, r.finished_at
            FROM amazon_report_requests r
            JOIN (SELECT account, report_key, MAX(id) AS id FROM amazon_report_requests
                  GROUP BY account, report_key) x ON x.id = r.id
        """,
    }


def amazon_page_views(pg: bool) -> dict[str, str]:
    """Amazon.es product pages (amazon_pages module): latest read per ASIN with its Product Master link, the
    offers of that read, reviews seen, and a 90-day history of price / Buy Box / ratings."""
    since = "CURRENT_TIMESTAMP - INTERVAL '90 days'" if pg else "datetime('now', '-90 days')"
    # Product Master link: Catalog Items mapping (SP-API) first, otherwise the official Where to Buy link.
    product = """
        LEFT JOIN amazon_catalog_items ci ON ci.asin = x.asin
        LEFT JOIN (SELECT l.asin, MIN(l.variant_id) AS variant_id FROM retailer_listings l
                   JOIN retailers r ON r.id = l.retailer_id
                   WHERE r.name = 'Amazon' AND l.asin IS NOT NULL AND l.active = TRUE GROUP BY l.asin) wl
             ON wl.asin = x.asin
        LEFT JOIN product_variants wv ON wv.id = COALESCE(ci.variant_id, wl.variant_id)
        LEFT JOIN products p ON p.id = COALESCE(ci.product_id, wv.product_id)
        LEFT JOIN products cp ON cp.id = p.canonical_product_id
        LEFT JOIN brands b ON b.id = COALESCE(cp.brand_id, p.brand_id)
    """
    return {
        "web_amazon_pages": f"""
            SELECT x.asin, a.status AS last_status, a.status_detail AS last_status_detail,
                   a.observed_at AS last_attempt_at, d.observed_at AS data_observed_at, d.page_url,
                   d.title, d.price, d.list_price, d.list_price_type, d.availability, d.availability_status,
                   d.has_buybox, d.buybox_seller, d.buybox_seller_id, d.buybox_ships_from, d.sold_by_amazon,
                   d.other_offers_count, d.other_offers_from, d.offers_read, d.coupon, d.promotion, d.deal_badge,
                   d.amazons_choice, d.best_seller_badge, d.bought_last_month,
                   d.rating, d.rating_count, d.rating_histogram, d.bullet_count, d.description_chars,
                   d.has_aplus, d.has_brand_story, d.image_count, d.video_count, d.has_video, d.has_variations,
                   d.main_image, d.brand AS amazon_brand, d.model_number, d.sales_rank, d.sales_rank_category,
                   d.delivery_location,
                   COALESCE(cp.id, p.id) AS product_id, COALESCE(ci.variant_id, wl.variant_id) AS variant_id,
                   COALESCE(cp.model, p.model) AS model, b.name AS brand, p.main_section AS section,
                   CASE WHEN ci.product_id IS NOT NULL THEN ci.mapping_method
                        WHEN wl.variant_id IS NOT NULL THEN 'wtb_link' ELSE 'unmapped' END AS mapping_method
            FROM (SELECT asin, MAX(id) AS id FROM amazon_page_observations GROUP BY asin) x
            JOIN amazon_page_observations a ON a.id = x.id
            LEFT JOIN (SELECT asin, MAX(id) AS id FROM amazon_page_observations WHERE status = 'ok'
                       GROUP BY asin) xd ON xd.asin = x.asin
            LEFT JOIN amazon_page_observations d ON d.id = xd.id
            {product}
        """,
        "web_amazon_offers": """
            SELECT o.asin, o.observed_at, o.position, o.is_buybox, o.seller, o.seller_id, o.price, o.condition,
                   o.ships_from, o.fba, o.seller_rating, o.seller_ratings_count, o.seller_positive_pct, o.delivery
            FROM amazon_offer_observations o
            JOIN (SELECT asin, MAX(observation_id) AS oid FROM amazon_offer_observations GROUP BY asin) x
                 ON x.oid = o.observation_id
        """,
        "web_amazon_reviews": """
            SELECT asin, review_id, rating, title, body, review_date, country, verified, helpful_votes, variant,
                   translated, first_seen, last_seen
            FROM amazon_reviews
        """,
        "web_amazon_page_history": f"""
            SELECT asin, observed_at, price, list_price, has_buybox, buybox_seller, sold_by_amazon,
                   other_offers_count, other_offers_from, availability_status, rating, rating_count, sales_rank
            FROM amazon_page_observations
            WHERE status = 'ok' AND observed_at >= {since}
        """,
    }


def create_views(engine) -> None:
    """(Re)create the web views. Idempotent and non-destructive: views hold no data."""
    pg = engine.dialect.name == "postgresql"
    with engine.begin() as conn:
        for name, sql in {**WEB_VIEWS, **amazon_views(pg), **amazon_page_views(pg)}.items():
            if pg:
                conn.execute(text(f"CREATE OR REPLACE VIEW {name} WITH (security_invoker = on) AS {sql}"))
            else:
                conn.execute(text(f"DROP VIEW IF EXISTS {name}"))
                conn.execute(text(f"CREATE VIEW {name} AS {sql}"))
