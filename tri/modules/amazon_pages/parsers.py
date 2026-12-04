"""Turn the raw strings read from an Amazon.es product page (extract.js / extract_offers.js) into typed values.

Pure functions, no browser: tested in tests/test_amazon_pages.py. Spanish formats: "1.039,94 €", "4,6 de 5
estrellas", "(159.360)", "nº16 en Electrónica (Ver el Top 100 en Electrónica) nº2 en Cámaras de vigilancia".
"""
from __future__ import annotations

import re
from typing import Optional

AMAZON_SELLER_ID = "A1AT7YVPFBWXBL"   # Amazon.es retail (sold by Amazon)
_NUM = r"\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+(?:,\d+)?"


def _clean(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    s = re.sub(r"[‎‏\xa0]", " ", str(s))
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def es_number(s: Optional[str]) -> Optional[float]:
    """'1.039,94' -> 1039.94 ; '4.5' (seller ratings use a dot) -> 4.5 ; '159.360' -> 159360."""
    if not s:
        return None
    s = s.strip()
    if "," in s:
        return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        return float(s.replace(".", ""))
    try:
        return float(s)
    except ValueError:
        return None


def price(s: Optional[str]) -> Optional[float]:
    """First euro amount in the text: '49,99 € con un ahorro del 17 %' -> 49.99."""
    s = _clean(s)
    if not s:
        return None
    m = re.search(rf"({_NUM})\s*€", s) or re.search(rf"€\s*({_NUM})", s)
    return es_number(m.group(1)) if m else None


def rating(s: Optional[str]) -> Optional[float]:
    m = re.search(r"(\d(?:[.,]\d)?)\s*de\s*5", _clean(s) or "")
    return es_number(m.group(1).replace(".", ",")) if m else None


def count(s: Optional[str]) -> Optional[int]:
    """'(159.360)' / '1.234 valoraciones' / '2 mil+ comprados' -> int."""
    s = _clean(s)
    if not s:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*mil\b", s)
    if m:
        return int(es_number(m.group(1).replace(".", ",")) * 1000)
    m = re.search(r"\d{1,3}(?:\.\d{3})+|\d+", s)
    return int(m.group(0).replace(".", "")) if m else None


def other_offers(s: Optional[str]) -> tuple[Optional[int], Optional[float], Optional[str]]:
    """'Nueva & De segunda mano (13) desde 47,99€' -> (13, 47.99, 'Nueva & De segunda mano')."""
    s = _clean(s)
    if not s:
        return None, None, None
    m = re.search(r"^(.*?)\((\d+)\)", s)
    n = int(m.group(2)) if m else None
    label = _clean(m.group(1).replace("Otros vendedores en Amazon", "")) if m else None
    d = re.search(rf"desde\s*({_NUM})\s*€", s)
    return n, (es_number(d.group(1)) if d else None), label


def sales_ranks(s: Optional[str]) -> list[dict]:
    """'nº16 en Electrónica (Ver el Top 100 ...) nº2 en Cámaras de vigilancia' -> [{rank, category}, ...]."""
    s = re.sub(r"\(Ver el Top 100[^)]*\)", " ", _clean(s) or "")
    out = []
    for m in re.finditer(r"n\.?º\s*(\d{1,3}(?:\.\d{3})*|\d+)\s+en\s+(.+?)(?=\s+n\.?º\s*\d|$)", s):
        out.append({"rank": int(m.group(1).replace(".", "")), "category": m.group(2).strip()})
    return out


def histogram(rows: list[str] | None) -> Optional[dict]:
    """['5 estrellas 78%', ...] -> {'5': 78, '4': 14, ...}."""
    h = {}
    for r in rows or []:
        m = re.search(r"(\d{1,3})\s*por ciento.*?([1-5])\s*estrellas?", r or "")
        if m:
            star, pct = m.group(2), m.group(1)
        else:
            m = re.search(r"([1-5])\s*estrellas?\D*?(\d{1,3})\s*%", r or "")
            star, pct = (m.group(1), m.group(2)) if m else (None, None)
        if star and star not in h:
            h[star] = int(pct)
    if not h:
        return None
    # A 0 % row has no link (and no aria-label) on the page: fill it only when the shown rows add up to ~100 %.
    if abs(sum(h.values()) - 100) <= 2:
        h = {str(k): h.get(str(k), 0) for k in range(5, 0, -1)}
    return h


_MONTHS = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                       "septiembre", "octubre", "noviembre", "diciembre"], 1)}


