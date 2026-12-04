"""Snapshot of the web views as JSON for the TRI web platform running without Supabase (local mode).

Writes ``web/data/catalogue.json`` with exactly the rows the live Supabase views return, so the web app
uses one code path for both sources.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

from tri.config import ROOT
from tri.db.session import get_engine, init_db

WEB_DATA = ROOT / "web" / "data" / "catalogue.json"
# Amazon Vendor data is commercially sensitive: its local snapshot is git-ignored and never published.
AMAZON_DATA = ROOT / "web" / "data" / "amazon.json"


def _jsonable(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _rows(conn, view: str) -> list[dict]:
    res = conn.execute(text(f"SELECT * FROM {view}"))
    cols = list(res.keys())
    out = []
    for r in res:
        row = {c: _jsonable(v) for c, v in zip(cols, r)}
        if isinstance(row.get("site_tags"), str):      # JSON column read back as text on SQLite
            try:
                row["site_tags"] = json.loads(row["site_tags"])
            except ValueError:
                pass
        for flag in ("is_official_store", "has_specs", "has_video"):
            if flag in row and row[flag] is not None:
                row[flag] = bool(row[flag])
        out.append(row)
    return out


def export_web(path: Path | None = None) -> dict:
    init_db()
    eng = get_engine()
    with eng.connect() as conn:
        payload = {
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "variants": _rows(conn, "web_variants"),
            "listings": _rows(conn, "web_listings"),
            "observations": _rows(conn, "web_observations"),
            "runs": _rows(conn, "web_runs"),
        }
    out = Path(path or WEB_DATA)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    with eng.connect() as conn:
        amazon = {"generated_at": payload["generated_at"], "daily": _rows(conn, "web_amazon_daily"),
                  "items": _rows(conn, "web_amazon_items"), "access": _rows(conn, "web_amazon_access"),
                  "pages": _rows(conn, "web_amazon_pages"), "offers": _rows(conn, "web_amazon_offers"),
                  "reviews": _rows(conn, "web_amazon_reviews"), "history": _rows(conn, "web_amazon_page_history")}
    if amazon["items"] or amazon["access"] or amazon["pages"]:
        AMAZON_DATA.write_text(json.dumps(amazon, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"web_snapshot": str(out), "amazon_items": len(amazon["items"]), "amazon_pages": len(amazon["pages"]), "variants": len(payload["variants"]), "listings": len(payload["listings"]),
            "observations": len(payload["observations"])}

