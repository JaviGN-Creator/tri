"""HTML parsers for mercusys.com/es. Same output structures as the TP-Link parsers."""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from tri.modules.catalogue_tplink_es.parsers import (EOL_MARKERS, ListingProduct, ListingVariant, NavLink,
                                                     WtbLink, _txt, abs_url)

BASE = "https://www.mercusys.com"


def parse_navigation(html: str, section_map: dict[str, str], default_section: str) -> list[NavLink]:
    """Mercusys has a single "Productos" menu: each category is mapped to a TRI section."""
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for col in soup.select(".products-nav .nav-sub-prodcate .nav-sub-col"):
        t = col.select_one(".nav-sub-title a[href]")
        if not t:
            continue
        cat = _txt(t)
        sec = section_map.get(urlsplit(t["href"]).path.rstrip("/").split("/")[-1], default_section)
        entries = [(None, t["href"])] + [(_txt(a), a["href"]) for a in col.select(".nav-sub-child-cate a[href]")]
        for sub, href in entries:
            url = abs_url(href, BASE)
            key = (cat, sub, url)
            if key in seen:
                continue
            seen.add(key)
            out.append(NavLink(section=sec, category=cat, subcategory=sub, url=url,
                               is_filter="filterby=" in url,
                               is_listing=urlsplit(url).path.startswith("/es/product/")))
    return out


def _wtb(scope) -> list[WtbLink]:
    if scope is None:
        return []
    out = []
    for a in scope.select("a[href]"):
        href = a["href"].strip()
        if not href or href.startswith("javascript"):
            continue
        img = a.select_one(".brand-img")
        icon = None
        if img and img.get("style"):
            m = re.search(r"url\('?([^')]+)'?\)", img["style"])
            icon = m.group(1) if m else None
        out.append(WtbLink(url=href, icon_url=icon, icon_alt=a.get("aria-label")))
    return out


def _img(scope) -> Optional[str]:
    img = scope.select_one(".product-image img")
    return (img.get("data-src") or img.get("src")) if img else None


def _version_from_url(url: Optional[str]) -> Optional[str]:
    m = re.search(r"/(v\d+(?:\.\d+)?)/", url or "", re.I)
    return m.group(1).upper() if m else None


def parse_listing(html: str, page_url: str) -> tuple[list[ListingProduct], list[int]]:
    soup = BeautifulSoup(html, "lxml")
    products = []
    for li in soup.select("li.product-item"):
        link = li.select_one("a.product-link")
        url = abs_url(link["href"], BASE) if link and link.get("href") else None
        variants = []
        packs = li.select("li.product-pack-item")
        for p in packs:
            pl = p.select_one("a.product-link")
            purl = abs_url(pl["href"], BASE) if pl and pl.get("href") else None
            variants.append(ListingVariant(
                source_variant_id=p.get("data-id"), hardware_version=_version_from_url(purl),
                pack_label=_txt(p.select_one(".product-pack-tag")), url=purl, image_url=_img(p),
                wtb=_wtb(p.select_one(".buy-now-dialog-content"))))
        if not packs:
            dlg = next((d for d in li.select(".buy-now-dialog-content")
                        if d.find_parent("li", class_="product-pack-item") is None), None)
            variants.append(ListingVariant(
                source_variant_id=li.get("data-id"), hardware_version=_version_from_url(url), pack_label=None,
                url=url, image_url=_img(li), wtb=_wtb(dlg)))
        tags = [t for t in (_txt(e) for e in li.select(".product-tag")
                            if e.find_parent("li", class_="product-pack-item") is None) if t]
        products.append(ListingProduct(
            source_id=li.get("data-id"), hardware_version=None,
            model=_txt(li.select_one(".product-model")), title=_txt(li.select_one(".product-title")),
            url=url, image_url=_img(li), tags=tags, variants=variants,
            raw_text=(li.get_text(" ", strip=True) or "")[:2000]))
    pages = sorted({int(a["data-index"]) for a in soup.select("[class*=pagination] a[data-index]")
                    if a.get("data-index", "").isdigit()})
    return products, pages


def parse_detail(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    h1 = _txt(soup.find("h1"))
    m = re.search(r"\[(V[\d.]+)\]", h1 or "")
    tags = [t for t in (_txt(e) for e in soup.select(".product-tag, [class*=product-info] [class*=tag]")) if t]
    eol = next((t for t in tags if any(k in t.lower() for k in EOL_MARKERS)), None)
    return {"h1": h1, "version": m.group(1) if m else None, "model": _txt(soup.select_one(".product-name")),
            "eol_hint": eol, "wtb": _wtb(soup.select_one(".buy-now-dialog-content"))}
