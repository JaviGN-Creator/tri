"""Visit each Where to Buy product link and record what the retailer page shows (ListingObservation).

Same rules as the link verifier: one person browsing (2-3 s between requests per host, Crawl-delay
honoured), robots.txt respected, no CAPTCHA / Cloudflare / 403 bypass. After a few refusals in a row a
retailer is not requested again in that run. Every listing gets an observation explaining its state.
"""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import func, select

from tri.core.http import PoliteClient
from tri.db.models import ListingObservation, Retailer, RetailerListing, ScrapingRun, utcnow
from tri.db.session import get_session, init_db
from tri.modules.retail_pages.parsers import PARSERS, PageData
from tri.modules.retail_pages.sources import host_min_delays, source_for

log = logging.getLogger(__name__)

BLOCK_LIMIT = 3   # consecutive refusals before a retailer is left alone for the rest of the run

STATUS_ES = {
    "ok": "Datos leídos de la ficha",
    "partial": "Ficha leída, faltan algunos datos",
    "blocked": "La tienda bloquea la visita automatizada (no se rodea)",
    "robots": "robots.txt de la tienda no permite leer la ficha",
    "not_found": "La ficha ya no existe (404/410)",
    "error": "Error de red o de la tienda",
    "no_source": "Sin fuente de datos permitida todavía",
    "generic_link": "El enlace no es una ficha de producto (búsqueda o categoría)",
}


def page_url(listing: RetailerListing) -> str:
    """Prefer the resolved destination (redirects already followed); keep tracking-free URLs."""
    return listing.final_url or listing.clean_url or listing.original_url


def shopify_js_url(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip("/") + ".js", "", ""))


def _status_from_fetch(res) -> tuple[Optional[str], Optional[str]]:
    if res.disallowed:
        return "robots", "robots.txt"
    if res.status in (404, 410):
        return "not_found", f"HTTP {res.status}"
    if res.blocked:
        return "blocked", f"La tienda respondió con un bloqueo o reto anti-bot (HTTP {res.status}); no se rodea"
    if res.error or not res.ok:
        return "error", res.error or f"HTTP {res.status}"
    return None, None


def _readable(method: str, html: str) -> bool:
    try:
        data = PARSERS[method](html) if method != "shopify_tapo" else PARSERS[method](html, None)
    except Exception:
        return False
    return data.price is not None and data.title is not None


def _latest(db, listing_id: int) -> Optional[ListingObservation]:
    return db.scalars(select(ListingObservation).where(ListingObservation.listing_id == listing_id)
                      .order_by(ListingObservation.observed_at.desc(), ListingObservation.id.desc()).limit(1)).first()


def _record_no_data(db, run, listing, status: str, detail: Optional[str], method: Optional[str] = None,
                    http_status: Optional[int] = None, requested: bool = False) -> bool:
    """No-data rows are only repeated when the reason changes, unless a request was actually made."""
    last = _latest(db, listing.id)
    if not requested and last is not None and last.status == status and last.status_detail == detail:
        return False
    db.add(ListingObservation(listing_id=listing.id, run_id=run.id, status=status, status_detail=detail,
                              method=method, page_url=page_url(listing), http_status=http_status))
    return True


