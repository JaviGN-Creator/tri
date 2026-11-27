"""Manual Where to Buy links: Excel template to fill in, and importer.

The template lists every in-scope variant with one column per main retailer. Cells with links published
on the official site are pre-filled (grey); empty cells (yellow) are the gaps to fill. On import, only new
URLs are added, as listings with found_on="manual", so they are never confused with official links and
are never removed by a later scrape.
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select

from tri.core.retailers import (classify_link, clean_url, extract_asin, extract_retailer_product_id,
                                identify_retailer)
from tri.db.models import (Brand, ExtractionError, Product, ProductVariant, Retailer, RetailerListing,
                           ScrapingRun, UrlHistory, utcnow)
from tri.db.session import get_session, init_db

TEMPLATE_RETAILERS = ["Amazon", "MediaMarkt", "PcComponentes", "El Corte Inglés", "Carrefour", "FNAC",
                      "Worten", "Alcampo", "Tienda Oficial Tapo"]
FIXED = ["TRI Variant ID", "Brand", "Section", "Category", "Model", "Variant", "HW Version", "Product Name",
         "Official Product URL"]
GREY = PatternFill("solid", fgColor="EDEDED")
YELLOW = PatternFill("solid", fgColor="FFF2CC")
BLUE = PatternFill("solid", fgColor="DDEBF7")
HEADER = PatternFill("solid", fgColor="1F3A5F")


def build_template(path: Path) -> dict:
    init_db()
    db = get_session()
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    rets = {r.id: r.name for r in db.scalars(select(Retailer))}
    wb = Workbook()
    ws = wb.active
    ws.title = "Enlaces"
    cols = FIXED + TEMPLATE_RETAILERS
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=1, column=i, value=c)
        cell.fill, cell.font = HEADER, Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = 45 if i > len(FIXED) else (
            12 if c in ("TRI Variant ID", "Brand", "HW Version") else 22)
    ws.column_dimensions["H"].width = 40
    ws.column_dimensions["I"].width = 40
    ws.freeze_panes = "F2"
    products = db.scalars(select(Product).where(Product.status == "active")
                          .order_by(Product.main_section, Product.model)).all()
    r, filled, empty = 1, 0, 0
    for p in products:
        for v in sorted(p.variants, key=lambda x: (x.pack_size or 0, x.id)):
            r += 1
            by_ret: dict[str, list[str]] = {}
            searched: set[str] = set()
            for l in v.listings:
                if l.active:
                    by_ret.setdefault(rets[l.retailer_id], []).append(l.original_url)
                    if l.found_on == "search":
                        searched.add(rets[l.retailer_id])
            vals = [v.id, brands.get(p.brand_id), p.main_section, p.category.name if p.category else None,
                    p.model, v.pack_label, v.hardware_version, p.name, v.official_url or p.official_url]
            for i, val in enumerate(vals, 1):
                ws.cell(row=r, column=i, value=val)
            for j, ret in enumerate(TEMPLATE_RETAILERS, len(FIXED) + 1):
                cell = ws.cell(row=r, column=j)
                if ret in by_ret:
                    cell.value = "\n".join(by_ret[ret])
                    cell.fill, cell.font = (BLUE, Font(color="1F4E79")) if ret in searched else (GREY, Font(color="595959"))
                    filled += 1
                else:
                    cell.fill = YELLOW
                    empty += 1
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{r}"
    info = wb.create_sheet("Instrucciones")
    for i, line in enumerate([
        "Cómo rellenar esta plantilla",
        "1. Cada fila es una variante (modelo + pack). No cambies la columna 'TRI Variant ID'.",
        "2. Celdas grises: enlaces publicados en la web oficial. No hace falta tocarlas.",
        "2b. Celdas azules: enlaces encontrados por búsqueda web (no oficiales). Revísalos; si alguno no es correcto, avísame.",
        "3. Celdas amarillas: falta el enlace. Pega la URL de la ficha de producto en esa tienda.",
        "4. Si hay varias URLs para la misma tienda, pon una por línea (Alt+Intro).",
        "5. Pega solo fichas de producto reales, no búsquedas ni categorías.",
        "6. Devuelve el archivo y se importará como fuente 'manual', separada de los enlaces oficiales.",
    ], 1):
        info.cell(row=i, column=1, value=line).font = Font(bold=(i == 1))
    info.column_dimensions["A"].width = 110
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return {"template": str(path), "rows": r - 1, "cells_with_official_links": filled, "empty_cells": empty}


def import_links(path: Path, source_label: str = "manual") -> dict:
    """Import new links from a filled template. Existing URLs are skipped; nothing is overwritten."""
    init_db()
    db = get_session()
    run = ScrapingRun(module="import_manual_links", params={"file": Path(path).name, "source": source_label})
    db.add(run)
    db.commit()
    ws = load_workbook(path, read_only=True)["Enlaces"]
    rows = ws.iter_rows(values_only=True)
    header = list(next(rows))
    idx = {h: i for i, h in enumerate(header)}
    stats = {"added": 0, "already_present": 0, "rejected": 0}
    now = utcnow()
    for row in rows:
        vid = row[idx["TRI Variant ID"]]
        if vid is None:
            continue
        v = db.get(ProductVariant, int(vid))
        if v is None:
            db.add(ExtractionError(run_id=run.id, stage="import", severity="error",
                                   message=f"Unknown TRI Variant ID {vid}"))
            stats["rejected"] += 1
            continue
        existing = {l.original_url for l in v.listings}
        for col in TEMPLATE_RETAILERS:
            if col not in idx or not row[idx[col]]:
                continue
            for url in str(row[idx[col]]).splitlines():
                url = url.strip()
                if not url:
                    continue
                if url in existing:
                    stats["already_present"] += 1
                    continue
                if not url.startswith("http"):
                    db.add(ExtractionError(run_id=run.id, stage="import", severity="error", url=url,
                                           product_model=v.product.model, message=f"{col}: not a URL"))
                    stats["rejected"] += 1
                    continue
                m = identify_retailer(url)
                if m.identified_by != "domain" or m.name != col:
                    db.add(ExtractionError(run_id=run.id, stage="import", severity="error", url=url,
                                           product_model=v.product.model,
                                           message=f"URL in column '{col}' belongs to '{m.name}'; not imported"))
                    stats["rejected"] += 1
                    continue
                ret = db.scalars(select(Retailer).where(Retailer.domain == m.domain)).first()
                if ret is None:
                    ret = Retailer(name=m.name, domain=m.domain, is_official_store=m.is_official)
                    db.add(ret)
                    db.flush()
                kind = classify_link(m.name, url)
                l = RetailerListing(variant_id=v.id, retailer_id=ret.id, original_url=url, clean_url=clean_url(url),
                                    retailer_product_id=extract_retailer_product_id(m.name, url),
                                    asin=extract_asin(url), link_type=kind, found_on="manual",
                                    first_seen=now, last_seen=now)
                db.add(l)
                db.flush()
                db.add(UrlHistory(listing_id=l.id, run_id=run.id, event="added", new_value=url))
                if kind != "product":
                    db.add(ExtractionError(run_id=run.id, stage="import", severity="warning", url=url,
                                           product_model=v.product.model,
                                           message=f"{col}: imported link is not a product page ({kind})"))
                existing.add(url)
                stats["added"] += 1
    run.status, run.finished_at, run.stats = "completed", utcnow(), stats
    db.commit()
    return stats
