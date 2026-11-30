"""Tracking of what the scorecard is missing: for each retailer and pillar, how many listings have data
and why the others do not (blocked, robots.txt, no allowed source, not visited yet...).

Writes ``exports/scorecard_data_gaps.csv`` (one row per listing) and ``exports/scorecard_data_coverage.md``.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text

from tri.config import settings
from tri.db.session import get_engine, init_db
from tri.modules.retail_pages.pipeline import STATUS_ES
from tri.modules.retail_pages.sources import source_for

PILLAR_FIELDS = {
    "price": ("Price", ("price",)),
    "trust": ("Trust & Social Proof", ("review_count",)),
    "content": ("Content & Conversion", ("title", "image_count", "description_chars")),
}

QUERY = """
    SELECT l.listing_id, l.retailer, l.link_type, l.clean_url, l.final_url, w.model, w.variant_label, w.brand,
           o.last_status, o.last_status_detail, o.last_attempt_at, o.data_observed_at,
           o.price, o.review_count, o.title, o.image_count, o.description_chars
    FROM web_listings l
    JOIN web_variants w ON w.variant_id = l.variant_id
    LEFT JOIN web_observations o ON o.listing_id = l.listing_id
"""


def _has(row: dict, pillar: str) -> bool:
    return any(row.get(f) is not None for f in PILLAR_FIELDS[pillar][1])


def gap_rows() -> list[dict]:
    init_db()
    with get_engine().connect() as conn:
        res = conn.execute(text(QUERY))
        rows = [dict(zip(res.keys(), r)) for r in res]
    out = []
    for r in rows:
        src = source_for(r["retailer"])
        status = r["last_status"] or "not_visited"
        reason = r["last_status_detail"] or STATUS_ES.get(status, "Aún no visitada")
        out.append({
            "listing_id": r["listing_id"], "retailer": r["retailer"], "brand": r["brand"], "model": r["model"],
            "variant": r["variant_label"] or "", "url": r["final_url"] or r["clean_url"],
            "status": status, "status_es": STATUS_ES.get(status, "Aún no visitada"), "reason": reason,
            "next_step": src.next_step or "",
            "last_attempt_at": r["last_attempt_at"], "data_observed_at": r["data_observed_at"],
            **{f"has_{p}": _has(r, p) for p in PILLAR_FIELDS},
        })
    return out


def coverage_summary(rows: list[dict]) -> list[dict]:
    by = defaultdict(list)
    for r in rows:
        by[r["retailer"]].append(r)
    out = []
    for retailer, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        statuses = Counter(r["status"] for r in rs)
        reasons = Counter(r["reason"] for r in rs if not (r["has_price"] or r["has_trust"] or r["has_content"]))
        out.append({
            "retailer": retailer, "listings": len(rs),
            **{p: sum(r[f"has_{p}"] for r in rs) for p in PILLAR_FIELDS},
            "statuses": dict(statuses),
            "main_gap": reasons.most_common(1)[0][0].split(" Siguiente paso:")[0] if reasons else "",
            "next_step": source_for(retailer).next_step or "",
        })
    return out


def export_data_gaps(out_dir: Path | None = None) -> dict:
    out_dir = Path(out_dir or settings.exports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = gap_rows()
    csv_path = out_dir / "scorecard_data_gaps.csv"
    cols = ["listing_id", "retailer", "brand", "model", "variant", "has_price", "has_trust", "has_content",
            "status", "status_es", "reason", "next_step", "last_attempt_at", "data_observed_at", "url"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    summary = coverage_summary(rows)
    lines = ["# Cobertura de datos del scorecard", "",
             "Fichas de tienda (enlaces de Dónde comprar) con dato para cada pilar. Presence se calcula con los "
             "enlaces y siempre tiene dato. Sin dato no significa puntuación baja: el pilar queda pendiente.", "",
             "| Tienda | Fichas | Price | Trust | Content | Motivo principal sin datos | Siguiente paso |",
             "|---|---:|---:|---:|---:|---|---|"]
    tot = Counter()
    for s in summary:
        tot["listings"] += s["listings"]
        for p in PILLAR_FIELDS:
            tot[p] += s[p]
        lines.append(f"| {s['retailer']} | {s['listings']} | {s['price']} | {s['trust']} | {s['content']} | "
                     f"{s['main_gap']} | {s['next_step']} |")
    lines.append(f"| **Total** | **{tot['listings']}** | **{tot['price']}** | **{tot['trust']}** | "
                 f"**{tot['content']}** | | |")
    lines += ["", "Detalle por ficha: `scorecard_data_gaps.csv`."]
    md_path = out_dir / "scorecard_data_coverage.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"gaps_csv": str(csv_path), "coverage_md": str(md_path), "listings": tot["listings"],
            **{f"with_{p}": tot[p] for p in PILLAR_FIELDS}}
