// Amazon Vendor (SP-API): sales, traffic, inventory and net PPM per ASIN from TP-Link's own vendor accounts,
// linked to the Product Master; plus which reports each account is authorised for.

import { h, extLink, select } from "../core/dom.js";
import { num, pct, dateTime, fold } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { pageHeader, emptyState, chip, kpi } from "../core/ui.js";
import { asinSummary, totals, delta, MAPPING_ES, ACCESS_ES, REPORT_ES } from "../data/amazon.js";

const eur = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const money = (v) => (v === null || v === undefined ? "—" : eur.format(v));
const n = (v) => (v === null || v === undefined ? "—" : num(Math.round(v)));
const p1 = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 1 });
const rate = (v) => (v === null || v === undefined ? "—" : p1.format(v));
const day = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeZone: "UTC" });
const PERIODS = [["7", "7 días"], ["28", "28 días"], ["56", "56 días"]];

function deltaChip(d) {
  if (d === null) return h("span", { class: "muted small" }, "—");
  return chip(`${d >= 0 ? "+" : ""}${pct(d)}`, `status ${d >= 0 ? "ok" : "bad"}`);
}

const CSV = [
  { label: "ASIN", key: "asin" }, { label: "Marca", value: (r) => r.brand || "" }, { label: "Modelo", value: (r) => r.model || "" },
  { label: "Título Amazon", value: (r) => r.title || "" }, { label: "Mapeo", value: (r) => MAPPING_ES[r.mapping]?.label || r.mapping },
  { label: "Ventas pedidas (EUR)", value: (r) => r.revenue ?? "" }, { label: "Periodo anterior (EUR)", value: (r) => r.prevRevenue ?? "" },
  { label: "Unidades pedidas", value: (r) => r.units ?? "" }, { label: "Unidades enviadas", value: (r) => r.shippedUnits ?? "" },
  { label: "Glance views", value: (r) => r.glanceViews ?? "" }, { label: "Conversión", value: (r) => r.conversion ?? "" },
  { label: "Net PPM", value: (r) => r.netPpm ?? "" }, { label: "Stock vendible (uds)", value: (r) => r.onHand ?? "" },
  { label: "PO abiertas (uds)", value: (r) => r.openPo ?? "" }, { label: "OOS (sourceable)", value: (r) => r.oosRate ?? "" },
  { label: "BSR", value: (r) => r.salesRank ?? "" },
];

function accessTable(az) {
  if (!az.access.length) return null;
  const keys = [...new Set(az.access.map((r) => r.report_key))];
  const get = (acc, key) => az.access.find((r) => r.account === acc && r.report_key === key);
  return h("section", { class: "card" },
    h("h2", {}, "Informes autorizados por cuenta"),
    h("p", { class: "muted small" }, "Resultado de la última petición de cada informe. Sin permiso = la cuenta o la app no tiene ese rol en Vendor Central."),
    h("div", { class: "table-scroll" }, h("table", { class: "table compact" },
      h("thead", {}, h("tr", {}, h("th", {}, "Informe / API"), az.accounts.map((a) => h("th", {}, a)))),
      h("tbody", {}, keys.map((k) => h("tr", {}, h("td", {}, REPORT_ES[k] || k),
        az.accounts.map((a) => {
          const r = get(a, k);
          if (!r) return h("td", { class: "muted" }, "—");
          const s = ACCESS_ES[r.status] || { label: r.status, tone: "neutral" };
          return h("td", { title: [r.error_code, r.finished_at && dateTime(r.finished_at)].filter(Boolean).join(" · ") },
            chip(s.label, `status ${s.tone}`), r.rows !== null && r.rows !== undefined && h("span", { class: "muted small" }, ` ${num(r.rows)} filas`));
        })))))));
}

