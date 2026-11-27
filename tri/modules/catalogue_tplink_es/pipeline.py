"""TP-Link Spain catalogue + Where to Buy extraction pipeline.

Stages: navigation -> listing pages (all pages) -> product/variant detail pages -> database upsert.
Every failure is written to `extraction_errors`; nothing is skipped silently.
"""
from __future__ import annotations

import logging
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import unquote, urlsplit

from sqlalchemy import select

from tri.config import IN_SCOPE_BRANDS, tplink_es
from tri.core.http import PoliteClient
from tri.core.retailers import (classify_link, clean_url, extract_asin, extract_retailer_product_id,
                                identify_retailer)
from tri.db.models import (Brand, Category, ExtractionError, PageCheckpoint, Product, ProductCategory,
                           ProductVariant, Retailer, RetailerListing, ScrapingRun, UrlHistory, utcnow)
from tri.db.session import get_session, init_db
from tri.modules.catalogue_tplink_es.parsers import (NavLink, WtbLink, parse_detail, parse_listing,
                                                     parse_navigation, version_matches)

log = logging.getLogger(__name__)
MODULE = "catalogue_tplink_es"


# --------------------------------------------------------------------------- in-memory model
@dataclass
class Membership:
    section: str
    category: str
    subcategory: Optional[str]
    url: str
    is_filter: bool


@dataclass
class VariantRec:
    key: str
    source_variant_id: Optional[str]
    hardware_version: Optional[str]
    pack_label: Optional[str]
    url: Optional[str]
    image_url: Optional[str]
    listing_wtb: list[WtbLink] = field(default_factory=list)
    detail_wtb: Optional[list[WtbLink]] = None
    detail_ok: bool = False
    detail_error: Optional[str] = None


@dataclass
class ProductRec:
    key: str
    model: Optional[str]
    title: Optional[str]
    url: str
    image_url: Optional[str]
    tags: list[str]
    memberships: list[Membership] = field(default_factory=list)
    variants: "OrderedDict[str, VariantRec]" = field(default_factory=OrderedDict)
    detail_title: Optional[str] = None
    detail_model: Optional[str] = None
    detail_image: Optional[str] = None
    eol_hint: Optional[str] = None


# Links added by hand or found by web search are not on the official site: a scrape never removes them.
NOT_FROM_SITE = ("manual", "search")

_VERSION_SEGMENT = re.compile(r"/v\d+[^/]*/?$", re.I)


def product_key(url: str) -> str:
    """Product identity = official URL path without a trailing hardware-version segment, so that
    /tl-sg105/ and /tl-sg105/v6/ (both linked from listings) are the same product."""
    path = unquote(urlsplit(url).path).lower()
    path = _VERSION_SEGMENT.sub("/", path)
    return path if path.endswith("/") else path + "/"


def pack_size(label: Optional[str]) -> Optional[int]:
    if not label:
        return None
    m = re.search(r"(\d+)", label)
    return int(m.group(1)) if m else None


def derive_brand(model: str, title: str | None) -> tuple[str, str]:
    text = f"{model} {title or ''}".lower()
    if model.lower().startswith("tapo") or " tapo " in f" {text} ":
        return "Tapo", "model_or_title_contains_tapo"
    if "(kasa)" in text or text.startswith("kasa "):
        return "Kasa", "title_contains_kasa"
    if "mercusys" in text:
        return "Mercusys", "model_or_title_contains_mercusys"
    return "TP-Link", "default_tplink_site"


