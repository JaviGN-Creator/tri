"""Pure HTML parsers for tp-link.com/es. No network access here, so they are unit-testable."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

BASE = "https://www.tp-link.com"
LISTING_PREFIXES = ("/es/home-networking/", "/es/smart-home/")
EOL_MARKERS = ("descatalogado", "fin de vida", "end of life", "discontinued", "producto eol")


def abs_url(href: str, base: str = BASE) -> str:
    """Absolute, properly percent-encoded URL (official pack URLs contain spaces and parentheses)."""
    u = urljoin(base, href.strip())
    p = urlsplit(u)
    path = quote(p.path, safe="/()%-._~!$&'*+,;=:@")
    return urlunsplit((p.scheme, p.netloc, path, p.query, ""))


def _txt(el: Optional[Tag]) -> Optional[str]:
    if el is None:
        return None
    t = el.get_text(" ", strip=True)
    return t or None


# --------------------------------------------------------------------------- navigation
@dataclass
class NavLink:
    section: str
    category: str
    subcategory: Optional[str]
    url: str
    is_filter: bool
    is_listing: bool


def parse_navigation(html: str, sections: dict[str, str]) -> list[NavLink]:
    """Return every category / subcategory link under the in-scope nav sections."""
    soup = BeautifulSoup(html, "lxml")
    out: list[NavLink] = []
    seen = set()
    for li in soup.select("li.tp-soho-nav-li"):
        sec = sections.get(li.get("data-id"))
        if not sec:
            continue
        for item in li.select(".tp-soho-sub-item"):
            title_a = item.select_one(".tp-soho-sub-item-title a")
            if not title_a or not title_a.get("href"):
                continue
            cat = _txt(title_a)
            entries = [(None, title_a["href"])]
            entries += [(_txt(a), a["href"]) for a in item.select("ul li a") if a.get("href")]
            for sub, href in entries:
                url = abs_url(href)
                path = urlsplit(url).path
                key = (sec, cat, sub, url)
                if key in seen:
                    continue
                seen.add(key)
                out.append(NavLink(
                    section=sec, category=cat, subcategory=sub, url=url,
                    is_filter="filterby=" in url,
                    is_listing=urlsplit(url).netloc == "www.tp-link.com" and path.startswith(LISTING_PREFIXES),
                ))
    return out


# --------------------------------------------------------------------------- where to buy
@dataclass
class WtbLink:
    url: str
    icon_url: Optional[str]
    icon_alt: Optional[str]


def parse_wtb_dialog(dialog: Optional[Tag]) -> list[WtbLink]:
    if dialog is None:
        return []
    links = []
    for a in dialog.select("a[href]"):
        href = a["href"].strip()
        if not href or href.startswith("javascript"):
            continue
        img = a.find("img")
        links.append(WtbLink(url=href, icon_url=img.get("src") if img else None,
                             icon_alt=img.get("alt") if img else None))
    return links


# --------------------------------------------------------------------------- listing pages
@dataclass
class ListingVariant:
    source_variant_id: Optional[str]
    hardware_version: Optional[str]
    pack_label: Optional[str]
    url: Optional[str]
    image_url: Optional[str]
    wtb: list[WtbLink] = field(default_factory=list)


@dataclass
class ListingProduct:
    source_id: Optional[str]
    hardware_version: Optional[str]
    model: Optional[str]
    title: Optional[str]
    url: Optional[str]
    image_url: Optional[str]
    tags: list[str]
    variants: list[ListingVariant]
    raw_text: str = ""


def _img(scope: Tag) -> Optional[str]:
    img = scope.select_one(".tp-product-image img")
    if not img:
        return None
    return img.get("data-src") or img.get("src")


def parse_listing(html: str, page_url: str) -> tuple[list[ListingProduct], list[int]]:
    """Products on one listing page and the page numbers advertised by the pagination."""
    soup = BeautifulSoup(html, "lxml")
    products = []
    for li in soup.select("li.tp-product-item"):
        link = li.select_one("a.tp-product-link")
        tags = []
        for t in li.select(".tp-product-tag"):
            if t.find_parent("li", class_="tp-product-pack-item") is None and _txt(t):
                tags.append(_txt(t))
        packs = li.select("li.tp-product-pack-item")
        variants = []
        if packs:
            for p in packs:
                pl = p.select_one("a.tp-product-link")
                variants.append(ListingVariant(
                    source_variant_id=p.get("data-id"), hardware_version=p.get("data-version"),
                    pack_label=_txt(p.select_one(".tp-product-pack-tag")),
                    url=abs_url(pl["href"], page_url) if pl and pl.get("href") else None,
                    image_url=_img(p), wtb=parse_wtb_dialog(p.select_one(".buy-now-dialog-tpl")),
                ))
        else:
            outer = None
            for d in li.select(".buy-now-dialog-tpl"):
                if d.find_parent("li", class_="tp-product-pack-item") is None:
                    outer = d
                    break
            variants.append(ListingVariant(
                source_variant_id=li.get("data-id"), hardware_version=li.get("data-version"),
                pack_label=None, url=abs_url(link["href"], page_url) if link and link.get("href") else None,
                image_url=_img(li), wtb=parse_wtb_dialog(outer),
            ))
        products.append(ListingProduct(
            source_id=li.get("data-id"), hardware_version=li.get("data-version"),
            model=_txt(li.select_one(".tp-product-model")),
            title=_txt(li.select_one(".tp-product-title")),
            url=abs_url(link["href"], page_url) if link and link.get("href") else None,
            image_url=_img(li), tags=tags, variants=variants,
            raw_text=(li.get_text(" ", strip=True) or "")[:2000],
        ))
    pages = sorted({int(a["data-index"]) for a in soup.select(".tp-product-pagination a[data-index]")
                    if a.get("data-index", "").isdigit()})
    return products, pages


# --------------------------------------------------------------------------- detail pages
@dataclass
class DetailPage:
    url: str
    model: Optional[str]
    title: Optional[str]
    image_url: Optional[str]
    breadcrumb: list[str]
    packs: list[tuple[str, str, bool]]          # (label, url, active)
    wtb: list[WtbLink]
    eol_hint: Optional[str]
    has_wtb_button: bool
    current_version: Optional[str] = None
    versions: list = field(default_factory=list)   # (label, url)
    product_tags: list = field(default_factory=list)


def version_matches(label: Optional[str], version: Optional[str]) -> bool:
    """'Deco BE65 (EU) V2' matches listing data-version '(EU) V2'."""
    if not label or not version:
        return False
    norm = lambda x: re.sub(r"\s+", " ", x.strip().lower())
    return norm(label).endswith(" " + norm(version)) or norm(label) == norm(version)


def parse_detail(html: str, url: str) -> DetailPage:
    soup = BeautifulSoup(html, "lxml")
    og = soup.find("meta", property="og:image")
    crumbs = []
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(sc.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(d, dict) and d.get("@type") == "BreadcrumbList":
            crumbs = [e.get("name") for e in d.get("itemListElement", [])]
    packs = []
    for li in soup.select("li.product-pack-item"):
        a = li.select_one("a.product-pack-item-link")
        if a and a.get("href"):
            packs.append((_txt(li.select_one(".pack")) or _txt(a), abs_url(a["href"], url),
                          "active" in li.get("class", [])))
    body_text = soup.get_text(" ", strip=True).lower()
    sel = soup.select_one("label.model-select")
    current = _txt(sel.select_one("p span")) if sel else None
    versions = [(_txt(a), abs_url(a["href"], url)) for a in sel.select("ul li a[href]")] if sel else []
    tags = [t for t in (_txt(e) for e in soup.select(".product-tag")) if t]
    eol = next((t for t in tags if any(m in t.lower() for m in EOL_MARKERS)), None)
    dialog = soup.select_one(".buy-now-dialog-tpl")
    return DetailPage(
        url=url,
        model=_txt(soup.select_one(".product-name")),
        title=_txt(soup.find("h1")),
        image_url=og.get("content") if og else None,
        breadcrumb=crumbs,
        packs=packs,
        wtb=parse_wtb_dialog(dialog),
        eol_hint=eol,
        has_wtb_button=bool(re.search(r"d[oó]nde comprar", body_text)),
        current_version=current, versions=versions, product_tags=tags,
    )
