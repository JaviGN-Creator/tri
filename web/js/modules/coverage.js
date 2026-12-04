// Cobertura de datos: tracking of what the scorecard is missing. For each retailer, how many product pages
// have data for Price, Trust and Content, the state of the last visit and why the rest have no data.

import { h, extLink } from "../core/dom.js";
import { num, pct, dateTime } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { filterProducts } from "../data/model.js";
import { coverageByRetailer, hasData, reasonOf, statusOf, OBS_STATUS, DATA_PILLAR_IDS } from "../data/coverage.js";
import { pageHeader, productFilters, emptyState, chip, kpi } from "../core/ui.js";

const PILLAR_LABEL = { price: "Price", trust: "Trust", content: "Content" };

function ratioCell(n, total) {
  const tone = !total || !n ? "low" : n / total >= 0.7 ? "high" : "mid";
  return h("td", { class: `num cov ${tone}` }, h("strong", {}, num(n)), h("span", { class: "muted small" }, ` / ${num(total)}`),
    h("div", { class: "muted small" }, total ? pct(n / total) : "—"));
}

function statusChips(statuses) {
  return Object.entries(statuses).sort((a, b) => b[1] - a[1]).map(([st, n]) => {
    const s = OBS_STATUS[st] || { label: st, tone: "neutral" };
    return chip(`${s.label} ${num(n)}`, `status ${s.tone}`);
  });
}

const GAP_CSV = [
  { label: "Tienda", key: "retailer" }, { label: "Marca", value: (l) => l.product.brand },
  { label: "Modelo", value: (l) => l.product.model }, { label: "Variante", value: (l) => l.variant.label },
  ...DATA_PILLAR_IDS.map((p) => ({ label: `${PILLAR_LABEL[p]}: con datos`, value: (l) => (hasData(l, p) ? "sí" : "no") })),
  { label: "Estado de la ficha", value: (l) => (OBS_STATUS[statusOf(l)] || {}).label || statusOf(l) },
  { label: "Motivo", value: (l) => reasonOf(l) },
  { label: "Último intento", value: (l) => l.obs?.last_attempt_at || "" },
  { label: "Datos leídos", value: (l) => l.obs?.data_observed_at || "" },
  { label: "Precio", value: (l) => l.obs?.price ?? "" }, { label: "Precio tachado", value: (l) => l.obs?.regular_price ?? "" },
  { label: "PVPR", value: (l) => l.obs?.recommended_price ?? "" }, { label: "Stock", value: (l) => l.obs?.availability || "" },
  { label: "Valoración", value: (l) => l.obs?.rating ?? "" }, { label: "Opiniones", value: (l) => l.obs?.review_count ?? "" },
  { label: "Imágenes", value: (l) => l.obs?.image_count ?? "" },
  { label: "URL", value: (l) => l.final_url || l.clean_url || l.original_url },
];

export default {
  id: "coverage",
  title: "Cobertura de datos",
  status: "ready",
  description: "Qué datos faltan para Price, Trust y Content, por tienda, y por qué.",
  render({ cat, params, set }) {
    const products = filterProducts(cat.products, params);
    const ids = new Set(products.map((p) => p.id));
    const listings = cat.listings.filter((l) => ids.has(l.product.id) && (!params.retailer || l.retailer === params.retailer));
    const rows = coverageByRetailer(listings, params.retailer ? [params.retailer] : cat.retailers).filter((r) => r.listings);
    const tot = Object.fromEntries(DATA_PILLAR_IDS.map((p) => [p, rows.reduce((s, r) => s + r[p], 0)]));
    const all = rows.reduce((s, r) => s + r.listings, 0);
    const missing = listings.filter((l) => !DATA_PILLAR_IDS.some((p) => hasData(l, p)));
    const show = missing.slice(0, 200);

    return [
      pageHeader("Cobertura de datos",
        "Fichas de tienda (enlaces de Dónde comprar) con datos para cada pilar. Presence se calcula con los enlaces y " +
        "siempre tiene dato. Sin datos no es una puntuación baja: el pilar queda sin calcular en esa tienda.",
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_cobertura_datos.csv", GAP_CSV, listings) }, "Exportar CSV")),
      productFilters(cat, params, set),
      h("div", { class: "kpis" },
        kpi("Fichas de tienda", all, `${num(rows.length)} tiendas`),
        ...DATA_PILLAR_IDS.map((p) => kpi(`${PILLAR_LABEL[p]} con datos`, tot[p], all ? pct(tot[p] / all) : "—", tot[p] ? "" : "bad")),
        kpi("Sin ningún dato", missing.length, "fichas", missing.length ? "warn" : "")),
      rows.length ? h("div", { class: "table-wrap" }, h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", {}, "Tienda"), h("th", { class: "num" }, "Fichas"),
          DATA_PILLAR_IDS.map((p) => h("th", { class: "num" }, PILLAR_LABEL[p])),
          h("th", {}, "Estado de la última visita"), h("th", {}, "Por qué faltan datos"), h("th", {}, "Última visita"))),
        h("tbody", {}, rows.map((r) => h("tr", {},
          h("td", {}, h("strong", {}, r.retailer)), h("td", { class: "num" }, num(r.listings)),
          DATA_PILLAR_IDS.map((p) => ratioCell(r[p], r.listings)),
          h("td", { class: "chips" }, statusChips(r.statuses)),
          h("td", { class: "small" }, r.mainGap || h("span", { class: "muted" }, "—")),
          h("td", { class: "nowrap small" }, r.lastAttempt ? dateTime(r.lastAttempt) : "—")))))) : emptyState("Ninguna ficha coincide con los filtros."),
      missing.length > 0 && h("section", { class: "card" },
        h("h2", {}, `Fichas sin ningún dato (${num(missing.length)})`),
        missing.length > show.length && h("p", { class: "muted small" }, `Se muestran ${show.length}. El CSV incluye todas.`),
        h("div", { class: "table-scroll" }, h("table", { class: "table compact" },
          h("thead", {}, h("tr", {}, ["Tienda", "Producto", "Estado", "Motivo", "Ficha"].map((t) => h("th", {}, t)))),
          h("tbody", {}, show.map((l) => {
            const st = OBS_STATUS[statusOf(l)] || OBS_STATUS.not_visited;
            return h("tr", {},
              h("td", {}, l.retailer),
              h("td", {}, h("strong", {}, l.product.model), l.variant.label && h("span", { class: "muted small" }, ` · ${l.variant.label}`)),
              h("td", {}, chip(st.label, `status ${st.tone}`)),
              h("td", { class: "small" }, reasonOf(l)),
              h("td", { class: "url" }, extLink(l.final_url || l.clean_url || l.original_url, "abrir")));
          }))))),
    ];
  },
};