# --------------------------------------------------------------------------- pipeline
class CataloguePipeline:
    SOURCE = tplink_es.source_code
    MODULE = MODULE

    @staticmethod
    def derive_brand(model: str, title: str | None) -> tuple[str, str]:
        return derive_brand(model, title)

    def __init__(self, only_models: Optional[list[str]] = None, resume: bool = False,
                 skip_details: bool = False):
        init_db()
        self.db = get_session()
        self.http = PoliteClient()
        self.only = {m.lower() for m in only_models} if only_models else None
        self.skip_details = skip_details
        self.products: "OrderedDict[str, ProductRec]" = OrderedDict()
        self.nav: list[NavLink] = []
        self.listing_pages_done = 0
        self.run = self._start_run(resume)

    # ---- bookkeeping
    def _start_run(self, resume: bool) -> ScrapingRun:
        if resume:
            r = self.db.scalars(select(ScrapingRun).where(ScrapingRun.module == self.MODULE,
                                                          ScrapingRun.status == "running")
                                .order_by(ScrapingRun.id.desc())).first()
            if r:
                log.info("Resuming run %s", r.id)
                return r
        r = ScrapingRun(module=self.MODULE, params={"only": sorted(self.only) if self.only else None})
        self.db.add(r)
        self.db.commit()
        return r

    def error(self, stage: str, message: str, url: str | None = None, model: str | None = None,
              severity: str = "error") -> None:
        log.log(logging.ERROR if severity == "error" else logging.WARNING, "[%s] %s %s", stage, message, url or "")
        self.db.add(ExtractionError(run_id=self.run.id, stage=stage, severity=severity, url=url,
                                    product_model=model, message=message))

    def _checkpoint(self, stage: str, url: str, status: str) -> None:
        exists = self.db.scalars(select(PageCheckpoint).where(
            PageCheckpoint.run_id == self.run.id, PageCheckpoint.url == url, PageCheckpoint.stage == stage)).first()
        if exists:
            exists.status, exists.done_at = status, utcnow()
        else:
            self.db.add(PageCheckpoint(run_id=self.run.id, stage=stage, url=url, status=status))

    # ---- stage 1: navigation
    def discover(self) -> None:
        home = tplink_es.base_url + tplink_es.locale_path
        res = self.http.get(home)
        if not res.ok:
            self.error("nav", f"Home page not available: {res.error or res.status}", home)
            raise RuntimeError("Cannot read navigation")
        self.nav = parse_navigation(res.text, tplink_es.sections)
        found = {n.section for n in self.nav}
        for sec in tplink_es.sections.values():
            if sec not in found:
                self.error("nav", f"Section '{sec}' not found in navigation menu", home)
        for n in self.nav:
            if not n.is_listing:
                self.error("nav", f"Menu link is not a product listing; skipped ({n.category} > {n.subcategory})",
                           n.url, severity="info")
        log.info("Navigation: %d links", len(self.nav))

    # ---- stage 2: listings
    def crawl_listings(self) -> None:
        pages_cache: dict[str, list] = {}
        for n in [n for n in self.nav if n.is_listing]:
            if n.url not in pages_cache:
                pages_cache[n.url] = self._crawl_listing(n.url)
            for lp in pages_cache[n.url]:
                self._add_listing_product(lp, n)
        self.db.commit()
        log.info("Listings: %d pages, %d unique products", self.listing_pages_done, len(self.products))

    def _crawl_listing(self, url: str) -> list:
        items, seen_pages, todo, page = [], set(), [1], None
        while todo:
            page = todo.pop(0)
            if page in seen_pages or page > tplink_es.max_pages_per_listing:
                continue
            seen_pages.add(page)
            sep = "&" if "?" in url else "?"
            purl = url if page == 1 else f"{url}{sep}page={page}"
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
            todo.extend(p for p in pages if p not in seen_pages)
        return items

    def _add_listing_product(self, lp, n: NavLink) -> None:
        if not lp.url or not lp.model:
            self.error("listing", f"Product card without URL or model: {lp.raw_text[:120]}", n.url)
            return
        key = product_key(lp.url)
        if self.only and lp.model.lower() not in self.only:
            return
        p = self.products.get(key)
        if p is None:
            p = ProductRec(key=key, model=lp.model, title=lp.title, url=lp.url, image_url=lp.image_url, tags=lp.tags)
            self.products[key] = p
        elif len(urlsplit(lp.url).path) < len(urlsplit(p.url).path):
            p.url = lp.url   # prefer the base product URL over a /vN/ one
        m = Membership(n.section, n.category, n.subcategory, n.url, n.is_filter)
        if m not in p.memberships:
            p.memberships.append(m)
        for v in lp.variants:
            vkey = v.source_variant_id or "default"
            if vkey not in p.variants:
                p.variants[vkey] = VariantRec(vkey, v.source_variant_id, v.hardware_version, v.pack_label,
                                              v.url or p.url, v.image_url, list(v.wtb))
            else:
                ex = p.variants[vkey]
                urls = {w.url for w in ex.listing_wtb}
                ex.listing_wtb += [w for w in v.wtb if w.url not in urls]

    # ---- stage 3: details
    def _resolve_variant_urls(self, p: ProductRec) -> None:
        """The base product URL shows a site-chosen default hardware version and pack, which may be a
        different (even discontinued) one than the card in the listing. Resolve each variant to the page
        of its own hardware version and pack, using the selectors on the official page."""
        res = self.http.get(p.url)
        if not res.ok:
            self.error("detail", f"Base product page failed: {res.error or res.status}", p.url, p.model)
            return
        base = parse_detail(res.text, p.url)
        pages: dict[Optional[str], object] = {}
        unlabeled: dict[Optional[str], int] = {}
        for v in p.variants.values():
            if not v.pack_label:
                unlabeled[v.hardware_version] = unlabeled.get(v.hardware_version, 0) + 1
        for v in p.variants.values():
            hv = v.hardware_version
            if hv not in pages:
                d = base
                if base.versions and not version_matches(base.current_version, hv):
                    vurl = next((u for lbl, u in base.versions if version_matches(lbl, hv)), None)
                    if vurl:
                        r2 = self.http.get(vurl)
                        d = parse_detail(r2.text, vurl) if r2.ok else None
                        if d is None:
                            self.error("detail", f"Version page failed: {r2.error or r2.status}", vurl, p.model)
                    else:
                        self.error("detail", f"Listed version '{hv}' not found in the version selector "
                                             f"(page shows '{base.current_version}')", p.url, p.model, "warning")
                pages[hv] = d
            d = pages[hv]
            if d is None:
                continue
            if v.pack_label:
                packmap = {label.lower(): url for label, url, _ in d.packs if label}
                url = packmap.get(v.pack_label.lower())
                if url:
                    v.url = url
                elif not d.packs:
                    v.url = d.url
                else:
                    self.error("detail", f"Pack '{v.pack_label}' has no own URL on the product page; "
                                         f"its WTB comes from the listing only", d.url, p.model, "warning")
                    v.url = None
            elif d.packs and unlabeled.get(hv, 0) > 1:
                # Several cards of the same product and version without a pack label (e.g. Tapo C510W):
                # which one is the single unit cannot be told from the page, so keep listing data only.
                self.error("detail", f"{unlabeled[hv]} listing cards of this product share version '{hv}' without "
                                     f"pack label; each keeps its own listing WTB (official id {v.source_variant_id})",
                           p.url, p.model, "warning")
                v.url = None
            elif d.packs:
                # Card without pack: the single unit is the pack entry without "(N-pack)" in its URL.
                single = [u for _, u, _ in d.packs if "-pack)" not in u.lower()]
                if len(single) == 1:
                    v.url = single[0]
                elif any(act and "-pack)" not in u.lower() for _, u, act in d.packs):
                    v.url = d.url
                else:
                    self.error("detail", "Single-unit variant not identifiable among the packs of the product "
                                         "page; its WTB comes from the listing only", d.url, p.model, "warning")
                    v.url = None
            else:
                v.url = d.url

    def crawl_details(self) -> None:
        total = sum(len(p.variants) for p in self.products.values())
        i = 0
        for p in self.products.values():
            if not self.skip_details:
                self._resolve_variant_urls(p)
            for v in p.variants.values():
                i += 1
                if self.skip_details or not v.url:
                    continue
                res = self.http.get(v.url)
                if i % 25 == 0:
                    log.info("Details %d/%d", i, total)
                if not res.ok:
                    v.detail_error = res.error or f"HTTP {res.status}"
                    self.error("detail", f"Detail page failed: {v.detail_error}", v.url, p.model)
                    self._checkpoint("detail", v.url, "failed")
                    continue
                d = parse_detail(res.text, v.url)
                self._checkpoint("detail", v.url, "done")
                if v.hardware_version and d.versions and not version_matches(d.current_version, v.hardware_version):
                    self.error("detail", f"Detail page shows version '{d.current_version}' instead of "
                                         f"'{v.hardware_version}'; detail WTB ignored, listing WTB kept",
                               v.url, p.model, "warning")
                    v.detail_ok, v.detail_wtb = True, None
                    continue
                active_url = next((u for _, u, act in d.packs if act), None)
                if not v.pack_label and active_url and "-pack)" in active_url.lower():
                    self.error("detail", "Detail page shows a multi-pack instead of the single unit; detail WTB "
                                         "ignored, listing WTB kept", v.url, p.model, "warning")
                    v.detail_ok, v.detail_wtb = True, None
                    continue
                active = next((lbl for lbl, _, act in d.packs if act), None)
                if v.pack_label and active and active.lower() != v.pack_label.lower():
                    self.error("detail", f"Detail page shows pack '{active}' instead of '{v.pack_label}'; "
                                         f"detail WTB ignored, listing WTB kept", v.url, p.model, "warning")
                    v.detail_ok, v.detail_wtb = True, None
                    continue
                v.detail_ok, v.detail_wtb = True, d.wtb
                if p.detail_title is None:
                    p.detail_title, p.detail_model, p.detail_image = d.title, d.model, d.image_url
                if d.eol_hint:
                    p.eol_hint = d.eol_hint
                if d.model and p.model and d.model.lower() != p.model.lower():
                    self.error("data_quality", f"Model differs: listing '{p.model}' vs detail '{d.model}'",
                               v.url, p.model, "warning")
                lw, dw = {w.url for w in v.listing_wtb}, {w.url for w in d.wtb}
                if lw != dw:
                    self.error("wtb", f"WTB links differ between listing ({len(lw)}) and detail page ({len(dw)}); "
                                      f"union kept", v.url, p.model, "warning")
                if not d.wtb and d.has_wtb_button and not v.listing_wtb:
                    self.error("wtb", "No retailer links published on the official site", v.url, p.model, "info")
            if i % 20 == 0:
                self.db.commit()
        self.db.commit()

    # ---- stage 4: persistence
    def _category(self, path_parts: list[str], url: Optional[str], is_filter: bool) -> Category:
        parent = None
        cat = None
        for lvl, name in enumerate(path_parts):
            path = " > ".join(path_parts[: lvl + 1])
            cat = self.db.scalars(select(Category).where(Category.source == self.SOURCE,
                                                         Category.path == path)).first()
            last = lvl == len(path_parts) - 1
            if cat is None:
                cat = Category(source=self.SOURCE, parent_id=parent.id if parent else None, level=lvl,
                               name=name, path=path, url=url if last else None, is_filter=is_filter and last)
                self.db.add(cat)
                self.db.flush()
            else:
                cat.last_seen = utcnow()
                if last and url and not cat.url:
                    cat.url = url
            parent = cat
        return cat

    def _choose_subcategory(self, p: ProductRec) -> tuple[Optional[Membership], Optional[str]]:
        primary = p.memberships[0]
        cat_url = {(m.section, m.category): m.url for m in p.memberships if m.subcategory is None}
        same = [m for m in p.memberships if (m.section, m.category) == (primary.section, primary.category)
                and m.subcategory and m.subcategory != m.category]
        filt = [m for m in same if m.is_filter]
        distinct = [m for m in same if not m.is_filter and m.url != cat_url.get((m.section, m.category))]
        choice = (filt or distinct or [None])[0]
        return primary, (choice.subcategory if choice else None)

    def persist(self) -> dict:
        now = utcnow()
        stats = {"products": 0, "variants": 0, "listings": 0, "new_listings": 0, "removed_listings": 0,
                 "eol_flagged": 0}
        for nav in self.nav:
            if nav.is_listing:
                parts = [nav.section, nav.category] + ([nav.subcategory] if nav.subcategory and
                                                       nav.subcategory != nav.category else [])
                self._category(parts, nav.url, nav.is_filter)
        for p in self.products.values():
            primary, subname = self._choose_subcategory(p)
            cat = self._category([primary.section, primary.category], None, False)
            sub = self._category([primary.section, primary.category, subname], None, False) if subname else None
            brand_name, rule = self.derive_brand(p.model, p.detail_title or p.title)
            brand = self.db.scalars(select(Brand).where(Brand.name == brand_name)).first()
            if not brand:
                brand = Brand(name=brand_name)
                self.db.add(brand)
                self.db.flush()
            prod = self.db.scalars(select(Product).where(Product.source == self.SOURCE,
                                                         Product.product_key == p.key)).first()
            if prod is None:
                prod = Product(source=self.SOURCE, product_key=p.key, model=p.model, official_url=p.url,
                               first_seen=now)
                self.db.add(prod)
            prod.brand_id, prod.brand_rule = brand.id, rule
            prod.main_section, prod.category_id, prod.subcategory_id = primary.section, cat.id, sub.id if sub else None
            prod.model, prod.name, prod.official_url = p.model, p.detail_title or p.title, p.url
            prod.image_url = p.image_url or p.detail_image
            prod.site_tags = p.tags or None
            prod.status = "eol" if p.eol_hint else ("active" if brand_name in IN_SCOPE_BRANDS else "out_of_scope")
            prod.last_seen = prod.extracted_at = now
            if p.eol_hint:
                stats["eol_flagged"] += 1
                self.error("data_quality", f"Product page contains EOL marker '{p.eol_hint}'; flagged as eol "
                                           f"and excluded from exports", p.url, p.model, "warning")
            self.db.flush()
            for m in p.memberships:
                parts = [m.section, m.category] + ([m.subcategory] if m.subcategory and m.subcategory != m.category else [])
                c = self._category(parts, m.url, m.is_filter)
                if not self.db.get(ProductCategory, (prod.id, c.id)):
                    self.db.add(ProductCategory(product_id=prod.id, category_id=c.id))
            stats["products"] += 1
            for v in p.variants.values():
                stats["variants"] += 1
                stats_l = self._persist_variant(prod, v, now)
                for k in stats_l:
                    stats[k] += stats_l[k]
            self.db.commit()
        # Full runs: products that were in the DB but are no longer listed on the site.
        if not self.only:
            gone = self.db.scalars(select(Product).where(Product.source == self.SOURCE,
                                                         Product.last_seen < now,
                                                         Product.status != "not_listed")).all()
            for g in gone:
                g.status = "not_listed"
                self.error("listing", "Product no longer appears in any listing page; status set to not_listed",
                           g.official_url, g.model, "warning")
            stats["no_longer_listed"] = len(gone)
            self.db.commit()
        return stats

    def _persist_variant(self, prod: Product, v: VariantRec, now) -> dict:
        st = {"listings": 0, "new_listings": 0, "removed_listings": 0}
        var = self.db.scalars(select(ProductVariant).where(ProductVariant.product_id == prod.id,
                                                           ProductVariant.variant_key == v.key)).first()
        if var is None:
            var = ProductVariant(product_id=prod.id, variant_key=v.key, first_seen=now)
            self.db.add(var)
        var.source_variant_id, var.hardware_version = v.source_variant_id, v.hardware_version
        var.pack_label, var.pack_size = v.pack_label, pack_size(v.pack_label)
        var.official_url, var.image_url, var.last_seen = v.url or prod.official_url, v.image_url, now
        self.db.flush()

        merged: "OrderedDict[str, tuple[WtbLink, str]]" = OrderedDict()
        for w in (v.detail_wtb or []):
            merged[w.url] = (w, "detail")
        for w in v.listing_wtb:
            merged[w.url] = (w, "both") if w.url in merged else (w, "listing")
        complete = v.detail_ok or self.skip_details or v.url is None   # url None = listing-only by design
        if not merged:
            var.wtb_status = "no_links" if complete else "failed"
        else:
            var.wtb_status = "has_links"

        existing = {l.original_url: l for l in self.db.scalars(
            select(RetailerListing).where(RetailerListing.variant_id == var.id))}
        for url, (w, found_on) in merged.items():
            r = identify_retailer(url, w.icon_url)
            ret = self.db.scalars(select(Retailer).where(Retailer.domain == r.domain)).first()
            if ret is None:
                ret = self.db.scalars(select(Retailer).where(Retailer.name == r.name)).first()
            if ret is None:
                ret = Retailer(name=r.name, domain=r.domain, is_official_store=r.is_official, identified_by=r.identified_by)
                self.db.add(ret)
                self.db.flush()
            if r.identified_by != "domain":
                self.error("wtb", f"Retailer not in the known list, identified by {r.identified_by}: {r.name}",
                           url, prod.model, "warning")
            l = existing.get(url)
            if l is None:
                l = RetailerListing(variant_id=var.id, retailer_id=ret.id, original_url=url, first_seen=now,
                                    link_type="other", found_on=found_on)
                self.db.add(l)
                self.db.flush()
                self.db.add(UrlHistory(listing_id=l.id, run_id=self.run.id, event="added", new_value=url))
                st["new_listings"] += 1
            elif not l.active:
                self.db.add(UrlHistory(listing_id=l.id, run_id=self.run.id, event="reappeared", new_value=url))
            l.retailer_id = ret.id
            l.clean_url = clean_url(url)
            l.asin = extract_asin(url)
            direct = r.identified_by == "domain"   # shorteners (bit.ly) hide the retailer URL
            l.retailer_product_id = extract_retailer_product_id(r.name, url) if direct else None
            l.link_type = classify_link(r.name, url) if direct else "other"
            l.found_on, l.icon_url, l.active, l.last_seen = found_on, w.icon_url, True, now
            st["listings"] += 1
        # Links that disappeared: only trust this when the detail page was read successfully.
        if complete:
            for url, l in existing.items():
                if url not in merged and l.active and l.found_on not in NOT_FROM_SITE:
                    l.active = False
                    self.db.add(UrlHistory(listing_id=l.id, run_id=self.run.id, event="removed", old_value=url))
                    st["removed_listings"] += 1
        return st

    # ---- orchestration
    def run_all(self) -> dict:
        try:
            self.discover()
            self.crawl_listings()
            if self.only:
                missing = self.only - {p.model.lower() for p in self.products.values()}
                for m in sorted(missing):
                    self.error("listing", f"Requested test product not found in any listing: {m}", severity="warning")
            self.crawl_details()
            stats = self.persist()
            from tri.core import equivalences
            stats.update(equivalences.apply(self.db, self.run.id))
            stats.update(listing_pages=self.listing_pages_done, http_requests=self.http.requests_made,
                         nav_links=len(self.nav))
            errs = self.db.scalars(select(ExtractionError).where(ExtractionError.run_id == self.run.id,
                                                                 ExtractionError.severity == "error")).all()
            self.run.status = "completed" if not errs else "partial"
            self.run.stats = stats
            return stats
        except Exception as e:
            self.db.rollback()
            self.error("run", f"Run aborted: {type(e).__name__}: {e}")
            self.run.status = "failed"
            raise
        finally:
            self.run.finished_at = utcnow()
            self.db.commit()
