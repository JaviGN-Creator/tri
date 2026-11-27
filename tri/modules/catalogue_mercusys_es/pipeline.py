"""Mercusys Spain catalogue + Where to Buy (mercusys.com/es).

Reuses the TP-Link pipeline (persistence, dedup, history, error log); only navigation and page
parsing differ. On mercusys.com the "Comprar ahora" popup is only published on listing pages, so
listing cards are the WTB source; detail pages are read for the canonical URL and hardware version.
"""
from __future__ import annotations

import logging

from tri.modules.catalogue_mercusys_es.parsers import parse_detail, parse_listing, parse_navigation
from tri.modules.catalogue_tplink_es.pipeline import CataloguePipeline

log = logging.getLogger(__name__)

HOME = "https://www.mercusys.com/es/"
# Mercusys category slug -> TRI section. Everything else is networking ("Redes").
SECTION_MAP = {"smart-camera": "Smart Home"}


class MercusysPipeline(CataloguePipeline):
    SOURCE = "mercusys_es"
    MODULE = "catalogue_mercusys_es"

    @staticmethod
    def derive_brand(model, title):
        return "Mercusys", "source_site_mercusys"

    def discover(self) -> None:
        res = self.http.get(HOME)
        if not res.ok:
            self.error("nav", f"Home page not available: {res.error or res.status}", HOME)
            raise RuntimeError("Cannot read navigation")
        self.nav = parse_navigation(res.text, SECTION_MAP, "Redes")
        if not self.nav:
            self.error("nav", "No product categories found in the Productos menu", HOME)
        log.info("Mercusys navigation: %d links", len(self.nav))

    def _crawl_listing(self, url: str) -> list:
        items, seen, todo = [], set(), [1]
        while todo:
            page = todo.pop(0)
            if page in seen or page > 50:
                continue
            seen.add(page)
            purl = url if page == 1 else f"{url}{'&' if '?' in url else '?'}page={page}"
            res = self.http.get(purl)
            if not res.ok:
                self.error("listing", f"Listing page failed: {res.error or res.status}", purl)
                self._checkpoint("listing", purl, "failed")
                continue
            prods, pages = parse_listing(res.text, purl)
            self.listing_pages_done += 1
            self._checkpoint("listing", purl, "done")
            if not prods:
                self.error("listing", "Listing page has no products", purl, severity="warning")
            items.extend(prods)
            todo.extend(p for p in pages if p not in seen)
        return items

    def crawl_details(self) -> None:
        for p in self.products.values():
            for v in p.variants.values():
                if not v.url:
                    continue
                res = self.http.get(v.url)
                if not res.ok:
                    # WTB comes from the listing, so the variant is still complete; record the failure.
                    self.error("detail", f"Detail page failed: {res.error or res.status}", v.url, p.model, "warning")
                    v.detail_ok = True
                    continue
                d = parse_detail(res.text, v.url)
                if res.final_url and res.final_url != v.url:
                    v.url = res.final_url
                v.hardware_version = v.hardware_version or d["version"]
                if p.detail_title is None:
                    p.detail_title = None  # listing title is the product name on mercusys.com
                if d["eol_hint"]:
                    p.eol_hint = d["eol_hint"]
                if d["wtb"]:
                    v.detail_wtb = d["wtb"]
                v.detail_ok = True
                self._checkpoint("detail", v.url, "done")
                if not v.listing_wtb and not d["wtb"]:
                    self.error("wtb", "No retailer links published on the official site", v.url, p.model, "info")
            self.db.commit()
