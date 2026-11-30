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


def create_views(engine) -> None:
    """(Re)create the web views. Idempotent and non-destructive: views hold no data."""
    pg = engine.dialect.name == "postgresql"
    with engine.begin() as conn:
        for name, sql in WEB_VIEWS.items():
            if pg:
                conn.execute(text(f"CREATE OR REPLACE VIEW {name} WITH (security_invoker = on) AS {sql}"))
            else:
                conn.execute(text(f"DROP VIEW IF EXISTS {name}"))
                conn.execute(text(f"CREATE VIEW {name} AS {sql}"))
