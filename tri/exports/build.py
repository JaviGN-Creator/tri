"""Excel, JSON, CSV and Markdown report exports built from the database (never from scraped HTML)."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from tri.config import settings
from tri.db.session import get_session, init_db
from tri.exports.data import STATUS_ES, load, retailer_stats

XLSX_NAME = "TP-Link_ES_Product_Catalogue_WTB.xlsx"
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color="1F3A5F")
LINK_FONT = Font(color="0563C1", underline="single")
THIN = Border(bottom=Side(style="thin", color="D9D9D9"))
FILLS = {
    "green": PatternFill("solid", fgColor="E2F0D9"), "amber": PatternFill("solid", fgColor="FFF2CC"),
    "red": PatternFill("solid", fgColor="F8CBAD"), "grey": PatternFill("solid", fgColor="EDEDED"),
}

WTB_COLUMNS = [
    ("Brand", "brand", 11), ("Category", "category", 22), ("Subcategory", "subcategory", 22),
    ("Model", "model", 20), ("Variant", "variant", 14), ("Product Name", "product_name", 45),
    ("Official Product URL", "official_product_url", 40), ("Image URL", "image_url", 40),
    ("Retailer", "retailer", 18), ("Original WTB URL", "original_wtb_url", 50),
    ("Final Destination URL", "final_destination_url", 50), ("Retailer Product ID", "retailer_product_id", 22),
    ("Link Status", "link_status", 26), ("Last Checked", "last_checked", 20),
    # extra columns (after the requested ones)
    ("Link Type", "link_type_es", 14), ("ASIN", "asin", 13), ("HW Version", "hardware_version", 11),
    ("Official Variant ID", "source_variant_id", 12), ("Fuente del enlace", "found_on_es", 22),
    ("Modelo en la web", "web_model", 18), ("Equivalente retail de", "retail_equivalent_of", 18),
    ("Evidencia (búsqueda / manual)", "source_note", 50),
]
URL_KEYS = {"official_product_url", "image_url", "original_wtb_url", "final_destination_url", "variant_official_url"}


def _header(ws, cols, row=1):
    for i, (title, _, width) in enumerate(cols, 1):
        c = ws.cell(row=row, column=i, value=title)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[row].height = 30
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def _put(ws, r, c, value, key=None):
    cell = ws.cell(row=r, column=c, value=value)
    if key in URL_KEYS and isinstance(value, str) and value.startswith("http") and len(value) < 2000:
        cell.hyperlink = value
        cell.font = LINK_FONT
    return cell


def _table(ws, name, ncols, nrows, first_row=1):
    if nrows < 1:
        ws.auto_filter.ref = f"A{first_row}:{get_column_letter(ncols)}{first_row}"
        return
    ref = f"A{first_row}:{get_column_letter(ncols)}{first_row + nrows}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(t)


def _status_formatting(ws, col_letter, first, last):
    rng = f"{col_letter}{first}:{col_letter}{last}"
    for text, fill in (("Verificado", "green"), ("Sin enlaces", "grey"), ("Roto", "red"), ("Error", "red"),
                       ("No verificable", "amber"), ("No verificado", "amber"), ("Redirige", "amber"),
                       ("Sin verificar", "grey")):
        ws.conditional_formatting.add(rng, FormulaRule(
            formula=[f'ISNUMBER(SEARCH("{text}",{col_letter}{first}))'], fill=FILLS[fill]))


def _wtb_sheet(wb, title, variants):
    ws = wb.create_sheet(title)
    _header(ws, WTB_COLUMNS)
    r = 1
    for v in variants:
        rows = v["listings"] or [None]
        for l in rows:
            r += 1
            src = l if l else dict(
                v, official_product_url=v["variant_official_url"] or v["official_product_url"],
                image_url=v["variant_image_url"], retailer=None, original_wtb_url=None,
                final_destination_url=None, retailer_product_id=None,
                link_status="Sin enlaces en la web oficial" if v["wtb_status"] == "no_links" else
                "Fallo de extracción", last_checked=v["extracted_at"], link_type_es=None, asin=None, found_on=None)
            for c, (_, key, _) in enumerate(WTB_COLUMNS, 1):
                _put(ws, r, c, src.get(key), key)
    status_col = get_column_letter([k for _, k, _ in WTB_COLUMNS].index("link_status") + 1)
    _status_formatting(ws, status_col, 2, max(r, 2))
    _table(ws, title.replace(" ", ""), len(WTB_COLUMNS), r - 1)
    return r - 1


def _summary(wb, data, stats_by_section):
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "TP-Link España · Catálogo oficial y Dónde comprar"
    ws["A1"].font = TITLE_FONT
    lr, lv = data["last_run"], data["last_verify"]
    products = data["products"]
    variants = data["variants"]
    with_links = [v for v in variants if v["listing_count"]]
    prod_with = {v["product_id"] for v in with_links}
    cats = {(v["section"], v["category"]) for v in variants}
    subcats = {(v["section"], v["category"], v["subcategory"]) for v in variants if v["subcategory"]}
    errs = data["errors"]
    sev = Counter(e.severity for e in errs)
    st = Counter(l["verification_status"] for l in data["listings"])
    rows = [
        ("Fuentes", "https://www.tp-link.com/es/ (menús Redes y Hogar Inteligente) · https://www.mercusys.com/es/ (menú Productos)"),
        ("Última actualización Mercusys (UTC)", (data["last_mercusys"].finished_at or data["last_mercusys"].started_at).strftime("%Y-%m-%d %H:%M") if data.get("last_mercusys") else "No ejecutada"),
        ("Última actualización (UTC)", (lr.finished_at or lr.started_at).strftime("%Y-%m-%d %H:%M") if lr else None),
        ("Última verificación de enlaces (UTC)", (lv.finished_at or lv.started_at).strftime("%Y-%m-%d %H:%M") if lv else "No ejecutada"),
        ("Estado de la ejecución", lr.status if lr else None),
        (None, None),
        ("Total productos (modelos)", len(products)),
        ("Total variantes (modelo + pack)", len(variants)),
        ("Total categorías", len(cats)),
        ("Total subcategorías", len(subcats)),
        ("Total enlaces de tiendas", len(data["listings"])),
        ("Tiendas distintas", len({l["retailer"] for l in data["listings"]})),
        ("Productos con enlaces", len(prod_with)),
        ("Productos sin enlaces", len(products) - len(prod_with)),
        ("Variantes con enlaces", len(with_links)),
        ("Variantes sin enlaces", len(variants) - len(with_links)),
        ("Enlaces de la web oficial", sum(1 for l in data["listings"] if l["found_on"] in ("detail", "listing", "both"))),
        ("Enlaces encontrados por búsqueda web (no oficiales)", sum(1 for l in data["listings"] if l["found_on"] == "search")),
        ("Enlaces añadidos a mano", sum(1 for l in data["listings"] if l["found_on"] == "manual")),
        ("Variantes cuyo único enlace viene de búsqueda web",
         sum(1 for v in with_links if all(l["found_on"] == "search" for l in v["listings"]))),
        ("Productos excluidos (EOL / ya no listados)", len(data["excluded"])),
        (None, None),
        ("Errores de extracción", sev.get("error", 0)),
        ("Avisos", sev.get("warning", 0)),
        ("Notas informativas", sev.get("info", 0)),
        (None, None),
    ] + [(f"Enlaces · {STATUS_ES[k]}", st.get(k, 0)) for k in STATUS_ES if st.get(k)]
    r = 3
    for k, v in rows:
        if k:
            ws.cell(row=r, column=1, value=k).font = Font(bold=True)
            ws.cell(row=r, column=2, value=v)
        r += 1
    r += 1
    hdr = ["Sección", "Productos", "Variantes", "Enlaces", "Productos sin enlaces"]
    for i, h in enumerate(hdr, 1):
        c = ws.cell(row=r, column=i, value=h)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    for sec, s in stats_by_section.items():
        r += 1
        for i, v in enumerate([sec, s["products"], s["variants"], s["listings"], s["products_without"]], 1):
            ws.cell(row=r, column=i, value=v)
    r += 2
    hdr = ["Sección", "Categoría", "Productos", "Variantes", "Enlaces"]
    for i, h in enumerate(hdr, 1):
        c = ws.cell(row=r, column=i, value=h)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    agg = defaultdict(lambda: [set(), 0, 0])
    for v in variants:
        a = agg[(v["section"], v["category"])]
        a[0].add(v["product_id"]); a[1] += 1; a[2] += v["listing_count"]
    for (sec, cat), a in sorted(agg.items()):
        r += 1
        for i, val in enumerate([sec, cat, len(a[0]), a[1], a[2]], 1):
            ws.cell(row=r, column=i, value=val)
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 55
    for col in "CDE":
        ws.column_dimensions[col].width = 14


def _product_master(wb, data):
    """One row per product + pack. Retail remodels (TC70...) are merged into their equivalent (Tapo C200)."""
    ws = wb.create_sheet("Product Master")
    rstats = retailer_stats(data)
    retailers = [r["retailer"] for r in rstats]
    groups: "dict[tuple, list]" = {}
    for v in data["variants"]:
        key = (v["canonical_product_id"], v["pack_size"], None) if v["retail_equivalent_of"] else \
            (v["canonical_product_id"], v["pack_size"], v["source_variant_id"])
        groups.setdefault(key, []).append(v)
    # attach remodel rows to the canonical group with the same pack size when it exists
    merged: "dict[tuple, list]" = {}
    for key, vs in groups.items():
        if all(v["retail_equivalent_of"] for v in vs):
            cands = [k for k in groups if k[0] == key[0] and k[1] == key[1]
                     and not all(x["retail_equivalent_of"] for x in groups[k])]
            cands.sort(key=lambda k: -sum(x["listing_count"] for x in groups[k]))
            target = cands[0] if cands else None
            if target:
                merged.setdefault(target, []).extend(vs)
                continue
        merged.setdefault(key, []).extend(vs)
    base = [("Brand", "brand", 11), ("Section", "section", 12), ("Category", "category", 22),
            ("Subcategory", "subcategory", 22), ("Model", "model", 20), ("Variant", "variant", 14),
            ("HW Version", "hardware_version", 11), ("Product Name", "product_name", 45),
            ("Official Product URL", "variant_official_url", 40), ("Image URL", "variant_image_url", 40),
            ("Status", "product_status", 9), ("Site Tags", "site_tags", 14),
            ("Modelos retail equivalentes", "retail_models", 20), ("URL modelo retail", "retail_urls", 40),
            ("WTB Status", "wtb_status", 11), ("# Retailers", "retailer_count", 10)]
    cols = base + [(r, None, 40) for r in retailers]
    _header(ws, cols)
    r = 1
    for key, vs in merged.items():
        main = next((v for v in vs if not v["retail_equivalent_of"]), vs[0])
        remodels = [v for v in vs if v["retail_equivalent_of"]]
        row = dict(main)
        row["retail_models"] = ", ".join(sorted({v["web_model"] for v in remodels})) or None
        row["retail_urls"] = "\n".join(v["variant_official_url"] for v in remodels) or None
        listings = [l for v in vs for l in v["listings"]]
        row["retailer_count"] = len({l["retailer"] for l in listings})
        row["wtb_status"] = "has_links" if listings else main["wtb_status"]
        r += 1
        for c, (_, k, _) in enumerate(base, 1):
            _put(ws, r, c, row.get(k), "official_product_url" if k in ("variant_official_url", "variant_image_url",
                                                                         "retail_urls") else k)
        by_ret = defaultdict(list)
        for l in listings:
            label = f"[{l['web_model']}] " if remodels else ""
            by_ret[l["retailer"]].append((label + l["original_wtb_url"], l["original_wtb_url"]))
        for j, ret in enumerate(retailers, len(base) + 1):
            items = by_ret.get(ret)
            if items:
                cell = _put(ws, r, j, "\n".join(t for t, _ in items), None)
                cell.hyperlink, cell.font = items[0][1], LINK_FONT
    cnt_col = get_column_letter(len(base))
    ws.conditional_formatting.add(f"{cnt_col}2:{cnt_col}{max(r, 2)}",
                                  CellIsRule(operator="equal", formula=["0"], fill=FILLS["red"]))
    _table(ws, "ProductMaster", len(cols), r - 1)
    return r - 1


def _retailers(wb, data):
    ws = wb.create_sheet("Retailers")
    rs = retailer_stats(data)
    cols = [("Retailer", "retailer", 22), ("Domain", "domain", 24), ("Official Store", "official_store", 10),
            ("Identified By", "identified_by", 12), ("Listings", "listings", 10), ("Products", "products", 10),
            ("Variants", "variants", 10), ("Variant Coverage", "variant_coverage", 12),
            ("Product Links", "product_links", 10), ("Generic Links", "generic_links", 10)] + \
           [(STATUS_ES[k], f"st_{k}", 14) for k in STATUS_ES]
    _header(ws, cols)
    for i, row in enumerate(rs, 2):
        for c, (_, key, _) in enumerate(cols, 1):
            cell = ws.cell(row=i, column=c, value=("Sí" if row[key] else "No") if key == "official_store" else row[key])
            if key == "variant_coverage":
                cell.number_format = "0.0%"
    _table(ws, "Retailers", len(cols), len(rs))


def _errors(wb, data):
    ws = wb.create_sheet("Errors & Missing Data")
    cols = [("Type", None, 16), ("Severity", None, 10), ("Stage", None, 12), ("Model", None, 20),
            ("Variant", None, 14), ("URL", None, 60), ("Message", None, 80), ("Date (UTC)", None, 18)]
    _header(ws, cols)
    rows = []
    has_subcats = {(v["section"], v["category"]) for v in data["variants"] if v["subcategory"]}
    for e in data["errors"]:
        rows.append(("Extracción" if e.stage != "verify" else "Verificación", e.severity, e.stage,
                     e.product_model, None, e.url, e.message, e.created_at.strftime("%Y-%m-%d %H:%M")))
    for v in data["variants"]:
        url = v["variant_official_url"] or v["official_product_url"]
        if v["wtb_status"] == "no_links":
            rows.append(("Dato ausente", "info", "wtb", v["web_model"], v["variant"], url,
                         "La web oficial no publica enlaces de Dónde comprar para esta variante", None))
        if v["wtb_status"] == "failed":
            rows.append(("Dato ausente", "error", "wtb", v["web_model"], v["variant"], url,
                         "No se pudo leer el Dónde comprar (fallo de extracción, no implica ausencia)", None))
        for k, label in (("image_url", "imagen"), ("product_name", "nombre"), ("subcategory", "subcategoría")):
            if k == "subcategory" and (v["section"], v["category"]) not in has_subcats:
                continue   # the menu has no subcategories for this category: nothing is missing
            if not v.get(k):
                rows.append(("Dato ausente", "info", "data_quality", v["web_model"], v["variant"], url,
                             f"Sin {label} en la web oficial", None))
        for l in v["listings"]:
            if l["link_type"] != "product":
                rows.append(("Enlace genérico", "warning", "wtb", v["web_model"], v["variant"], l["original_wtb_url"],
                             f"{l['retailer']}: el enlace no apunta a una ficha de producto ({l['link_type_es']})", None))
            if l["verification_status"] != "verified":
                rows.append(("URL no resuelta", "warning", "verify", v["web_model"], v["variant"], l["original_wtb_url"],
                             f"{l['retailer']}: {l['link_status']}", l["last_checked"]))
    # de-duplicate (verify errors are also listed as unresolved URLs)
    seen, uniq = set(), []
    for row in rows:
        k = (row[0] if row[0] != "Verificación" else "URL no resuelta", row[3], row[5], row[6].split(":")[0])
        if row[0] == "Verificación":
            continue
        if k in seen:
            continue
        seen.add(k)
        uniq.append(row)
    for i, row in enumerate(uniq, 2):
        for c, val in enumerate(row, 1):
            _put(ws, i, c, val, "original_wtb_url" if c == 6 else None)
    for txt, fill in (("error", "red"), ("warning", "amber"), ("info", "grey")):
        ws.conditional_formatting.add(f"B2:B{max(len(uniq) + 1, 2)}", CellIsRule(
            operator="equal", formula=[f'"{txt}"'], fill=FILLS[fill]))
    _table(ws, "Errors", len(cols), len(uniq))
    return uniq


def _section_stats(data):
    out = {}
    for sec in ("Redes", "Smart Home"):
        vs = [v for v in data["variants"] if v["section"] == sec]
        prods = {v["product_id"] for v in vs}
        withl = {v["product_id"] for v in vs if v["listing_count"]}
        out[sec] = {"products": len(prods), "variants": len(vs), "listings": sum(v["listing_count"] for v in vs),
                    "products_without": len(prods - withl)}
    return out


def export_all(out_dir: Path | None = None) -> dict:
    init_db()
    db = get_session()
    data = load(db)
    out = Path(out_dir or settings.exports_dir)
    out.mkdir(parents=True, exist_ok=True)
    stats_sec = _section_stats(data)

    wb = Workbook()
    _summary(wb, data, stats_sec)
    n_redes = _wtb_sheet(wb, "Redes", [v for v in data["variants"] if v["section"] == "Redes"])
    n_sh = _wtb_sheet(wb, "Smart Home", [v for v in data["variants"] if v["section"] == "Smart Home"])
    n_pm = _product_master(wb, data)
    _retailers(wb, data)
    err_rows = _errors(wb, data)
    xlsx = out / XLSX_NAME
    wb.save(xlsx)

    # JSON (nested) and CSV (flat)
    gen = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    payload = {"generated_at": gen, "source": "https://www.tp-link.com/es/",
               "summary": stats_sec, "variants": data["variants"]}
    (out / "tplink_es_catalogue_wtb.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    vcols = [k for k in data["variants"][0].keys() if k != "listings"] if data["variants"] else []
    with open(out / "tplink_es_products.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=vcols, extrasaction="ignore")
        w.writeheader()
        w.writerows(data["variants"])
    lcols = list(data["listings"][0].keys()) if data["listings"] else []
    with open(out / "tplink_es_retailer_listings.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=lcols)
        w.writeheader()
        w.writerows(data["listings"])
    with open(out / "tplink_es_errors_missing_data.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["type", "severity", "stage", "model", "variant", "url", "message", "date_utc"])
        w.writerows(err_rows)
    from tri.exports.reports import write_reports
    reports = write_reports(data, stats_sec, err_rows, out)
    from tri.exports.web import export_web
    web = export_web()
    return {"web": web, "xlsx": str(xlsx), "rows_redes": n_redes, "rows_smart_home": n_sh,
            "variants": len(data["variants"]), "product_master_rows": n_pm, "listings": len(data["listings"]),
            "error_rows": len(err_rows), "reports": reports}
