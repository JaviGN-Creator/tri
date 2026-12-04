"""Visit Amazon.es product pages like a person and record what they show.

Rules (agreed for TRI):
- Public product pages only (https://www.amazon.es/dp/<ASIN>, allowed by robots.txt). No sign-in, no cart, no
  forms. The "Otros vendedores" panel is opened with one click, as a shopper would.
- Slow, irregular pacing (default 25-60 s between products) and a limited number of products per run.
- A captcha is never solved or bypassed: the run records it and stops; the next scheduled run continues.
- Run it on a computer with a normal connection in Spain. From data-centre IPs (cloud, GitHub Actions)
  Amazon shows a captcha after one or two pages, and prices/delivery are shown for another country.
- Results go only to TRI_DATABASE_URL (Supabase). The local data/tri.db is in a public repository, so it is
  not used unless --allow-local-db is given explicitly (tests, development).
"""
from __future__ import annotations

import logging
import random
import time
from pathlib import Path
from typing import Optional

from sqlalchemy import func, select

from tri.config import ROOT, settings
from tri.db.models import (AmazonCatalogItem, AmazonOfferObservation, AmazonPageObservation, AmazonReview,
                           Retailer, RetailerListing, ScrapingRun, utcnow)
from tri.db.session import get_session, init_db
from tri.modules.amazon_pages import parsers

log = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent
EXTRACT_JS = (HERE / "extract.js").read_text(encoding="utf-8")
EXTRACT_OFFERS_JS = (HERE / "extract_offers.js").read_text(encoding="utf-8")
PROFILE_DIR = ROOT / "data" / "amazon_browser_profile"   # git-ignored; keeps cookies like a normal browser
BASE = "https://www.amazon.es/dp/"
OFFERS_INGRESS = "#aod-ingress-link, #olpLinkWidget_feature_div a, #dynamic-aod-ingress-box a, #buybox-see-all-buying-choices a"
COOKIE_REJECT = "#sp-cc-rejectall-link"   # "Rechazar" non-essential cookies (privacy-preserving choice)


class LocalDatabaseRefused(RuntimeError):
    pass


def asins_to_visit(db, limit: Optional[int], only: Optional[list[str]] = None) -> list[str]:
    """ASINs from the Vendor catalog (SP-API) and from official Where to Buy links; never seen first, then the
    ones observed longest ago."""
    if only:
        return [a.strip().upper() for a in only if a.strip()]
    asins = set(db.scalars(select(AmazonCatalogItem.asin).where(AmazonCatalogItem.status != "not_found")))
    asins |= set(db.scalars(select(RetailerListing.asin).join(Retailer).where(
        Retailer.name == "Amazon", RetailerListing.asin.is_not(None), RetailerListing.active.is_(True))))
    last = dict(db.execute(select(AmazonPageObservation.asin, func.max(AmazonPageObservation.observed_at))
                           .where(AmazonPageObservation.status.in_(("ok", "not_found")))
                           .group_by(AmazonPageObservation.asin)).all())
    ordered = sorted((a for a in asins if a), key=lambda a: (a in last, str(last.get(a) or ""), a))
    return ordered[:limit] if limit else ordered


def _pause(lo: float, hi: float) -> None:
    time.sleep(random.uniform(lo, hi))


def _human_scroll(page) -> None:
    """Scroll down in a few irregular steps (reviews and A+ content are lower on the page), then back up."""
    for _ in range(random.randint(3, 6)):
        page.mouse.wheel(0, random.randint(500, 1400))
        page.wait_for_timeout(random.randint(400, 1300))
    page.mouse.wheel(0, -20000)
    page.wait_for_timeout(random.randint(300, 800))


def read_offers(page) -> Optional[dict]:
    """Open the 'Otros vendedores' panel with one click and read the offers it lists. None if it did not open
    (the page data is kept anyway)."""
    link = page.query_selector(OFFERS_INGRESS)
    if not link:
        return None
    try:
        page.keyboard.press("Escape")          # close any side sheet that would cover the link
        try:
            link.click(timeout=8000)
        except Exception:
            link.evaluate("e => e.click()")    # same click when an overlay covers the link
        page.wait_for_selector("#aod-pinned-offer, #aod-offer", timeout=12000)
    except Exception as e:
        log.info("Panel de ofertas no disponible: %s", str(e).splitlines()[0][:120])
        return None
    page.wait_for_timeout(random.randint(1500, 3000))
    return page.evaluate(EXTRACT_OFFERS_JS)


