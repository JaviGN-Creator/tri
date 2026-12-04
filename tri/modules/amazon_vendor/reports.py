"""Vendor report definitions, request lifecycle (create -> poll -> download) and row parsing."""
from __future__ import annotations

import gzip
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from tri.modules.amazon_vendor.client import SpApiClient, SpApiError

log = logging.getLogger(__name__)
REPORTS_PATH = "/reports/2021-06-30"


@dataclass(frozen=True)
class ReportSpec:
    key: str
    report_type: str
    options: dict = field(default_factory=dict)
    window: str = "days"        # days | hours | weeks | none | promo
    period: str = "DAY"         # stored report_period
    store: bool = True          # rows saved to amazon_vendor_metrics
    label: str = ""

    @property
    def view(self) -> str:
        return self.options.get("distributorView", "")

    @property
    def program(self) -> str:
        return self.options.get("sellingProgram", "")


S, T, I, N = ("GET_VENDOR_SALES_REPORT", "GET_VENDOR_TRAFFIC_REPORT", "GET_VENDOR_INVENTORY_REPORT",
              "GET_VENDOR_NET_PURE_PRODUCT_MARGIN_REPORT")
SPECS: dict[str, ReportSpec] = {s.key: s for s in [
    ReportSpec("sales_manufacturing", S, {"reportPeriod": "DAY", "distributorView": "MANUFACTURING", "sellingProgram": "RETAIL"},
               label="Ventas (manufacturing)"),
    ReportSpec("sales_sourcing", S, {"reportPeriod": "DAY", "distributorView": "SOURCING", "sellingProgram": "RETAIL"},
               label="Ventas (sourcing)"),
    ReportSpec("traffic", T, {"reportPeriod": "DAY"}, label="Tráfico (glance views)"),
    ReportSpec("inventory_manufacturing", I, {"reportPeriod": "DAY", "distributorView": "MANUFACTURING", "sellingProgram": "RETAIL"},
               label="Inventario (manufacturing)"),
    ReportSpec("inventory_sourcing", I, {"reportPeriod": "DAY", "distributorView": "SOURCING", "sellingProgram": "RETAIL"},
               label="Inventario (sourcing)"),
    ReportSpec("net_ppm", N, {"reportPeriod": "DAY"}, label="Net PPM"),
    ReportSpec("forecast", "GET_VENDOR_FORECASTING_REPORT", {"sellingProgram": "RETAIL"}, window="none", period="WEEK",
               label="Previsión de demanda"),
    ReportSpec("realtime_sales", "GET_VENDOR_REAL_TIME_SALES_REPORT", window="hours", period="HOUR",
               label="Ventas en tiempo real (por hora)"),
    ReportSpec("realtime_traffic", "GET_VENDOR_REAL_TIME_TRAFFIC_REPORT", window="hours", period="HOUR",
               label="Tráfico en tiempo real (por hora)"),
    ReportSpec("realtime_inventory", "GET_VENDOR_REAL_TIME_INVENTORY_REPORT", window="hours", period="HOUR",
               label="Inventario en tiempo real (por hora)"),
    # Access check only (different row shapes, not stored yet).
    ReportSpec("promotions", "GET_PROMOTION_PERFORMANCE_REPORT", window="promo", store=False, label="Rendimiento de promociones"),
    ReportSpec("coupons", "GET_COUPON_PERFORMANCE_REPORT", window="promo", store=False, label="Rendimiento de cupones"),
    ReportSpec("ba_market_basket", "GET_BRAND_ANALYTICS_MARKET_BASKET_REPORT", {"reportPeriod": "WEEK"}, window="weeks",
               period="WEEK", store=False, label="Brand Analytics: cesta de la compra"),
    ReportSpec("ba_repeat_purchase", "GET_BRAND_ANALYTICS_REPEAT_PURCHASE_REPORT", {"reportPeriod": "WEEK"}, window="weeks",
               period="WEEK", store=False, label="Brand Analytics: compra repetida"),
]}
SYNC_KEYS = ["sales_manufacturing", "sales_sourcing", "traffic", "inventory_manufacturing", "inventory_sourcing",
             "net_ppm", "forecast", "realtime_sales"]
