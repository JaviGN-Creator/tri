"""Parsers for retailer product pages. Pure functions over HTML / JSON text, covered by tests.

Every parser returns a ``PageData`` with only what the page actually shows. Anything the page does not
show stays ``None`` (never 0 or a guess). A review count of 0 is only recorded when the page itself shows
that the product has no reviews.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

from bs4 import BeautifulSoup

SPEC_HEADINGS = re.compile(
    r"^\s*(especificaciones(\s+t[ée]cnicas)?|caracter[íi]sticas(\s+t[ée]cnicas)?|ficha\s+t[ée]cnica|"
    r"detalles\s+del\s+producto|datos\s+t[ée]cnicos)\s*:?\s*$", re.I)

AVAILABILITY = {
    "instock": "in_stock", "onlineonly": "in_stock", "limitedavailability": "in_stock", "instoreonly": "in_stock",
    "outofstock": "out_of_stock", "soldout": "out_of_stock", "discontinued": "out_of_stock",
    "preorder": "preorder", "presale": "preorder", "backorder": "preorder",
}


@dataclass
class PageData:
    method: str
    currency: Optional[str] = None
    price: Optional[float] = None
    regular_price: Optional[float] = None
    recommended_price: Optional[float] = None
    availability: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    title: Optional[str] = None
    image_count: Optional[int] = None
    description_chars: Optional[int] = None
    bullet_count: Optional[int] = None
    has_specs: Optional[bool] = None
    has_video: Optional[bool] = None
    gtin: Optional[str] = None
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def found_anything(self) -> bool:
        return any(v is not None for k, v in self.as_dict().items() if k not in ("method", "extra"))

    @property
    def complete(self) -> bool:
        """Price, availability, reviews and the basic content signals were all read."""
        return all(v is not None for v in (self.price, self.availability, self.review_count, self.title,
                                           self.image_count, self.description_chars))


# ---------------------------------------------------------------- helpers

def parse_euro(text: Optional[str]) -> Optional[float]:
    """'€1.299,99' / '59,89 €' / '549.99' -> float. None when there is no number."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    m = re.search(r"\d[\d.,\s]*", str(text).replace("\xa0", " "))
    if not m:
        return None
    s = m.group(0).strip().replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") == 1 and len(s.split(".")[1]) == 3:   # "1.299" thousands separator
        s = s.replace(".", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _availability(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        return "in_stock" if value else "out_of_stock"
    key = re.sub(r"[^a-z]", "", str(value).rsplit("/", 1)[-1].lower())
    return AVAILABILITY.get(key, "unknown")


def _text_len(html_or_text: Optional[str]) -> int:
    if not html_or_text:
        return 0
    return len(BeautifulSoup(html_or_text, "lxml").get_text(" ", strip=True))


def jsonld_products(html: str) -> list[dict]:
    """schema.org Product objects from the page's JSON-LD blocks (including @graph)."""
    out = []
    for m in re.finditer(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", html, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop(0)
            if isinstance(d, list):
                stack.extend(d)
                continue
            if not isinstance(d, dict):
                continue
            if "@graph" in d:
                stack.extend(d["@graph"] if isinstance(d["@graph"], list) else [d["@graph"]])
            t = d.get("@type")
            if t == "Product" or (isinstance(t, list) and "Product" in t):
                out.append(d)
    return out


def _first_offer(product: dict) -> dict:
    offers = product.get("offers")
    if isinstance(offers, list):
        return offers[0] if offers else {}
    if isinstance(offers, dict):
        if offers.get("@type") == "AggregateOffer" and isinstance(offers.get("offers"), list) and offers["offers"]:
            return {**offers, **offers["offers"][0]}
        return offers
    return {}


def _images(value) -> int:
    if not value:
        return 0
    return len(value) if isinstance(value, list) else 1


def apply_jsonld(data: PageData, product: dict) -> PageData:
    """Fill the fields a schema.org Product exposes, without overwriting values already read."""
    offer = _first_offer(product)
    price = offer.get("price", offer.get("lowPrice"))
    if data.price is None:
        data.price = parse_euro(price)
    data.currency = data.currency or offer.get("priceCurrency")
    data.availability = data.availability or _availability(offer.get("availability"))
    agg = product.get("aggregateRating") or {}
    if data.rating is None and agg.get("ratingValue") not in (None, ""):
        data.rating = float(str(agg["ratingValue"]).replace(",", "."))
    if data.review_count is None:
        n = agg.get("reviewCount", agg.get("ratingCount"))
        if n not in (None, ""):
            data.review_count = int(float(n))
    data.title = data.title or product.get("name")
    if data.image_count is None and product.get("image"):
        data.image_count = _images(product.get("image"))
    if data.description_chars is None and product.get("description"):
        data.description_chars = _text_len(product.get("description"))
    data.gtin = data.gtin or product.get("gtin13") or product.get("gtin") or product.get("gtin14") or product.get("ean")
    return data


# ---------------------------------------------------------------- generic (any retailer with JSON-LD)

def parse_jsonld_page(html: str) -> PageData:
    data = PageData(method="schema_org_jsonld")
    products = jsonld_products(html)
    if products:
        apply_jsonld(data, products[0])
    soup = BeautifulSoup(html, "lxml")
    if data.title is None and soup.find("h1"):
        data.title = soup.find("h1").get_text(" ", strip=True)
    if data.has_specs is None:
        data.has_specs = _has_spec_heading(soup)
    return data


def _has_spec_heading(soup) -> bool:
    for el in soup.find_all(["h2", "h3", "h4", "summary", "button", "span", "div", "a"]):
        txt = el.get_text(" ", strip=True)
        if txt and len(txt) < 40 and SPEC_HEADINGS.match(txt):
            return True
    return False


# ---------------------------------------------------------------- Tienda Oficial Tapo (Shopify)

def parse_tapo_store(html: str, product_js: Optional[str] = None) -> PageData:
    """es.store.tapo.com product page (+ the Shopify ``<handle>.js`` product JSON, when available).

    - Price: sale price, struck-through regular price and the "PVPR" (recommended retail price) label.
    - Reviews: Judge.me widget server-rendered in the page (``data-average-rating`` / ``data-number-of-reviews``).
    - Content: product images and video from the product JSON; description and specs from the page.
    """
    data = PageData(method="shopify_tapo")
    soup = BeautifulSoup(html, "lxml")
    info = soup.select_one(".product-info") or soup

    price_list = info.select_one("price-list")
    if price_list:
        sale = price_list.select_one("sale-price")
        if sale:
            data.price = parse_euro(sale.get_text(" ", strip=True).replace("Precio en oferta", ""))
        cmp_ = price_list.select_one("compare-at-price")
        if cmp_:
            data.regular_price = parse_euro(cmp_.get_text(" ", strip=True).replace("Precio normal", ""))
    rrp = info.select_one(".price-rrp")
    if rrp:
        data.recommended_price = parse_euro(rrp.get_text(" ", strip=True))

    # Judge.me: the review widget carries the totals; a widget without them means "no reviews yet".
    widget = soup.select_one(".jdgm-rev-widg[data-number-of-reviews]") or soup.select_one(".jdgm-prev-badge[data-number-of-reviews]")
    if widget:
        data.review_count = int(widget["data-number-of-reviews"])
        avg = float(widget.get("data-average-rating") or 0)
        data.rating = avg if data.review_count else None
        data.extra["reviews_source"] = "judge.me"
    elif soup.select_one("#judgeme_product_reviews, .jdgm-review-widget"):
        data.review_count = 0
        data.extra["reviews_source"] = "judge.me (widget sin reseñas)"

    js = None
    if product_js:
        try:
            js = json.loads(product_js)
        except ValueError:
            js = None
    if js:
        v = (js.get("variants") or [{}])[0]
        if data.price is None and v.get("price") is not None:
            data.price = v["price"] / 100
        if data.regular_price is None and v.get("compare_at_price"):
            data.regular_price = v["compare_at_price"] / 100
        data.availability = "in_stock" if (v.get("available", js.get("available"))) else "out_of_stock"
        media = js.get("media") or []
        data.image_count = sum(1 for m in media if m.get("media_type") == "image") if media else len(js.get("images") or [])
        data.has_video = any(m.get("media_type") in ("video", "external_video") for m in media)
        data.title = js.get("title")
        data.gtin = v.get("barcode") or None
        data.extra["sku"] = v.get("sku")
        if js.get("tags"):
            data.extra["tags"] = js["tags"]

    # Description: the "Descripción" accordion of the page (the product JSON keeps only a short summary).
    desc = None
    for det in soup.select("details.product-info__accordion, details.accordion"):
        head = det.find("summary")
        if head and head.get_text(" ", strip=True).lower().startswith("descripci"):
            body = det.get_text(" ", strip=True)
            desc = len(body) - len(head.get_text(" ", strip=True))
            data.bullet_count = sum(1 for line in det.get_text("\n", strip=True).split("\n") if line.startswith("•"))
            break
    if desc is None and js:
        desc = _text_len(js.get("description"))
    data.description_chars = desc

    # Specs: the page embeds the official TP-Link product page ("Detalles") or shows a specs block.
    embeds = [f.get("src", "") for f in soup.find_all("iframe")]
    data.has_specs = any("tp-link.com/productpages" in s for s in embeds) or _has_spec_heading(soup)
    if any("tp-link.com/productpages" in s for s in embeds):
        data.extra["official_details_embedded"] = True

    for p in jsonld_products(html):      # fills anything still missing (currency, availability, gtin)
        apply_jsonld(data, p)
        break
    if data.regular_price is not None and data.price is not None and data.regular_price <= data.price:
        data.regular_price = None
    return data


# ---------------------------------------------------------------- Alcampo (compraonline.alcampo.es)

def parse_alcampo(html: str) -> PageData:
    data = PageData(method="alcampo")
    soup = BeautifulSoup(html, "lxml")
    products = jsonld_products(html)
    if products:
        apply_jsonld(data, products[0])
    h1 = soup.find("h1")
    if h1:
        data.title = h1.get_text(" ", strip=True)
    badge = soup.select_one('[data-test="rating-badge"]')
    if badge:
        label = badge.find_parent().get_text(" ", strip=True) if badge.find_parent() else ""
        m = re.search(r"Puntuaci[oó]n,\s*([\d.,]+)\s*de\s*5\s*de\s*(\d+)\s*opini", soup.get_text(" ", strip=True))
        if m:
            data.review_count = int(m.group(2))
            data.rating = float(m.group(1).replace(",", ".")) if data.review_count else None
        else:
            m = re.search(r"\(\s*(\d+)\s*\)", label)
            if m:
                data.review_count = int(m.group(1))
    slides = soup.select('[data-test="product-image-slide"]')
    if slides:
        data.image_count = len(slides)
    page_text = soup.get_text("\n", strip=True)
    data.has_specs = bool(re.search(r"\n(Marca|Características|Especificaciones)\n", page_text)) or _has_spec_heading(soup)
    old = soup.select_one('[data-test="price-container"] del, [data-test*="was-price"], [data-test*="original-price"]')
    if old:
        data.regular_price = parse_euro(old.get_text(" ", strip=True))
    promo = soup.select_one('[data-test*="promotion-label"], [data-test*="offer-label"]')
    if promo:
        data.extra["promo_label"] = promo.get_text(" ", strip=True)
    data.has_video = bool(soup.select('[data-test="product-image-slider"] video'))
    return data


PARSERS = {
    "shopify_tapo": parse_tapo_store,
    "alcampo": parse_alcampo,
    "schema_org_jsonld": parse_jsonld_page,
}