def store(db, run_id: int, asin: str, status: str, raw: dict | None, offers_raw: dict | None,
          detail: Optional[str] = None) -> AmazonPageObservation:
    now = utcnow()
    obs = AmazonPageObservation(run_id=run_id, asin=asin, observed_at=now, status=status, status_detail=detail,
                                page_url=(raw or {}).get("url") or BASE + asin)
    if status == "ok" and raw:
        data = parsers.parse_page(raw)
        for k, v in data.items():
            if hasattr(obs, k):
                setattr(obs, k, v)
        obs.currency = "EUR" if data.get("price") is not None else None
        offers = parsers.parse_offers(offers_raw, data) if offers_raw else []
        obs.offers_read = len(offers) if offers_raw is not None else None
        db.add(obs)
        db.flush()
        for o in offers:
            db.add(AmazonOfferObservation(observation_id=obs.id, asin=asin, observed_at=now, **o))
        existing = {r.review_id: r for r in db.scalars(select(AmazonReview).where(AmazonReview.asin == asin))}
        for r in parsers.parse_reviews(raw):
            cur = existing.get(r["review_id"])
            if cur is None:
                db.add(AmazonReview(asin=asin, first_seen=now, last_seen=now, **r))
            else:
                cur.last_seen = now
                cur.helpful_votes = r["helpful_votes"]
    else:
        db.add(obs)
    db.commit()
    return obs


def observe(limit: Optional[int] = 80, only: Optional[list[str]] = None, headless: bool = True,
            offers: bool = True, delay: tuple[float, float] = (25, 60), allow_local_db: bool = False,
            channel: Optional[str] = None) -> dict:
    if settings.database_url.endswith(str(ROOT / "data" / "tri.db")) and not allow_local_db:
        raise LocalDatabaseRefused(
            "TRI_DATABASE_URL no está configurada. Los datos de Amazon se guardan solo en Supabase, no en "
            "data/tri.db (repositorio público). Añade TRI_DATABASE_URL al archivo .env o usa --allow-local-db.")
    from playwright.sync_api import sync_playwright

    init_db()
    db = get_session()
    todo = asins_to_visit(db, limit, only)
    run = ScrapingRun(module="amazon_pages", params={"limit": limit, "only": only, "offers": offers,
                                                    "headless": headless, "delay": list(delay)})
    db.add(run)
    db.commit()
    stats = {"asins": len(todo), "ok": 0, "not_found": 0, "error": 0, "captcha": 0, "offers": 0, "reviews_seen": 0}
    log.info("Amazon.es: %d fichas en esta ejecución", len(todo))
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE_DIR), headless=headless, channel=channel, locale="es-ES", timezone_id="Europe/Madrid",
            viewport={"width": random.choice([1366, 1440, 1536, 1600]), "height": random.choice([800, 864, 900])})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            for i, asin in enumerate(todo):
                if i:
                    _pause(*delay)
                try:
                    resp = page.goto(BASE + asin, wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(random.randint(2000, 4000))
                    if page.query_selector(COOKIE_REJECT):
                        page.click(COOKIE_REJECT)
                        page.wait_for_timeout(random.randint(800, 1500))
                    raw = page.evaluate(EXTRACT_JS)
                    if raw.get("captcha"):
                        store(db, run.id, asin, "captcha", raw, None,
                              "Amazon pidió un captcha: la ejecución se detiene (no se resuelve ni se rodea).")
                        stats["captcha"] += 1
                        log.warning("Captcha en %s: se detiene la ejecución", asin)
                        break
                    if raw.get("not_found") or (resp is not None and resp.status == 404):
                        store(db, run.id, asin, "not_found", raw, None, f"HTTP {resp.status if resp else '?'}")
                        stats["not_found"] += 1
                        continue
                    _human_scroll(page)
                    raw = page.evaluate(EXTRACT_JS)   # again: lazy blocks (reviews, A+) are now loaded
                    offers_raw = None
                    n_other = parsers.other_offers(raw.get("other_offers"))[0]
                    if offers and n_other:
                        page.wait_for_timeout(random.randint(1000, 2500))
                        offers_raw = read_offers(page)
                    obs = store(db, run.id, asin, "ok", raw, offers_raw)
                    stats["ok"] += 1
                    stats["offers"] += obs.offers_read or 0
                    stats["reviews_seen"] += len(raw.get("reviews") or [])
                    log.info("%s · %s € · Buy Box: %s · %s ofertas · %s★ (%s)", asin, obs.price, obs.buybox_seller,
                             obs.other_offers_count, obs.rating, obs.rating_count)
                except Exception as e:  # one bad page never stops the run
                    db.rollback()
                    store(db, run.id, asin, "error", None, None, f"{type(e).__name__}: {str(e)[:300]}")
                    stats["error"] += 1
                    log.warning("Error en %s: %s", asin, e)
        finally:
            ctx.close()
    run.finished_at = utcnow()
    run.status = "partial" if stats["captcha"] else "completed"
    run.stats = stats
    db.commit()
    return stats
