// Amazon Vendor data (SP-API): per-ASIN summaries for a period, compared with the previous period.
// Pure functions (no DOM) so they can be tested with node.

import { parseDate } from "../core/format.js";

export const MAPPING_ES = {
  manual: { label: "Manual", tone: "ok" },
  wtb_link: { label: "Enlace oficial", tone: "ok" },
  ean: { label: "EAN", tone: "ok" },
  model_number: { label: "Modelo", tone: "warn" },
  unmapped: { label: "Sin mapear", tone: "bad" },
};

export const ACCESS_ES = {
  DONE: { label: "Autorizado", tone: "ok" },
  FATAL: { label: "Autorizado, sin informe", tone: "warn" },
  CANCELLED: { label: "Autorizado, sin datos", tone: "warn" },
  TIMEOUT: { label: "No terminó", tone: "warn" },
  IN_QUEUE: { label: "En cola", tone: "neutral" },
  unauthorised: { label: "Sin permiso", tone: "bad" },
  auth_failed: { label: "Login fallido", tone: "bad" },
  error: { label: "Error", tone: "bad" },
};

export const REPORT_ES = {
  sales_manufacturing: "Ventas (manufacturing)", sales_sourcing: "Ventas (sourcing)", traffic: "Tráfico",
  inventory_manufacturing: "Inventario (manufacturing)", inventory_sourcing: "Inventario (sourcing)", net_ppm: "Net PPM",
  forecast: "Previsión", realtime_sales: "Ventas tiempo real", realtime_traffic: "Tráfico tiempo real",
  realtime_inventory: "Inventario tiempo real", promotions: "Promociones", coupons: "Cupones",
  ba_market_basket: "Brand Analytics: cesta", ba_repeat_purchase: "Brand Analytics: recompra",
  "API:searchCatalogItems": "Catalog Items API", "API:getItemOffers": "Pricing API", LWA_TOKEN: "Login (LWA)",
};

const DAY = 86400000;
const dayKey = (v) => { const d = parseDate(v); return d ? Math.floor(d.getTime() / DAY) : null; };
const sum = (xs) => xs.reduce((a, b) => a + (Number(b) || 0), 0);
const has = (xs) => xs.some((x) => x !== null && x !== undefined);

export function normaliseAmazon(raw) {
  if (!raw) return null;
  const daily = (raw.daily || []).map((r) => ({ ...r, dayN: dayKey(r.day) })).filter((r) => r.dayN !== null);
  return { daily, items: raw.items || [], access: raw.access || [],
    accounts: [...new Set([...daily.map((r) => r.account), ...(raw.access || []).map((r) => r.account)])].sort(),
    newest: daily.length ? Math.max(...daily.map((r) => r.dayN)) : null };
}

/** Per-ASIN figures for the last `days` days (ending on the newest day with data) and the `days` before. */
export function asinSummary(az, { account = "", days = 28 } = {}) {
  if (!az || az.newest === null) return { rows: [], from: null, to: null };
  const to = az.newest, from = to - days + 1, prevFrom = from - days;
  const items = new Map(az.items.map((i) => [i.asin, i]));
  const by = new Map();
  for (const r of az.daily) {
    if (account && r.account !== account) continue;
    if (r.dayN < prevFrom || r.dayN > to) continue;
    if (!by.has(r.asin)) by.set(r.asin, { cur: [], prev: [] });
    by.get(r.asin)[r.dayN >= from ? "cur" : "prev"].push(r);
  }
  const rows = [];
  for (const [asin, { cur, prev }] of by) {
    const last = [...cur].sort((a, b) => b.dayN - a.dayN);
    const latest = (k) => (last.find((r) => r[k] !== null && r[k] !== undefined) || {})[k] ?? null;
    const units = sum(cur.map((r) => r.ordered_units)), gv = sum(cur.map((r) => r.glance_views));
    const ppm = cur.filter((r) => r.net_ppm !== null && r.net_ppm !== undefined);
    const it = items.get(asin) || {};
    rows.push({
      asin, item: it, model: it.model || null, brand: it.brand || null, title: it.title || null,
      mapping: it.mapping_method || "unmapped",
      revenue: has(cur.map((r) => r.ordered_revenue)) ? sum(cur.map((r) => r.ordered_revenue)) : null,
      prevRevenue: has(prev.map((r) => r.ordered_revenue)) ? sum(prev.map((r) => r.ordered_revenue)) : null,
      units: has(cur.map((r) => r.ordered_units)) ? units : null,
      shippedUnits: has(cur.map((r) => r.shipped_units)) ? sum(cur.map((r) => r.shipped_units)) : null,
      glanceViews: has(cur.map((r) => r.glance_views)) ? gv : null,
      conversion: gv ? units / gv : null,
      netPpm: ppm.length ? ppm.reduce((a, r) => a + r.net_ppm, 0) / ppm.length : null,
      onHand: latest("sellable_on_hand_units"), openPo: latest("open_po_units"),
      oosRate: latest("sourceable_oos_rate"), salesRank: it.sales_rank ?? null,
      currency: latest("currency") || "EUR",
    });
  }
  rows.sort((a, b) => (b.revenue ?? -1) - (a.revenue ?? -1));
  return { rows, from: new Date(from * DAY), to: new Date(to * DAY) };
}

export function totals(rows) {
  const v = (k) => (has(rows.map((r) => r[k])) ? sum(rows.map((r) => r[k])) : null);
  const units = v("units"), gv = v("glanceViews");
  const ppm = rows.filter((r) => r.netPpm !== null && r.revenue);
  const rev = sum(ppm.map((r) => r.revenue));
  return { revenue: v("revenue"), prevRevenue: v("prevRevenue"), units, glanceViews: gv,
    conversion: gv ? units / gv : null, onHand: v("onHand"),
    netPpm: rev ? sum(ppm.map((r) => r.netPpm * r.revenue)) / rev : null };
}

export const delta = (cur, prev) => (cur === null || prev === null || !prev ? null : (cur - prev) / prev);
