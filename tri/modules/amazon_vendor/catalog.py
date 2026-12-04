"""Catalog Items API (2022-04-01): title, brand, model, EANs, images, sales rank per ASIN."""
from __future__ import annotations

import re

from tri.modules.amazon_vendor.client import SpApiClient

CATALOG_PATH = "/catalog/2022-04-01/items"
INCLUDED = "summaries,identifiers,images,attributes,salesRanks,classifications,productTypes"
BATCH = 20  # max identifiers per searchCatalogItems call


def fetch_items(client: SpApiClient, marketplace_id: str, asins: list[str]) -> tuple[dict[str, dict], list[str]]:
    """Catalog items by ASIN. Returns (items by ASIN, ASINs Amazon did not return)."""
    found: dict[str, dict] = {}
    for i in range(0, len(asins), BATCH):
        chunk = asins[i:i + BATCH]
        body = client.request("searchCatalogItems", "GET", CATALOG_PATH, params={
            "identifiers": ",".join(chunk), "identifiersType": "ASIN", "marketplaceIds": marketplace_id,
            "includedData": INCLUDED, "pageSize": BATCH})
        for item in body.get("items", []):
            if item.get("asin"):
                found[item["asin"].upper()] = item
    return found, [a for a in asins if a not in found]


def _for_mp(entries, marketplace_id):
    for e in entries or []:
        if e.get("marketplaceId") in (None, marketplace_id):
            return e
    return None


def _attr(item: dict, name: str):
    vals = (item.get("attributes") or {}).get(name) or []
    return vals[0].get("value") if vals and isinstance(vals[0], dict) else None


def parse_item(item: dict, marketplace_id: str) -> dict:
    s = _for_mp(item.get("summaries"), marketplace_id) or {}
    ids = _for_mp(item.get("identifiers"), marketplace_id) or {}
    eans = sorted({x.get("identifier") for x in ids.get("identifiers", [])
                   if x.get("identifierType") in ("EAN", "GTIN", "UPC") and x.get("identifier")})
    imgs = (_for_mp(item.get("images"), marketplace_id) or {}).get("images", [])
    main = next((x for x in imgs if x.get("variant") == "MAIN"), imgs[0] if imgs else None)
    ranks = _for_mp(item.get("salesRanks"), marketplace_id) or {}
    all_ranks = [{"kind": "display_group", "title": r.get("title"), "rank": r.get("rank")} for r in ranks.get("displayGroupRanks", [])] + \
                [{"kind": "classification", "title": r.get("title"), "rank": r.get("rank")} for r in ranks.get("classificationRanks", [])]
    best = (sorted([r for r in all_ranks if r["kind"] == "display_group" and r["rank"]], key=lambda r: r["rank"])
            or sorted([r for r in all_ranks if r["rank"]], key=lambda r: r["rank"]) or [None])[0]
    bullets = (item.get("attributes") or {}).get("bullet_point") or []
    ptype = _for_mp(item.get("productTypes"), marketplace_id) or {}
    qty = s.get("packageQuantity") or _attr(item, "item_package_quantity") or _attr(item, "number_of_items")
    try:
        qty = int(qty) if qty is not None else None
    except (TypeError, ValueError):
        qty = None
    return {
        "title": s.get("itemName"), "brand": s.get("brand") or s.get("brandName"),
        "manufacturer": s.get("manufacturer"), "model_number": s.get("modelNumber") or _attr(item, "model_number"),
        "part_number": s.get("partNumber") or _attr(item, "part_number"), "eans": eans or None,
        "product_type": ptype.get("productType"),
        "browse_classification": (s.get("browseClassification") or {}).get("displayName"),
        "package_quantity": qty, "image_url": (main or {}).get("link"),
        "image_count": len({x.get("variant") for x in imgs}) if imgs else 0,
        "bullet_count": len(bullets), "sales_rank": best["rank"] if best else None,
        "sales_rank_category": best["title"] if best else None, "sales_ranks": all_ranks or None,
    }


PACK_RE = re.compile(r"(?:\bpack\s*(?:de\s*)?(\d+)\b|(?<!\w)(\d+)\s*[-‑ ]?(?:pack|unidades|uds?)\b)", re.I)


def pack_from_text(*texts: str | None) -> int | None:
    for t in texts:
        if not t:
            continue
        m = PACK_RE.search(t)
        if m:
            n = int(next(g for g in m.groups() if g))
            if 1 < n <= 20:
                return n
    return None
