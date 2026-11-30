// Tiendas: scorecard of each retailer over the filtered products.

import { h } from "../core/dom.js";
import { num, pct } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { filterProducts } from "../data/model.js";
import { PILLARS, retailerScores } from "../data/scoring.js";
import { gapHint } from "../data/coverage.js";
import { buildHash } from "../core/router.js";
import { pageHeader, productFilters, emptyState, sortHeader, sortRows, pillarHeaders, pillarCells, pillarLegend, SCORE_ACCESSORS } from "../core/ui.js";

/** Tooltip for data pillars without values at this retailer (why the data is missing). */
function hintsFor(cat, r) {
  const hint = gapHint(cat.listings, r.retailer);
  return hint ? { price: hint, trust: hint, content: hint } : {};
}

/** Under each partial pillar: on how many products of this retailer the value is based. */
function withBasis(cells, r) {
  PILLARS.forEach((p, i) => {
    if (p.status === "partial" && r.withData && r[p.id] !== null) {
      cells[i].append(h("span", { class: "score-basis" }, `${r.withData[p.id]}/${r.products} productos`));
    }
  });
  return cells;
}

const fmt = (v) => (v === null || v === undefined ? "sin datos" : Math.round(v));

export default {
  id: "retailers",
  title: "Tiendas",
  icon: "◫",
  status: "ready",
  description: "Puntuación de cada tienda.",
  render({ cat, params, set }) {
    const products = filterProducts(cat.products, { ...params, retailer: "" });
    let rows = retailerScores(products, params.retailer ? [params.retailer] : cat.retailers);
    rows = sortRows(rows, params.sort || "-presence", {
      retailer: (r) => r.retailer, products: (r) => r.products, listed: (r) => r.listed, ...SCORE_ACCESSORS,
    });
    const keep = { sort: params.sort };
    const link = (r) => buildHash("products", { retailer: r.retailer, brand: params.brand, section: params.section, category: params.category, q: params.q });

    return [
      pageHeader(null, `${num(rows.length)} tiendas · ${num(products.length)} productos en el filtro`,
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_tiendas.csv", [
          { label: "Tienda", key: "retailer" }, { label: "Productos aplicables", key: "products" },
          { label: "Con algún enlace", key: "listed" }, { label: "Con ficha de producto", key: "direct" },
          ...PILLARS.map((x) => ({ label: x.label, value: (r) => fmt(r[x.id]) })),
          ...PILLARS.filter((x) => x.status === "partial").map((x) => ({ label: `${x.short}: productos con datos`, value: (r) => r.withData[x.id] })),
          { label: "Overall Score", value: (r) => fmt(r.overall) }, { label: "Pilares con datos", key: "basis" },
        ], rows) }, "Exportar CSV")),
      productFilters(cat, params, (patch, o) => set({ ...keep, ...patch }, o)),
      pillarLegend(),
      rows.length ? h("div", { class: "table-wrap" }, h("table", { class: "table hover" },
        h("thead", {}, h("tr", {},
          sortHeader("Tienda", "retailer", params, set), sortHeader("Productos", "products", params, set, "num"),
          sortHeader("Con ficha", "listed", params, set, "num"), pillarHeaders(params, set))),
        h("tbody", {}, rows.map((r) => h("tr", { tabindex: 0, onclick: () => { location.hash = link(r); } },
          h("td", {}, h("a", { href: link(r), class: "strong-link" }, r.retailer)),
          h("td", { class: "num" }, num(r.products)),
          h("td", { class: "num" }, num(r.direct), h("div", { class: "muted small" }, r.products ? pct(r.direct / r.products) : "—")),
          withBasis(pillarCells(r, hintsFor(cat, r)), r)))))) : emptyState("Ninguna tienda coincide con los filtros."),
    ];
  },
};