CHECK_KEYS = list(SPECS)

# Daily data is published ~72 h after the day closes (so the last day asked for is today - 4); the API accepts at most 15 days per DAY request.
DAY_LAG, MAX_DAY_SPAN = 4, 15


def day_windows(end: date, days: int, span: int = MAX_DAY_SPAN) -> list[tuple[date, date]]:
    """Consecutive windows of at most `span` days covering the `days` days that end on `end`."""
    out, last = [], end
    first_needed = end - timedelta(days=days - 1)
    while last >= first_needed:
        first = max(first_needed, last - timedelta(days=span - 1))
        out.append((first, last))
        last = first - timedelta(days=1)
    return list(reversed(out))


def last_full_week(today: date) -> tuple[date, date]:
    """Sunday-Saturday week that closed at least DAY_LAG days ago."""
    ref = today - timedelta(days=DAY_LAG)
    saturday = ref - timedelta(days=(ref.weekday() - 5) % 7)
    return saturday - timedelta(days=6), saturday


def _iso(d: date, end: bool = False) -> str:
    return f"{d.isoformat()}T23:59:59Z" if end else f"{d.isoformat()}T00:00:00Z"


def request_body(spec: ReportSpec, marketplace_id: str, start: date | None, end: date | None,
                 now: datetime | None = None) -> dict:
    body: dict = {"reportType": spec.report_type, "marketplaceIds": [marketplace_id]}
    opts = dict(spec.options)
    now = now or datetime.now(timezone.utc)
    if spec.window in ("days", "weeks"):
        body["dataStartTime"], body["dataEndTime"] = _iso(start), _iso(end, True)
    elif spec.window == "hours":
        # Last complete 24 hours (real-time reports: 30-day lookback, max 7-14 day span).
        top = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        body["dataStartTime"] = (top - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        body["dataEndTime"] = top.strftime("%Y-%m-%dT%H:%M:%SZ")
    elif spec.window == "promo":
        frm, to = (now - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z"), now.strftime("%Y-%m-%dT00:00:00Z")
        if "COUPON" in spec.report_type:
            opts.update(campaignStartDateFrom=frm, campaignStartDateTo=to)
        else:
            opts.update(promotionStartDateFrom=frm, promotionStartDateTo=to)
    if opts:
        body["reportOptions"] = opts
    return body


# -- lifecycle ----------------------------------------------------------------------------------------------

def create_report(client: SpApiClient, body: dict) -> str:
    return client.request("createReport", "POST", f"{REPORTS_PATH}/reports", json=body)["reportId"]


def wait_reports(client: SpApiClient, report_ids: list[str], timeout_s: int = 1800, poll_s: int = 20,
                 sleep=time.sleep) -> dict[str, dict]:
    """Poll until every report is DONE / FATAL / CANCELLED or the timeout passes."""
    pending, result = set(report_ids), {}
    deadline = time.monotonic() + timeout_s
    while pending:
        for rid in sorted(pending):
            r = client.request("getReport", "GET", f"{REPORTS_PATH}/reports/{rid}")
            if r.get("processingStatus") in ("DONE", "FATAL", "CANCELLED"):
                result[rid] = r
                pending.discard(rid)
        if not pending:
            break
        if time.monotonic() > deadline:
            for rid in pending:
                result[rid] = {"processingStatus": "TIMEOUT"}
            break
        sleep(poll_s)
    return result


def download_document(client: SpApiClient, document_id: str) -> dict | list | None:
    doc = client.request("getReportDocument", "GET", f"{REPORTS_PATH}/documents/{document_id}")
    data = client.download(doc["url"])
    if doc.get("compressionAlgorithm") == "GZIP" or data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    text = data.decode("utf-8-sig").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return {"_text": text[:2000]}


def fatal_reason(client: SpApiClient, report: dict) -> str | None:
    """FATAL reports often carry a small JSON document explaining why (e.g. data not yet available)."""
    doc_id = report.get("reportDocumentId")
    if not doc_id:
        return None
    try:
        body = download_document(client, doc_id)
    except SpApiError as exc:
        return f"(no se pudo leer el motivo: {exc.code or exc.status})"
    if isinstance(body, dict):
        for k in ("errorDetails", "_text", "error", "message"):
            if body.get(k):
                return str(body[k])[:500]
        return json.dumps(body)[:500]
    return None


# -- parsing ------------------------------------------------------------------------------------------------

ROW_KEYS_SUFFIX = ("ByAsin",)
ROW_KEYS = ("reportData",)


def report_rows(doc) -> list[dict]:
    """The per-ASIN rows of a vendor report document (salesByAsin, trafficByAsin, reportData, ...)."""
    if not isinstance(doc, dict):
        return doc if isinstance(doc, list) else []
    for k, v in doc.items():
        if isinstance(v, list) and (k.endswith(ROW_KEYS_SUFFIX) or k in ROW_KEYS):
            return [r for r in v if isinstance(r, dict)]
    return []


def count_rows(doc) -> int:
    rows = report_rows(doc)
    if rows:
        return len(rows)
    if isinstance(doc, dict):  # other shapes (promotions, market basket): biggest list in the document
        lists = [len(v) for v in doc.values() if isinstance(v, list)]
        return max(lists) if lists else 0
    return 0


def _flatten(row: dict) -> tuple[dict, str | None]:
    """Money objects {amount, currencyCode} become numbers; the currency is returned separately."""
    flat, currency = {}, None
    for k, v in row.items():
        if isinstance(v, dict) and "amount" in v:
            flat[k] = v.get("amount")
            currency = currency or v.get("currencyCode")
        else:
            flat[k] = v
    return flat, currency


def _dt(value) -> datetime | None:
    if not value:
        return None
    s = str(value).replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        try:
            d = datetime.combine(date.fromisoformat(s[:10]), datetime.min.time())
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _num(v, cast=float):
    if v is None or v == "":
        return None
    try:
        return cast(float(v)) if cast is int else cast(v)
    except (TypeError, ValueError):
        return None


TYPED = {  # column: (report field, cast)
    "ordered_revenue": ("orderedRevenue", float), "ordered_units": ("orderedUnits", int),
    "shipped_revenue": ("shippedRevenue", float), "shipped_cogs": ("shippedCogs", float),
    "shipped_units": ("shippedUnits", int), "customer_returns": ("customerReturns", int),
    "glance_views": ("glanceViews", int), "net_ppm": ("netPpm", float),
    "sellable_on_hand_units": ("sellableOnHandInventoryUnits", int),
    "sellable_on_hand_cost": ("sellableOnHandInventoryCost", float),
    "unsellable_on_hand_units": ("unsellableOnHandInventoryUnits", int),
    "open_po_units": ("openPurchaseOrderUnits", int),
    "unfilled_customer_ordered_units": ("unfilledCustomerOrderedUnits", int),
    "sourceable_oos_rate": ("sourceableProductOutOfStockRate", float),
    "procurable_oos_rate": ("procurableProductOutOfStockRate", float),
    "sell_through_rate": ("sellThroughRate", float), "receive_fill_rate": ("receiveFillRate", float),
    "forecast_units": ("meanForecastUnits", float),
}


def normalise_row(row: dict) -> dict | None:
    """Typed values of one report row; None when it has no ASIN or dates (never invented)."""
    flat, currency = _flatten(row)
    asin = flat.get("asin")
    start = _dt(flat.get("startDate") or flat.get("startTime"))
    end = _dt(flat.get("endDate") or flat.get("endTime")) or start
    if not asin or not start:
        return None
    out = {"asin": str(asin).strip().upper(), "start_date": start, "end_date": end, "currency": currency,
           "metrics": flat}
    for col, (fld, cast) in TYPED.items():
        out[col] = _num(flat.get(fld), cast)
    if out["sellable_on_hand_units"] is None and flat.get("highlyAvailableInventory") is not None:  # real-time
        out["sellable_on_hand_units"] = _num(flat.get("highlyAvailableInventory"), int)
    return out
