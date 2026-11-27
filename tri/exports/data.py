"""Read models for exports: flat rows built from the Product Master database."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Optional

from sqlalchemy import select

from tri.db.models import (Brand, Category, ExtractionError, Product, ProductVariant, Retailer,
                           RetailerListing, ScrapingRun)

STATUS_ES = {
    "verified": "Verificado",
    "verified_redirect_generic": "Redirige a página genérica",
    "broken": "Roto (404)",
    "unverifiable_blocked": "No verificable (bloqueo tienda)",
    "unverifiable_robots": "No verificable (robots.txt)",
    "unverifiable_network": "No verificado (sin acceso de red)",
    "error": "Error",
    "not_checked": "Sin verificar",
}
LINK_TYPE_ES = {"product": "Producto", "search": "Búsqueda", "category": "Categoría",
                "homepage": "Página principal", "other": "Otro"}
FOUND_ON_ES = {"detail": "Web oficial (ficha)", "listing": "Web oficial (listado)", "both": "Web oficial",
               "manual": "Manual (Excel)", "search": "Búsqueda web (no oficial)"}
EXPORT_STATUSES = ("active",)   # EOL / not listed products are excluded from exports (kept in DB)


def variant_label(v: ProductVariant) -> Optional[str]:
    return v.pack_label or None


def load(db, module: str = "catalogue_tplink_es"):
    cats = {c.id: c for c in db.scalars(select(Category))}
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    rets = {r.id: r for r in db.scalars(select(Retailer))}
    products = db.scalars(select(Product).where(Product.status.in_(EXPORT_STATUSES))
                          .order_by(Product.main_section, Product.category_id, Product.model)).all()
    excluded = db.scalars(select(Product).where(Product.status.not_in(EXPORT_STATUSES))).all()
    last_run = db.scalars(select(ScrapingRun).where(ScrapingRun.module == module)
                          .order_by(ScrapingRun.id.desc())).first()
    last_verify = db.scalars(select(ScrapingRun).where(ScrapingRun.module == "verify_wtb_links")
                             .order_by(ScrapingRun.id.desc())).first()
    last_merc = db.scalars(select(ScrapingRun).where(ScrapingRun.module == "catalogue_mercusys_es")
                           .order_by(ScrapingRun.id.desc())).first()
    run_ids = [r.id for r in (last_run, last_merc, last_verify) if r]
    errors = db.scalars(select(ExtractionError).where(ExtractionError.run_id.in_(run_ids))
                        .order_by(ExtractionError.id)).all() if run_ids else []

    variants_rows, listing_rows = [], []
    by_id = {p.id: p for p in products}
    aliases: dict[int, list[str]] = {}
    for p in products:
        if p.canonical_product_id:
            aliases.setdefault(p.canonical_product_id, []).append(p.model)
    for p in products:
        canon = by_id.get(p.canonical_product_id) if p.canonical_product_id else None
        base = {
            "brand": brands.get(p.brand_id), "section": p.main_section,
            "category": cats[p.category_id].name if p.category_id else None,
            "subcategory": cats[p.subcategory_id].name if p.subcategory_id else None,
            "model": canon.model if canon else p.model, "web_model": p.model,
            "retail_equivalent_of": canon.model if canon else None,
            "equivalent_retail_models": ", ".join(sorted(aliases.get(p.id, []))) or None,
            "canonical_product_id": canon.id if canon else p.id,
            "product_name": p.name, "official_product_url": p.official_url,
            "image_url": p.image_url, "product_status": p.status, "site_tags": ", ".join(p.site_tags or []),
            "extracted_at": p.extracted_at.isoformat() if p.extracted_at else None,
            "product_id": p.id,
        }
        for v in sorted(p.variants, key=lambda x: (x.pack_size or 0, x.id)):
            active = [l for l in v.listings if l.active]
            vrow = dict(base, variant=variant_label(v), pack_size=v.pack_size or 1, hardware_version=v.hardware_version,
                        variant_official_url=v.official_url, variant_image_url=v.image_url or p.image_url,
                        source_variant_id=v.source_variant_id, wtb_status=v.wtb_status,
                        retailer_count=len({l.retailer_id for l in active}), listing_count=len(active),
                        variant_id=v.id, listings=[])
            for l in sorted(active, key=lambda x: (rets[x.retailer_id].name, x.id)):
                r = rets[l.retailer_id]
                lrow = dict(
                    {k: vrow[k] for k in ("brand", "section", "category", "subcategory", "model", "web_model",
                                          "retail_equivalent_of", "variant", "hardware_version", "product_name",
                                          "source_variant_id")},
                    official_product_url=v.official_url or p.official_url, image_url=vrow["variant_image_url"],
                    retailer=r.name, retailer_domain=r.domain, original_wtb_url=l.original_url,
                    clean_url=l.clean_url, final_destination_url=l.final_url,
                    retailer_product_id=l.retailer_product_id, asin=l.asin, link_type=l.link_type,
                    link_type_es=LINK_TYPE_ES.get(l.link_type, l.link_type), found_on=l.found_on, found_on_es=FOUND_ON_ES.get(l.found_on, l.found_on),
                    source_note=l.source_note,
                    verification_status=l.verification_status,
                    link_status=STATUS_ES.get(l.verification_status, l.verification_status),
                    http_status=l.http_status,
                    last_checked=(l.last_verified_at or l.last_seen).isoformat() if (l.last_verified_at or l.last_seen) else None,
                    first_seen=l.first_seen.isoformat() if l.first_seen else None,
                )
                vrow["listings"].append(lrow)
                listing_rows.append(lrow)
            variants_rows.append(vrow)
    variants_rows.sort(key=lambda r: (r["section"] or "", r["category"] or "", r["model"].lower(),
                                      r["retail_equivalent_of"] is not None, r["pack_size"]))
    listing_rows = [l for v in variants_rows for l in v["listings"]]
    return {
        "variants": variants_rows, "listings": listing_rows, "errors": errors, "retailers": rets,
        "categories": cats, "excluded": excluded, "last_run": last_run, "last_verify": last_verify,
        "products": products, "last_mercusys": last_merc,
    }


def retailer_stats(data) -> list[dict]:
    total_variants = len(data["variants"])
    agg = defaultdict(lambda: {"listings": 0, "variants": set(), "products": set(), "types": Counter(),
                               "status": Counter()})
    for l in data["listings"]:
        a = agg[(l["retailer"], l["retailer_domain"])]
        a["listings"] += 1
        a["variants"].add((l["web_model"], l["variant"], l["source_variant_id"]))
        a["products"].add(l["web_model"])
        a["types"][l["link_type"]] += 1
        a["status"][l["verification_status"]] += 1
    out = []
    for (name, dom), a in sorted(agg.items(), key=lambda kv: -kv[1]["listings"]):
        r = next((x for x in data["retailers"].values() if x.name == name), None)
        out.append({
            "retailer": name, "domain": dom, "official_store": bool(r and r.is_official_store),
            "identified_by": r.identified_by if r else None, "listings": a["listings"],
            "products": len(a["products"]), "variants": len(a["variants"]),
            "variant_coverage": len(a["variants"]) / total_variants if total_variants else 0,
            "product_links": a["types"].get("product", 0),
            "generic_links": sum(v for k, v in a["types"].items() if k != "product"),
            **{f"st_{k}": a["status"].get(k, 0) for k in STATUS_ES},
        })
    return out