export default {
  id: "amazon",
  title: "Amazon Vendor",
  status: "ready",
  description: "Ventas, tráfico, inventario y Net PPM de Amazon.es (Vendor Central, SP-API).",
  render({ cat, params, set }) {
    const az = cat.amazon;
    const header = pageHeader("Amazon Vendor",
      "Datos de las cuentas Vendor de TP-Link en Amazon.es (SP-API). Ventas pedidas a precio de venta de Amazon; " +
      "los datos diarios se publican unas 72 h después del cierre del día.");
    if (!az || (!az.daily.length && !az.access.length)) {
      return [header, emptyState(cat.mode === "supabase"
        ? "Aún no hay datos de Amazon. Se cargan con el workflow «Amazon Vendor (SP-API)» en GitHub Actions."
        : "Los datos de Amazon solo se muestran con Supabase (datos en vivo): son confidenciales y no se guardan en el repositorio.")];
    }
    const days = Number(params.days) || 28;
    const { rows: all, from, to } = asinSummary(az, { account: params.account || "", days });
    const q = fold(params.q || "");
    const rows = all.filter((r) => (!params.brand || r.brand === params.brand)
      && (!params.map || (params.map === "mapped" ? r.mapping !== "unmapped" : r.mapping === "unmapped"))
      && (!q || fold([r.asin, r.model, r.title].join(" ")).includes(q)));
    const t = totals(rows);
    const unmapped = rows.filter((r) => r.mapping === "unmapped").length;
    const show = rows.slice(0, 300);
    const brands = [...new Set(all.map((r) => r.brand).filter(Boolean))].sort();
    const hasFilters = ["q", "brand", "map", "account"].some((k) => params[k]);

    return [
      header,
      h("div", { class: "filters" },
        h("input", { type: "search", class: "search", placeholder: "Buscar ASIN, modelo, título…", value: params.q || "",
          "aria-label": "Buscar", dataset: { focusKey: "search" },
          oninput: (e) => set({ q: e.target.value }, { keepFocus: "search" }) }),
        select("Periodo", PERIODS, String(days), (v) => set({ days: v === "28" ? "" : v })),
        select("Cuenta", az.accounts, params.account, (v) => set({ account: v })),
        select("Marca", brands, params.brand, (v) => set({ brand: v })),
        select("Mapeo", [["mapped", "Con producto"], ["unmapped", "Sin mapear"]], params.map, (v) => set({ map: v })),
        hasFilters && h("button", { class: "btn link", onclick: () => set({ q: "", brand: "", map: "", account: "" }) }, "Quitar filtros"),
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_amazon_vendor.csv", CSV, rows) }, "Exportar CSV")),
      from && h("p", { class: "muted small" }, `Del ${day.format(from)} al ${day.format(to)} · comparado con los ${days} días anteriores`),
      h("div", { class: "kpis" },
        kpi("Ventas pedidas", money(t.revenue), t.prevRevenue !== null ? `${pct(delta(t.revenue, t.prevRevenue) ?? 0)} vs anterior` : ""),
        kpi("Unidades pedidas", n(t.units)),
        kpi("Glance views", n(t.glanceViews)),
        kpi("Conversión", rate(t.conversion), "unidades / glance views"),
        kpi("Net PPM", rate(t.netPpm), "media ponderada por ventas"),
        kpi("Stock vendible", n(t.onHand), "unidades, último día"),
        kpi("ASIN sin mapear", unmapped, `de ${num(rows.length)}`, unmapped ? "warn" : "")),
      rows.length ? h("section", { class: "card" },
        h("h2", {}, `Por ASIN (${num(rows.length)})`),
        rows.length > show.length && h("p", { class: "muted small" }, `Se muestran ${show.length}. El CSV incluye todos.`),
        h("div", { class: "table-scroll" }, h("table", { class: "table compact" },
          h("thead", {}, h("tr", {}, ["Producto", "ASIN", "Ventas", "Δ", "Uds.", "Glance views", "Conv.", "Net PPM",
            "Stock", "OOS", "BSR", "Mapeo"].map((x, i) => h("th", { class: i >= 2 && i <= 10 ? "num" : "" }, x)))),
          h("tbody", {}, show.map((r) => {
            const m = MAPPING_ES[r.mapping] || MAPPING_ES.unmapped;
            return h("tr", {},
              h("td", {}, r.model ? h("strong", {}, r.model) : h("span", { class: "muted small" }, r.title || "Sin datos de catálogo"),
                r.brand && h("span", { class: "muted small" }, ` · ${r.brand}`)),
              h("td", { class: "nowrap" }, extLink(`https://www.amazon.es/dp/${encodeURIComponent(r.asin)}`, r.asin)),
              h("td", { class: "num" }, money(r.revenue)), h("td", { class: "num" }, deltaChip(delta(r.revenue, r.prevRevenue))),
              h("td", { class: "num" }, n(r.units)), h("td", { class: "num" }, n(r.glanceViews)),
              h("td", { class: "num" }, rate(r.conversion)), h("td", { class: "num" }, rate(r.netPpm)),
              h("td", { class: "num" }, n(r.onHand)), h("td", { class: "num" }, rate(r.oosRate)),
              h("td", { class: "num" }, r.salesRank ? num(r.salesRank) : "—"),
              h("td", { title: r.item.mapping_note || "" }, chip(m.label, `status ${m.tone}`)));
          }))))) : emptyState("Ningún ASIN coincide con los filtros."),
      accessTable(az),
    ];
  },
};
