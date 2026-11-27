"""Retailer links found by web search, for variants the official site gives no link for.

Source: `config/search_found_links.csv`, one row per link, with the search query and the result title
as evidence. Rules (CLAUDE.md data quality):
- only product pages returned by the search engine are accepted; URLs are never built or guessed;
- the result title or URL must name the exact model (and the pack, when the variant is a pack);
- links are stored with found_on="search" and their evidence in `source_note`, so they are never mixed
  up with the official Where to Buy links, and a scrape never removes them;
- each page is then requested once, politely; it counts as verified only if it loads and the model
  appears on it. Blocked pages stay "unverifiable_blocked" (never bypassed); missing pages (404) and
  pages that do not mention the model are deactivated and reported.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from sqlalchemy import select

from tri.config import ROOT
from tri.core.http import PoliteClient
from tri.core.retailers import (classify_link, clean_url, extract_asin, extract_retailer_product_id,
                                identify_retailer)
from tri.db.models import (ExtractionError, Product, ProductVariant, Retailer, RetailerListing, ScrapingRun,
                           UrlHistory, utcnow)
from tri.db.session import get_session, init_db
from tri.modules.catalogue_tplink_es.verify import _status

DEFAULT_FILE = ROOT / "config" / "search_found_links.csv"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("‑", "-"))


def _model_tokens(model: str) -> list[str]:
    """'Tapo C410' -> ['c410']; 'TL-SG1005D' -> ['tlsg1005d']; 'MP510 KIT' -> ['mp510']."""
    words = [w for w in re.split(r"\s+", model) if w.lower() not in ("tapo", "deco", "archer", "halo", "kit")]
    return [_norm(" ".join(words))] if words else [_norm(model)]


def _model_on_page(model: str, text: str) -> bool:
    page = _norm(text)
    return all(t in page for t in _model_tokens(model))


def _find_variant(db, model: str, pack: str):
    prods = db.scalars(select(Product).where(Product.status == "active")).all()
    cands = [p for p in prods if p.model.lower() == model.lower()]
    variants = [v for p in cands for v in p.variants]
    if pack:
        variants = [v for v in variants if (v.pack_label or "").lower() == pack.lower()]
    else:
        variants = [v for v in variants if not v.pack_label or (v.pack_size or 1) == 1]
    return variants


def import_search_links(path: Path = DEFAULT_FILE, check_pages: bool = True) -> dict:
    init_db()
    db = get_session()
    run = ScrapingRun(module="import_search_links", params={"file": Path(path).name})
    db.add(run)
    db.commit()
    http = PoliteClient(cache=True) if check_pages else None
    stats = {"added": 0, "already_present": 0, "rejected": 0, "verified": 0, "blocked": 0,
             "deactivated": 0, "unchecked": 0}
    now = utcnow()

    def err(msg, url=None, model=None, severity="error"):
        db.add(ExtractionError(run_id=run.id, stage="search_links", severity=severity, url=url,
                               product_model=model, message=msg))

    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        model, pack, col, url = row["model"].strip(), (row["pack"] or "").strip(), row["retailer"].strip(), row["url"].strip()
        variants = _find_variant(db, model, pack)
        if len(variants) != 1:
            err(f"Search link not imported: {len(variants)} variants match model '{model}' pack '{pack or '-'}'",
                url, model)
            stats["rejected"] += 1
            continue
        v = variants[0]
        m = identify_retailer(url)
        if m.identified_by != "domain" or m.name != col:
            err(f"Search link for '{col}' belongs to '{m.name}'; not imported", url, model)
            stats["rejected"] += 1
            continue
        kind = classify_link(m.name, url)
        if kind != "product":
            err(f"Search result is not a product page ({kind}); not imported", url, model)
            stats["rejected"] += 1
            continue
        if any(l.original_url == url for l in v.listings):
            stats["already_present"] += 1
            continue
        ret = db.scalars(select(Retailer).where(Retailer.domain == m.domain)).first()
        if ret is None:
            ret = Retailer(name=m.name, domain=m.domain, is_official_store=m.is_official)
            db.add(ret)
            db.flush()
        note = f"Búsqueda web: «{row['query']}» · Resultado: «{row['search_title']}»"
        l = RetailerListing(variant_id=v.id, retailer_id=ret.id, original_url=url, clean_url=clean_url(url),
                            retailer_product_id=extract_retailer_product_id(m.name, url), asin=extract_asin(url),
                            link_type=kind, found_on="search", source_note=note, first_seen=now, last_seen=now)
        db.add(l)
        db.flush()
        db.add(UrlHistory(listing_id=l.id, run_id=run.id, event="added", new_value=url))
        stats["added"] += 1

        if http is None:
            stats["unchecked"] += 1
            continue
        res = http.get(url)
        st, detail = _status(res)
        l.verification_status, l.http_status, l.last_verified_at = st, res.status, utcnow()
        if res.final_url and res.final_url != url:
            l.final_url = res.final_url
        if st == "verified" and not _model_on_page(model, res.text or ""):
            st = l.verification_status = "error"
            detail = "page loads but does not mention the model"
        if st == "verified":
            stats["verified"] += 1
        elif st in ("unverifiable_blocked", "unverifiable_robots", "unverifiable_network"):
            stats["blocked"] += 1
            err(f"{st}: search link kept as unverified ({detail or res.status})", url, model, "warning")
        else:
            l.active = False
            db.add(UrlHistory(listing_id=l.id, run_id=run.id, event="removed", old_value=url))
            err(f"Search link deactivated: {st} ({detail or res.status})", url, model, "warning")
            stats["deactivated"] += 1
        db.commit()
    run.status, run.finished_at, run.stats = "completed", utcnow(), stats
    db.commit()
    return stats