def review_date(s: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """'Reseñado en España el 22 de octubre de 2026' -> ('2026-10-22', 'España')."""
    s = _clean(s) or ""
    m = re.search(r"en\s+(?:el\s+|la\s+|los\s+)?(.+?)\s+el\s+(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})", s)
    if not m or m.group(3).lower() not in _MONTHS:
        return None, None
    return f"{int(m.group(4)):04d}-{_MONTHS[m.group(3).lower()]:02d}-{int(m.group(2)):02d}", m.group(1)


def helpful_votes(s: Optional[str]) -> Optional[int]:
    s = _clean(s)
    if not s:
        return None
    if re.search(r"\buna persona\b", s):
        return 1
    return count(s)


def availability(s: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Text without embedded JSON, plus a status: in_stock | out_of_stock | limited | preorder | other."""
    s = _clean(re.split(r"\s*\{", s or "", maxsplit=1)[0])
    if not s:
        return None, None
    low = s.lower()
    if "agotado" in low or "no disponible" in low or "no está disponible" in low:
        st = "out_of_stock"
    elif re.search(r"solo quedan?|quedan \d", low):
        st = "limited"
    elif "reserva" in low or "preventa" in low or "a la venta el" in low:
        st = "preorder"
    elif "en stock" in low or "disponible" in low:
        st = "in_stock"
    else:
        st = "other"
    return s, st


def seller_rating(s: Optional[str]) -> tuple[Optional[float], Optional[int], Optional[int]]:
    """'... es 4.5 de 5 estrellas (235 calificaciones) 93 % positivas ...' -> (4.5, 235, 93)."""
    s = _clean(s) or ""
    r = re.search(r"es\s+(\d(?:[.,]\d)?)\s+de\s+5", s)
    n = re.search(r"\((\d[\d.]*)\s+calificaciones?\)", s)
    p = re.search(r"(\d{1,3})\s*%\s*positivas", s)
    return (float(r.group(1).replace(",", ".")) if r else None,
            int(n.group(1).replace(".", "")) if n else None,
            int(p.group(1)) if p else None)


def detail(details: dict | None, *keys: str) -> Optional[str]:
    """First non-empty detail whose label contains one of `keys` (case-insensitive)."""
    for k in keys:
        for label, v in (details or {}).items():
            if k.lower() in label.lower() and _clean(v):
                return _clean(v)
    return None


def parse_page(raw: dict) -> dict:
    """Typed observation fields from extract.js output. Unknown stays None (never guessed)."""
    avail_text, avail_status = availability(raw.get("availability"))
    n_offers, offers_from, offers_label = other_offers(raw.get("other_offers"))
    ranks = sales_ranks(raw.get("sales_rank_text"))
    det = raw.get("details") or {}
    seller = _clean(raw.get("buybox_seller"))
    if seller:
        seller = re.sub(r"^(Vendido por|Vendedor)\s*", "", seller, flags=re.I) or None
    ships = _clean(raw.get("buybox_ships_from"))
    if ships:
        ships = re.sub(r"^(Envío desde|Enviado desde|Envía)\s*", "", ships, flags=re.I) or None
    seller_id = raw.get("buybox_seller_id") or None
    buybox = bool(raw.get("has_add_to_cart")) and not raw.get("see_all_buying_options")
    sold_by_amazon = (seller_id == AMAZON_SELLER_ID) or (seller or "").strip().lower() in ("amazon", "amazon.es")
    bullets = [b for b in (raw.get("bullets") or []) if _clean(b)]
    return {
        "title": _clean(raw.get("title")),
        "price": price(raw.get("price")) if buybox or raw.get("price") else None,
        "list_price": price(raw.get("list_price")),
        "list_price_type": ("recommended" if "recomendado" in (raw.get("list_price_label") or "").lower()
                            else "previous" if raw.get("list_price") else None),
        "unit_price": _clean(raw.get("unit_price")),
        "availability": avail_text,
        "availability_status": avail_status,
        "has_buybox": buybox,
        "buybox_seller": seller if buybox else None,
        "buybox_seller_id": seller_id if buybox else None,
        "buybox_ships_from": (ships or ("Amazon" if sold_by_amazon else None)) if buybox else None,
        "sold_by_amazon": sold_by_amazon if buybox else None,
        "other_offers_count": n_offers,
        "other_offers_from": offers_from,
        "other_offers_label": offers_label,
        "coupon": _clean(raw.get("coupon")),
        "promotion": _clean(raw.get("promotions")),
        "deal_badge": _clean(raw.get("deal_badge")),
        "amazons_choice": bool(raw.get("amazons_choice")),
        "best_seller_badge": _clean(raw.get("best_seller_badge")),
        "bought_last_month": count(raw.get("bought_last_month")),
        "rating": rating(raw.get("rating")),
        "rating_count": count(raw.get("rating_count")),
        "rating_histogram": histogram(raw.get("histogram")),
        "review_summary": _clean(raw.get("review_summary")),
        "bullet_count": len(bullets),
        "bullets": bullets,
        "description_chars": len(_clean(raw.get("description")) or ""),
        "has_aplus": bool(raw.get("has_aplus")),
        "has_brand_story": bool(raw.get("has_brand_story")),
        "image_count": raw.get("image_count"),
        "video_count": raw.get("video_count"),
        "has_video": bool(raw.get("has_video")),
        "has_variations": bool(raw.get("has_variations")),
        "main_image": raw.get("main_image"),
        "brand": detail(det, "Marca"),
        "model_number": detail(det, "Número de modelo", "Nombre del modelo", "Número de pieza"),
        "first_available": detail(det, "Producto en Amazon.es desde", "disponible por primera vez"),
        "sales_rank": ranks[0]["rank"] if ranks else None,
        "sales_rank_category": ranks[0]["category"] if ranks else None,
        "sales_ranks": ranks or None,
        "breadcrumbs": raw.get("breadcrumbs") or None,
        "delivery_location": _clean(raw.get("delivery_location")),
    }


def parse_offers(raw: dict | None, page: dict | None = None) -> list[dict]:
    """Offers listed in the 'Otros vendedores' panel. The pinned offer is the featured (Buy Box) one."""
    out = []
    for o in (raw or {}).get("offers") or []:
        r, n, pos = seller_rating(o.get("seller_rating"))
        sid = o.get("seller_id")
        seller = _clean(o.get("seller"))
        if o.get("pinned") and not sid and page and page.get("buybox_seller_id"):
            sid = page["buybox_seller_id"]
        if not sid and (seller or "").lower() == "amazon":
            sid = AMAZON_SELLER_ID
        out.append({
            "position": o.get("position"), "is_buybox": bool(o.get("pinned")),
            "seller": seller, "seller_id": sid, "price": price(o.get("price")),
            "condition": _clean(o.get("condition")), "ships_from": _clean(o.get("ships_from")),
            "fba": bool(o.get("fba")), "seller_rating": r, "seller_ratings_count": n, "seller_positive_pct": pos,
            "delivery": _clean(o.get("delivery")),
        })
    return out


def parse_reviews(raw: dict) -> list[dict]:
    """Reviews shown on the product page (Amazon shows ~8-13; the full list needs a signed-in account)."""
    out = []
    for r in raw.get("reviews") or []:
        if not r.get("id"):
            continue
        d, country = review_date(r.get("date"))
        variant = _clean(re.sub(r"Compra verificada", "", r.get("variant") or ""))
        out.append({
            "review_id": r["id"], "rating": rating(r.get("rating")), "title": _clean(r.get("title")),
            "review_date": d, "country": country, "verified": bool(r.get("verified")),
            "helpful_votes": helpful_votes(r.get("helpful")), "variant": variant,
            "body": _clean(r.get("body")), "translated": bool(r.get("translated")),
        })
    return out
