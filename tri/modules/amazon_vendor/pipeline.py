"""Amazon Vendor sync and access check.

    sync   : vendor reports for the last N days (default 14, Amazon restates recent days) + catalog + mapping
    check  : one small request per report type and API, to record what each account is authorised for

Logs and the access report contain only report names, statuses, error codes and row counts.
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from tri.config import settings
from tri.db.models import (AmazonCatalogItem, AmazonCatalogObservation, AmazonReportRequest, AmazonVendorMetric,
                           Retailer, RetailerListing, ScrapingRun, utcnow)
from tri.db.session import get_session, init_db
from tri.modules.amazon_vendor import catalog as cat_api
from tri.modules.amazon_vendor import reports as rep
from tri.modules.amazon_vendor.client import SpApiClient, SpApiError
from tri.modules.amazon_vendor.config import SpApiConfig, load_config
from tri.modules.amazon_vendor.mapping import Mapper

log = logging.getLogger(__name__)
ACCESS_REPORT = "amazon_spapi_access.md"


def _naive(d: datetime | None) -> str | None:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M") if d and d.tzinfo else (d.strftime("%Y-%m-%dT%H:%M") if d else None)


def store_rows(db, account: str, marketplace_id: str, spec: rep.ReportSpec, rows: list[dict], request_id: int) -> int:
    """Upsert normalised rows. Returns rows written."""
    norm = [r for r in (rep.normalise_row(x) for x in rows) if r]
    if not norm:
        return 0
    lo, hi = min(r["start_date"] for r in norm), max(r["start_date"] for r in norm)
    existing = {}
    q = select(AmazonVendorMetric).where(
        AmazonVendorMetric.account == account, AmazonVendorMetric.marketplace_id == marketplace_id,
        AmazonVendorMetric.report_type == spec.report_type, AmazonVendorMetric.distributor_view == spec.view,
        AmazonVendorMetric.selling_program == spec.program, AmazonVendorMetric.report_period == spec.period,
        AmazonVendorMetric.start_date >= lo, AmazonVendorMetric.start_date <= hi)
    for m in db.scalars(q):
        existing[(m.asin, _naive(m.start_date), _naive(m.end_date))] = m
    now = utcnow()
    seen = set()
    for r in norm:
        key = (r["asin"], _naive(r["start_date"]), _naive(r["end_date"]))
        if key in seen:
            continue
        seen.add(key)
        m = existing.get(key)
        if m is None:
            m = AmazonVendorMetric(account=account, marketplace_id=marketplace_id, report_type=spec.report_type,
                                   distributor_view=spec.view, selling_program=spec.program, report_period=spec.period,
                                   asin=r["asin"], start_date=r["start_date"], end_date=r["end_date"], first_fetched_at=now)
            db.add(m)
        for k, v in r.items():
            if k not in ("asin", "start_date", "end_date"):
                setattr(m, k, v)
        m.request_id, m.fetched_at = request_id, now
    db.commit()
    return len(seen)


def _windows(spec: rep.ReportSpec, days: int, today: date) -> list[tuple[date | None, date | None]]:
    if spec.window == "days":
        return rep.day_windows(today - timedelta(days=rep.DAY_LAG), days)
    if spec.window == "weeks":
        return [rep.last_full_week(today)]
    return [(None, None)]


def _record(db, run_id, account, mp, spec_type, options=None, start=None, end=None, key=None, **kw) -> AmazonReportRequest:
    r = AmazonReportRequest(run_id=run_id, account=account, marketplace_id=mp, report_type=spec_type, options=options,
                            report_key=key or spec_type,
                            data_start=datetime.combine(start, datetime.min.time(), timezone.utc) if start else None,
                            data_end=datetime.combine(end, datetime.max.time().replace(microsecond=0), timezone.utc) if end else None,
                            **kw)
    db.add(r)
    db.commit()
    return r


def _run_reports(db, client: SpApiClient, cfg: SpApiConfig, run_id: int, keys: list[str], days: int,
                 today: date, stats: Counter, asins: set[str]) -> None:
    acc = client.account.label
    created: list[tuple[rep.ReportSpec, AmazonReportRequest]] = []
    for key in keys:
        spec = rep.SPECS[key]
        for start, end in _windows(spec, days, today):
            body = rep.request_body(spec, cfg.marketplace_id, start, end)
            try:
                rid = rep.create_report(client, body)
            except SpApiError as exc:
                status = "unauthorised" if exc.unauthorised else "error"
                _record(db, run_id, acc, cfg.marketplace_id, spec.report_type, body.get("reportOptions"), start, end,
                        key=spec.key, status=status, http_status=exc.status, error_code=exc.code, error_message=exc.message,
                        finished_at=utcnow())
                log.warning("[%s] %s: %s (HTTP %s %s)", acc, key, status, exc.status, exc.code or "")
                stats[f"{key}:{status}"] += 1
                break  # same answer for the other windows
            req = _record(db, run_id, acc, cfg.marketplace_id, spec.report_type, body.get("reportOptions"), start, end,
                          key=spec.key, status="IN_QUEUE", report_id=rid, http_status=202)
            created.append((spec, req))
    if not created:
        return
    done = rep.wait_reports(client, [r.report_id for _, r in created])
    for spec, req in created:
        info = done.get(req.report_id, {})
        req.status = info.get("processingStatus", "UNKNOWN")
        req.finished_at = utcnow()
        try:
            if req.status == "DONE" and info.get("reportDocumentId"):
                doc = rep.download_document(client, info["reportDocumentId"])
                rows = rep.report_rows(doc)
                req.rows = rep.count_rows(doc)
                if spec.store and rows:
                    store_rows(db, acc, cfg.marketplace_id, spec, rows, req.id)
                    asins.update(str(r.get("asin")).upper() for r in rows if r.get("asin"))
            elif req.status == "FATAL":
                req.error_message = rep.fatal_reason(client, info)
        except SpApiError as exc:
            req.status, req.http_status, req.error_code, req.error_message = "error", exc.status, exc.code, exc.message
        db.commit()
        log.info("[%s] %s %s..%s: %s, rows=%s", acc, spec.key, req.data_start and req.data_start.date(),
                 req.data_end and req.data_end.date(), req.status, req.rows if req.rows is not None else "-")
        stats[f"{spec.key}:{req.status}"] += 1


def _wtb_asins(db) -> set[str]:
    q = (select(RetailerListing.asin).join(Retailer)
         .where(Retailer.name == "Amazon", RetailerListing.asin.is_not(None), RetailerListing.active.is_(True)))
    return {a.upper() for a in db.scalars(q)}


def sync_catalog(db, client: SpApiClient, cfg: SpApiConfig, asins: set[str], run_id: int | None = None) -> dict:
    mp = cfg.marketplace_id
    asins = sorted(asins)
    try:
        items, missing = cat_api.fetch_items(client, mp, asins)
    except SpApiError as exc:
        _record(db, run_id, client.account.label, mp, "API:searchCatalogItems",
                status="unauthorised" if exc.unauthorised else "error", http_status=exc.status,
                error_code=exc.code, error_message=exc.message, finished_at=utcnow())
        return {"catalog": "unauthorised" if exc.unauthorised else "error", "http_status": exc.status}
    _record(db, run_id, client.account.label, mp, "API:searchCatalogItems", status="DONE", http_status=200,
            rows=len(items), finished_at=utcnow())
    mapper = Mapper(db)
    existing = {i.asin: i for i in db.scalars(select(AmazonCatalogItem).where(AmazonCatalogItem.marketplace_id == mp))}
    now, methods = utcnow(), Counter()
    for asin in asins:
        it = existing.get(asin)
        if it is None:
            it = AmazonCatalogItem(marketplace_id=mp, asin=asin, first_seen=now)
            db.add(it)
        it.last_seen = now
        if asin in items:
            parsed = cat_api.parse_item(items[asin], mp)
            ranks = parsed.pop("sales_ranks")
            for k, v in parsed.items():
                setattr(it, k, v)
            it.status, it.status_detail, it.raw, it.fetched_at = "ok", None, items[asin], now
            db.add(AmazonCatalogObservation(marketplace_id=mp, asin=asin, observed_at=now, title=parsed["title"],
                                            image_count=parsed["image_count"], bullet_count=parsed["bullet_count"],
                                            sales_rank=parsed["sales_rank"],
                                            sales_rank_category=parsed["sales_rank_category"], sales_ranks=ranks))
        else:
            it.status, it.status_detail = "not_found", "Catalog Items API no devolvió el ASIN en este marketplace"
            parsed = None
        if it.mapping_method != "manual" or asin in mapper.manual:
            res = mapper.map(asin, parsed if parsed else ({"title": it.title, "model_number": it.model_number,
                                                            "part_number": it.part_number, "eans": it.eans,
                                                            "package_quantity": it.package_quantity} if it.title else None))
            for k, v in res.items():
                setattr(it, k, v)
        methods[it.mapping_method] += 1
    db.commit()
    return {"catalog_items": len(items), "not_found": len(missing), "mapping": dict(methods)}


def check_pricing(db, client: SpApiClient, cfg: SpApiConfig, asin: str, run_id: int) -> str:
    """Product Pricing API is a seller API; recorded so the access report says whether it works here."""
    try:
        client.request("getItemOffers", "GET", f"/products/pricing/v0/items/{asin}/offers",
                       params={"MarketplaceId": cfg.marketplace_id, "ItemCondition": "New"})
        status, kw = "DONE", {"http_status": 200}
    except SpApiError as exc:
        status = "unauthorised" if exc.unauthorised else "error"
        kw = {"http_status": exc.status, "error_code": exc.code, "error_message": exc.message}
    _record(db, run_id, client.account.label, cfg.marketplace_id, "API:getItemOffers", status=status,
            finished_at=utcnow(), **kw)
    return status


def run(mode: str = "sync", days: int = 14, only_accounts: list[str] | None = None,
        keys: list[str] | None = None, catalog: bool = True, today: date | None = None) -> dict:
    cfg = load_config()
    init_db()
    db = get_session()
    today = today or datetime.now(timezone.utc).date()
    keys = keys or (rep.CHECK_KEYS if mode == "check" else rep.SYNC_KEYS)
    days = 1 if mode == "check" else days
    run = ScrapingRun(module="amazon_vendor", params={"mode": mode, "days": days, "reports": keys,
                                                      "accounts": [a.label for a in cfg.accounts]})
    db.add(run)
    db.commit()
    stats, out, asins = Counter(), {"mode": mode, "marketplace_id": cfg.marketplace_id, "accounts": {}}, set()
    catalog_client = None
    for account in cfg.accounts:
        if only_accounts and account.label not in only_accounts:
            continue
        client = SpApiClient(cfg, account)
        try:
            client.access_token()
        except SpApiError as exc:
            _record(db, run.id, account.label, cfg.marketplace_id, "LWA_TOKEN", status="auth_failed",
                    http_status=exc.status, error_code=exc.code, error_message=exc.message, finished_at=utcnow())
            log.error("[%s] login (LWA) failed: HTTP %s %s", account.label, exc.status, exc.code or "")
            out["accounts"][account.label] = "auth_failed"
            continue
        out["accounts"][account.label] = "auth_ok"
        catalog_client = catalog_client or client
        _run_reports(db, client, cfg, run.id, keys, days, today, stats, asins)
    if catalog and catalog_client:
        all_asins = asins | _wtb_asins(db) | {a for a in db.scalars(select(AmazonVendorMetric.asin).distinct())}
        out["catalog"] = sync_catalog(db, catalog_client, cfg, all_asins, run.id)
        if mode == "check" and all_asins:
            out["pricing_api"] = check_pricing(db, catalog_client, cfg, sorted(all_asins)[0], run.id)
    run.finished_at = utcnow()
    run.status = "completed" if any(v == "auth_ok" for v in out["accounts"].values()) else "failed"
    out["reports"] = dict(stats)
    run.stats = out
    db.commit()
    out["access_report"] = write_access_report(db, run.id, cfg)
    db.close()
    return out


API_LABELS = {"API:searchCatalogItems": "Catalog Items API", "API:getItemOffers": "Product Pricing API (ofertas)",
              "LWA_TOKEN": "Login (LWA)"}
STATUS_ES = {"DONE": "✅ autorizado, con datos", "FATAL": "⚠️ autorizado, Amazon no generó el informe",
             "CANCELLED": "⚠️ autorizado, sin datos en el periodo", "TIMEOUT": "⏳ autorizado, no terminó a tiempo",
             "unauthorised": "⛔ sin permiso", "auth_failed": "⛔ login fallido", "error": "❌ error"}


def write_access_report(db, run_id: int, cfg: SpApiConfig, path: Path | None = None) -> str:
    """Markdown of what each account is authorised for. Only names, statuses, error codes and counts."""
    reqs = list(db.scalars(select(AmazonReportRequest).where(AmazonReportRequest.run_id == run_id)
                           .order_by(AmazonReportRequest.account, AmazonReportRequest.id)))
    labels = {k: s.label for k, s in rep.SPECS.items()}
    labels.update(API_LABELS)
    lines = [f"# Amazon SP-API: acceso por cuenta", "",
             f"Generado: {utcnow().isoformat()} UTC · marketplace {cfg.marketplace_id} · región {cfg.region}", "",
             "Solo nombres de informe, estado y número de filas. Ningún dato comercial ni credencial.", "",
             "| Cuenta | Informe / API | Tipo | Estado | Filas | Detalle |", "|---|---|---|---|---|---|"]
    seen = set()
    for r in reqs:
        view = (r.options or {}).get("distributorView", "")
        key = (r.account, r.report_key)
        if key in seen and r.status == "DONE":
            continue
        seen.add(key)
        detail = " ".join(x for x in [f"HTTP {r.http_status}" if r.http_status and r.http_status >= 400 else "",
                                      r.error_code or "", (r.error_message or "")[:160]] if x).replace("|", "/").replace("\n", " ")
        lines.append(f"| {r.account} | {labels.get(r.report_key, r.report_key)} | `{r.report_type}`"
                     f"{' ' + view if view else ''} | {STATUS_ES.get(r.status, r.status)} | "
                     f"{r.rows if r.rows is not None else '—'} | {detail or '—'} |")
    out = path or (settings.exports_dir / ACCESS_REPORT)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)


def write_config_error(message: str, path: Path | None = None) -> str:
    """Access report when the credentials could not be read: says which setting failed, never a value."""
    import os
    from tri.modules.amazon_vendor.config import TOKEN_PREFIX
    names = ["SPAPI_CLIENT_ID", "SPAPI_CLIENT_SECRET", "SP_API_REGION", "SPAPI_MARKETPLACE"]
    present = {n: bool(os.environ.get(n, "").strip()) for n in names}
    tokens = sorted(k for k, v in os.environ.items() if k.startswith(TOKEN_PREFIX) and v.strip())
    lines = ["# Amazon SP-API: acceso por cuenta", "", f"Generado: {utcnow().isoformat()} UTC", "",
             f"**No se pudo leer la configuración:** {message}", "",
             "| Variable | ¿Llega al job? |", "|---|---|"]
    lines += [f"| `{n}` | {'sí' if ok else 'no'} |" for n, ok in present.items()]
    lines.append(f"| `{TOKEN_PREFIX}*` | {', '.join('`' + t + '`' for t in tokens) or 'ninguna'} |")
    out = path or (settings.exports_dir / ACCESS_REPORT)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)
