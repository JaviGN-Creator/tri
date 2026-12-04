"""TRI command line.

    python -m tri.cli init-db
    python -m tri.cli scrape-catalogue [--only "Tapo C200,Tapo C260"] [--resume]
    python -m tri.cli scrape-mercusys [--only "Halo H60X"]
    python -m tri.cli verify-links [--limit N] [--retailer Amazon]
    python -m tri.cli links-template   # Excel to fill in missing links
    python -m tri.cli import-links <file.xlsx>
    python -m tri.cli import-search-links [file.csv]   # links found by web search (source: search)
    python -m tri.cli observe-pages [--retailer Alcampo] [--limit N]   # price, reviews, content per listing
    python -m tri.cli data-gaps        # what each scorecard pillar is missing, per retailer
    python -m tri.cli export
    python -m tri.cli export-web       # data snapshot for the web platform (web/data/catalogue.json)
    python -m tri.cli export-images    # product thumbnails from the official sites (web/img/products/)
    python -m tri.cli amazon-pages [--limit 80] [--asins B0..,B0..] [--headed]   # Amazon.es pages (run in Spain)
    python -m tri.cli amazon-check     # which SP-API vendor reports each account may use (needs SPAPI_* env)
    python -m tri.cli amazon-sync [--days 14] [--reports sales_manufacturing,traffic] [--no-catalog]
    python -m tri.cli run-all          # scrape + verify + export (used by the scheduled job)
    python -m tri.cli copy-db [--source sqlite:///data/tri.db]   # copy data into TRI_DATABASE_URL (Supabase)
    python -m tri.cli apply-sql supabase/web_access.sql          # run a SQL script on TRI_DATABASE_URL
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from tri.config import settings


def _setup_logging(verbose: bool) -> None:
    settings.exports_dir.mkdir(parents=True, exist_ok=True)
    (settings.cache_dir.parent).mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(settings.cache_dir.parent / "tri.log", encoding="utf-8")],
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tri")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    s = sub.add_parser("scrape-catalogue")
    s.add_argument("--only", help="Comma separated models to restrict the run (validation)")
    s.add_argument("--resume", action="store_true")
    m = sub.add_parser("scrape-mercusys")
    m.add_argument("--only", help="Comma separated models to restrict the run (validation)")
    v = sub.add_parser("verify-links")
    v.add_argument("--limit", type=int)
    v.add_argument("--retailer")
    v.add_argument("--recheck", action="store_true", help="Also re-check links verified before")
    op = sub.add_parser("observe-pages", help="Price, availability, reviews and content of retailer pages")
    op.add_argument("--retailer")
    op.add_argument("--limit", type=int)
    op.add_argument("--only", help="Comma separated models")
    sub.add_parser("data-gaps", help="Scorecard data coverage per retailer and pillar (CSV + Markdown)")
    sub.add_parser("export")
    sub.add_parser("export-web", help="Data snapshot for the web platform (local mode)")
    ei = sub.add_parser("export-images", help="Product thumbnails for the web platform")
    ei.add_argument("--limit", type=int)
    t = sub.add_parser("links-template", help="Excel template to fill in missing WTB links")
    t.add_argument("--out", default="exports/TRI_plantilla_enlaces_faltantes.xlsx")
    im = sub.add_parser("import-links", help="Import a filled links template (source: manual)")
    im.add_argument("file")
    sl = sub.add_parser("import-search-links", help="Import links found by web search (source: search)")
    sl.add_argument("file", nargs="?")
    sl.add_argument("--no-check", action="store_true", help="Do not request the pages")
    sub.add_parser("amazon-check", help="Amazon SP-API: record which vendor reports/APIs each account may use")
    az = sub.add_parser("amazon-sync", help="Amazon SP-API: vendor reports + catalog, mapped to the Product Master")
    az.add_argument("--days", type=int, default=14, help="Days of daily reports to (re)load, up to 1460")
    az.add_argument("--reports", help="Comma separated report keys (default: all sync reports)")
    az.add_argument("--account", help="Comma separated account labels (default: all)")
    az.add_argument("--no-catalog", action="store_true")
    ap_ = sub.add_parser("amazon-pages", help="Amazon.es product pages: price, Buy Box, sellers, content, reviews")
    ap_.add_argument("--limit", type=int, default=80, help="products per run (default 80)")
    ap_.add_argument("--asins", help="only these ASINs, comma-separated")
    ap_.add_argument("--headed", action="store_true", help="show the browser window")
    ap_.add_argument("--channel", help="browser channel, e.g. msedge or chrome (default: Playwright Chromium)")
    ap_.add_argument("--no-offers", action="store_true", help="do not open the 'Otros vendedores' panel")
    ap_.add_argument("--min-delay", type=float, default=25)
    ap_.add_argument("--max-delay", type=float, default=60)
    ap_.add_argument("--allow-local-db", action="store_true", help="write to data/tri.db (development only)")
    cd = sub.add_parser("copy-db", help="Copy every table into TRI_DATABASE_URL (additive, never overwrites)")
    cd.add_argument("--source", default=None, help="source database URL (default: data/tri.db)")
    sub.add_parser("db-check", help="Explain whether TRI_DATABASE_URL connects (never prints secrets)")
    asq = sub.add_parser("apply-sql", help="Run a SQL script (e.g. supabase/web_access.sql) on TRI_DATABASE_URL")
    asq.add_argument("file")
    ra = sub.add_parser("run-all")
    ra.add_argument("--no-verify", action="store_true")
    a = ap.parse_args(argv)
    _setup_logging(a.verbose)

    if a.cmd == "init-db":
        from tri.db.session import init_db
        init_db()
        print("Database ready:", settings.database_url.split("@")[-1])
    elif a.cmd == "copy-db":
        from tri.config import ROOT
        from tri.db.copy import copy_database
        from tri.db.session import init_db
        source = a.source or f"sqlite:///{ROOT / 'data' / 'tri.db'}"
        if source == settings.database_url:
            print("copy-db: source and target are the same database (set TRI_DATABASE_URL)")
            return 2
        stats = copy_database(source, init_db())
        print(json.dumps(stats, indent=2))
    elif a.cmd == "db-check":
        import os
        from tri.db.check import check_database
        ok, lines = check_database(os.environ.get("TRI_DATABASE_URL", ""))
        for line in lines:
            print(("::error::" + line[7:]) if line.startswith("ERROR: ") and os.environ.get("GITHUB_ACTIONS") else line)
        return 0 if ok else 1
    elif a.cmd == "apply-sql":
        from tri.db.copy import apply_sql_file
        from tri.db.session import get_engine
        apply_sql_file(get_engine(), a.file)
        print("Applied:", a.file)
    elif a.cmd in ("scrape-catalogue", "run-all"):
        from tri.modules.catalogue_tplink_es.pipeline import CataloguePipeline
        only = [m.strip() for m in a.only.split(",")] if getattr(a, "only", None) else None
        stats = CataloguePipeline(only_models=only, resume=getattr(a, "resume", False)).run_all()
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        if a.cmd == "run-all":
            from tri.modules.catalogue_mercusys_es.pipeline import MercusysPipeline
            print(json.dumps(MercusysPipeline().run_all(), indent=2, ensure_ascii=False))
            if not a.no_verify:
                from tri.modules.catalogue_tplink_es.verify import verify_links
                print(json.dumps(verify_links(), indent=2))
            from tri.modules.retail_pages.pipeline import observe_listings
            print(json.dumps(observe_listings(), indent=2, ensure_ascii=False))
            from tri.modules.retail_pages.coverage import export_data_gaps
            print(json.dumps(export_data_gaps(), indent=2, ensure_ascii=False))
            from tri.exports.build import export_all
            print(json.dumps(export_all(), indent=2, ensure_ascii=False))
            from tri.exports.images import export_images
            print(json.dumps(export_images(), indent=2, ensure_ascii=False))
    elif a.cmd == "amazon-pages":
        from tri.modules.amazon_pages.pipeline import LocalDatabaseRefused, observe
        try:
            stats = observe(limit=a.limit, only=a.asins.split(",") if a.asins else None, headless=not a.headed,
                            offers=not a.no_offers, delay=(a.min_delay, max(a.min_delay, a.max_delay)),
                            allow_local_db=a.allow_local_db, channel=a.channel)
        except LocalDatabaseRefused as e:
            print(e)
            return 2
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        return 3 if stats["captcha"] else 0
    elif a.cmd in ("amazon-check", "amazon-sync"):
        from tri.modules.amazon_vendor.config import ConfigError
        from tri.modules.amazon_vendor.pipeline import run as amazon_run
        try:
            if a.cmd == "amazon-check":
                res = amazon_run(mode="check")
            else:
                res = amazon_run(mode="sync", days=a.days, catalog=not a.no_catalog,
                                 keys=[x.strip() for x in a.reports.split(",")] if a.reports else None,
                                 only_accounts=[x.strip().lower() for x in a.account.split(",")] if a.account else None)
        except ConfigError as exc:
            from tri.modules.amazon_vendor.pipeline import write_config_error
            print(f"Amazon SP-API not configured: {exc}")
            write_config_error(str(exc))
            return 2
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if any(v == "auth_ok" for v in res["accounts"].values()) else 1
    elif a.cmd == "scrape-mercusys":
        from tri.modules.catalogue_mercusys_es.pipeline import MercusysPipeline
        only = [x.strip() for x in a.only.split(",")] if a.only else None
        print(json.dumps(MercusysPipeline(only_models=only).run_all(), indent=2, ensure_ascii=False))
    elif a.cmd == "verify-links":
        from tri.modules.catalogue_tplink_es.verify import verify_links
        print(json.dumps(verify_links(limit=a.limit, retailer=a.retailer, recheck=a.recheck), indent=2))
    elif a.cmd == "links-template":
        from pathlib import Path
        from tri.imports.manual_links import build_template
        print(json.dumps(build_template(Path(a.out)), indent=2))
    elif a.cmd == "import-links":
        from pathlib import Path
        from tri.imports.manual_links import import_links
        print(json.dumps(import_links(Path(a.file)), indent=2))
    elif a.cmd == "import-search-links":
        from pathlib import Path
        from tri.imports.search_links import DEFAULT_FILE, import_search_links
        print(json.dumps(import_search_links(Path(a.file) if a.file else DEFAULT_FILE,
                                             check_pages=not a.no_check), indent=2))
    elif a.cmd == "observe-pages":
        from tri.modules.retail_pages.pipeline import observe_listings
        only = [x.strip() for x in a.only.split(",")] if a.only else None
        print(json.dumps(observe_listings(retailer=a.retailer, limit=a.limit, only_models=only), indent=2, ensure_ascii=False))
    elif a.cmd == "data-gaps":
        from tri.modules.retail_pages.coverage import export_data_gaps
        print(json.dumps(export_data_gaps(), indent=2, ensure_ascii=False))
    elif a.cmd == "export":
        from tri.exports.build import export_all
        print(json.dumps(export_all(), indent=2, ensure_ascii=False))
    elif a.cmd == "export-web":
        from tri.exports.web import export_web
        print(json.dumps(export_web(), indent=2, ensure_ascii=False))
    elif a.cmd == "export-images":
        from tri.exports.images import export_images
        print(json.dumps(export_images(limit=a.limit), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
