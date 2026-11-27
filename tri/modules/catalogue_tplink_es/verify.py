"""Where to Buy link verification: follow each official link to its final destination.

Behaves like one person clicking links: one request at a time, 2-3 s apart per retailer host,
robots.txt respected. Anti-bot pages and CAPTCHAs are never solved or bypassed: the link is
marked `unverifiable_blocked` and the original URL from tp-link.com is kept as the source of truth.
"""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlsplit

from sqlalchemy import select

from tri.core.http import PoliteClient
from tri.core.retailers import classify_link, extract_asin, extract_retailer_product_id, identify_retailer
from tri.db.models import (ExtractionError, ProductVariant, Retailer, RetailerListing, ScrapingRun,
                           UrlHistory, utcnow)
from tri.db.session import get_session, init_db

log = logging.getLogger(__name__)

STATUSES = {
    "verified": "Destination answered 200 with a product page",
    "verified_redirect_generic": "Destination redirects to a homepage, search or category page",
    "broken": "Destination answers 404/410",
    "unverifiable_blocked": "Retailer anti-bot page, CAPTCHA or 403/429/503: not bypassed",
    "unverifiable_robots": "robots.txt of the retailer disallows the URL",
    "unverifiable_network": "Host not reachable from the execution environment",
    "error": "Other HTTP or network error",
    "not_checked": "Not verified yet",
}


def _status(res) -> tuple[str, Optional[str]]:
    if res.disallowed:
        return "unverifiable_robots", None
    if res.error and res.status is None:
        e = res.error.lower()
        if "proxy" in e or "403 forbidden" in e or "tunnel" in e:
            return "unverifiable_network", res.error
        return "error", res.error
    if res.status in (404, 410):
        return "broken", f"HTTP {res.status}"
    if res.blocked:
        return "unverifiable_blocked", f"HTTP {res.status}"
    if res.status and 200 <= res.status < 300:
        r = identify_retailer(res.final_url or res.url)
        if classify_link(r.name, res.final_url or res.url) in ("homepage", "search", "category"):
            return "verified_redirect_generic", None
        return "verified", None
    return "error", f"HTTP {res.status}"


def verify_links(limit: Optional[int] = None, retailer: Optional[str] = None, recheck: bool = False) -> dict:
    init_db()
    db = get_session()
    run = ScrapingRun(module="verify_wtb_links", params={"limit": limit, "retailer": retailer})
    db.add(run)
    db.commit()
    http = PoliteClient(cache=False)
    q = select(RetailerListing).where(RetailerListing.active.is_(True))
    if retailer:
        q = q.join(Retailer).where(Retailer.name == retailer)
    if not recheck:
        q = q.where(RetailerListing.verification_status.in_(("not_checked", "error", "unverifiable_network")))
    rows = db.scalars(q.order_by(RetailerListing.id)).all()
    if limit:
        rows = rows[:limit]
    # Interleave hosts so pacing per host stays human-like while the overall run keeps moving.
    by_host: dict[str, list] = {}
    for l in rows:
        by_host.setdefault(urlsplit(l.original_url).netloc, []).append(l)
    ordered = []
    while any(by_host.values()):
        for h in list(by_host):
            if by_host[h]:
                ordered.append(by_host[h].pop(0))
    dead_hosts: set[str] = set()
    consecutive_blocks: dict[str, int] = {}
    BLOCK_LIMIT = 5   # stop knocking on a retailer that keeps refusing automated visits
    counts: dict[str, int] = {}
    for i, l in enumerate(ordered, 1):
        host = urlsplit(l.original_url).netloc
        if host in dead_hosts:
            st, detail, res = "unverifiable_network", "host unreachable earlier in this run", None
        elif consecutive_blocks.get(host, 0) >= BLOCK_LIMIT:
            st, res = "unverifiable_blocked", None
            detail = f"not requested: {host} refused the last {BLOCK_LIMIT} automated visits in this run"
        else:
            res = http.get(l.original_url, use_cache=False)
            st, detail = _status(res)
            if st == "unverifiable_network":
                dead_hosts.add(host)
            consecutive_blocks[host] = consecutive_blocks.get(host, 0) + 1 if st == "unverifiable_blocked" else 0
        old_final, old_status = l.final_url, l.verification_status
        l.verification_status = st
        l.last_verified_at = utcnow()
        if res is not None:
            l.http_status = res.status
            # Keep the destination when it is known: after a successful load, or when the link
            # redirected (e.g. a bit.ly short link) even if the retailer then refused the request.
            if res.final_url and (st in ("verified", "verified_redirect_generic", "broken") or res.redirects):
                l.final_url = res.final_url
                if not l.asin:
                    l.asin = extract_asin(res.final_url)
        if old_final and l.final_url and old_final != l.final_url:
            db.add(UrlHistory(listing_id=l.id, run_id=run.id, event="final_url_changed",
                              old_value=old_final, new_value=l.final_url))
        if old_status != st:
            db.add(UrlHistory(listing_id=l.id, run_id=run.id, event="status_changed", old_value=old_status, new_value=st))
        if st not in ("verified",):
            v = db.get(ProductVariant, l.variant_id)
            db.add(ExtractionError(run_id=run.id, stage="verify",
                                   severity="warning" if st != "error" else "error", url=l.original_url,
                                   product_model=v.product.model if v else None,
                                   message=f"{st}: {STATUSES[st]}" + (f" ({detail})" if detail else "")))
        counts[st] = counts.get(st, 0) + 1
        if i % 20 == 0:
            db.commit()
            log.info("Verified %d/%d %s", i, len(ordered), counts)
    enrich_from_final_urls(db)
    run.status, run.finished_at, run.stats = "completed", utcnow(), counts
    db.commit()
    return {"checked": len(ordered), **counts}


SHORTENERS = ("bit.ly", "amzn.to", "amzn.eu", "tinyurl.com", "t.co", "goo.gl")


def enrich_from_final_urls(db) -> int:
    """For short links (bit.ly...) the retailer IDs only exist in the resolved destination URL."""
    n = 0
    for l in db.scalars(select(RetailerListing).where(RetailerListing.final_url.is_not(None))):
        if urlsplit(l.original_url).hostname not in SHORTENERS:
            continue
        r = identify_retailer(l.final_url)
        l.retailer_product_id = extract_retailer_product_id(r.name, l.final_url)
        l.asin = l.asin or extract_asin(l.final_url)
        l.link_type = classify_link(r.name, l.final_url)
        n += 1
    db.commit()
    return n