def observe_listings(retailer: Optional[str] = None, limit: Optional[int] = None,
                     only_models: Optional[list[str]] = None) -> dict:
    init_db()
    db = get_session()
    run = ScrapingRun(module="retail_pages", params={"retailer": retailer, "limit": limit, "only": only_models})
    db.add(run)
    db.commit()
    http = PoliteClient(cache=False, host_min_delay=host_min_delays())

    q = select(RetailerListing).join(Retailer).where(RetailerListing.active.is_(True))
    if retailer:
        q = q.where(Retailer.name == retailer)
    rows = db.scalars(q.order_by(RetailerListing.id)).all()
    if only_models:
        wanted = {m.lower() for m in only_models}
        rows = [l for l in rows if l.variant.product.model.lower() in wanted]

    counts: dict[str, int] = {}
    to_visit: dict[str, list] = {}
    for l in rows:
        src = source_for(l.retailer.name)
        if src.method is None:
            detail = src.reason + (f" Siguiente paso: {src.next_step}" if src.next_step else "")
            _record_no_data(db, run, l, "no_source", detail)
            counts["no_source"] = counts.get("no_source", 0) + 1
        elif l.link_type != "product":
            _record_no_data(db, run, l, "generic_link", f"link_type={l.link_type}")
            counts["generic_link"] = counts.get("generic_link", 0) + 1
        else:
            to_visit.setdefault(urlsplit(page_url(l)).netloc, []).append(l)
    db.commit()

    # Interleave hosts so each retailer sees a slow, human pace while the run keeps moving.
    ordered = []
    while any(to_visit.values()):
        for h in list(to_visit):
            if to_visit[h]:
                ordered.append(to_visit[h].pop(0))
    if limit:
        ordered = ordered[:limit]

    refusals: dict[str, int] = {}
    fetched: dict = {}
    last_refusal: dict[str, str] = {}
    for i, l in enumerate(ordered, 1):
        name = l.retailer.name
        src = source_for(name)
        url = page_url(l)
        host = urlsplit(url).netloc
        if refusals.get(host, 0) >= BLOCK_LIMIT:
            st = last_refusal[host]
            why = (f"robots.txt de {name} no permite leer sus fichas" if st == "robots"
                   else f"{name} rechazó las últimas {BLOCK_LIMIT} visitas")
            _record_no_data(db, run, l, st, f"No solicitado: {why}", method=src.method)
        else:
            if url not in fetched:          # several variants can link the same page: read it once per run
                fetched[url] = http.get(url, use_cache=False)
            res = fetched[url]
            st, detail = _status_from_fetch(res)
            if st == "blocked" and res.status == 200 and _readable(src.method, res.text):
                # A block marker matched (e.g. an anti-bot script tag) but the product page itself was served.
                st, detail = None, None
            if st:
                _record_no_data(db, run, l, st, detail, method=src.method, http_status=res.status, requested=True)
                refusals[host] = refusals.get(host, 0) + 1 if st in ("blocked", "robots") else 0
                last_refusal[host] = st
            else:
                refusals[host] = 0
                st = _observe(db, run, http, l, src.method, res)
        counts[st] = counts.get(st, 0) + 1
        if i % 20 == 0:
            db.commit()
            log.info("Retail pages %d/%d %s", i, len(ordered), counts)

    run.status, run.finished_at, run.stats = "completed", utcnow(), counts
    db.commit()
    total = db.scalar(select(func.count()).select_from(ListingObservation))
    return {"listings": len(rows), "requested_pages": http.requests_made, **counts, "observations_total": total}


def _observe(db, run, http, listing, method: str, res) -> str:
    final = res.final_url or page_url(listing)
    if method == "shopify_tapo" and "/products/" not in urlsplit(final).path:
        # e.g. a link to the offers page: a product grid, not this product's page. Never read prices from it.
        _record_no_data(db, run, listing, "generic_link", f"La URL no es una ficha de producto: {urlsplit(final).path}",
                        method=method, http_status=res.status, requested=True)
        return "generic_link"
    parser = PARSERS[method]
    extra_note = None
    try:
        if method == "shopify_tapo":
            js = http.get(shopify_js_url(res.final_url or page_url(listing)), use_cache=False)
            data: PageData = parser(res.text, js.text if js.ok else None)
            if not js.ok:
                extra_note = f"JSON de producto no disponible ({js.status or js.error})"
        else:
            data = parser(res.text)
    except Exception as e:  # a page layout change must not stop the run
        log.exception("Parser %s failed on %s", method, res.url)
        _record_no_data(db, run, listing, "error", f"parser {method}: {type(e).__name__}: {e}", method=method,
                        http_status=res.status, requested=True)
        return "error"
    status = "ok" if data.complete else ("partial" if data.found_anything else "error")
    d = data.as_dict()
    extra = d.pop("extra") or {}
    if extra_note:
        extra["note"] = extra_note
    d.pop("method")
    detail = None if status == "ok" else (
        "Faltan: " + ", ".join(k for k in ("price", "availability", "review_count", "title", "image_count",
                                            "description_chars") if d.get(k) is None) if status == "partial"
        else "La página no muestra datos de producto reconocibles")
    db.add(ListingObservation(listing_id=listing.id, run_id=run.id, status=status, status_detail=detail,
                              method=method, page_url=res.final_url or res.url, http_status=res.status,
                              extra=extra or None, **d))
    return status
