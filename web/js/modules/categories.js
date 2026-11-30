// Categorías: scorecard by category (grouped by section) over the filtered products.

import { h } from "../core/dom.js";
import { num } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { filterProducts } from "../data/model.js";
import { PILLARS, categoryScores } from "../data/scoring.js";
import { buildHash } from "../core/router.js";
import { pageHeader, productFilters, emptyState, sortHeader, sortRows, pillarHeaders, pillarCells, pillarLegend, SCORE_ACCESSORS } from "../core/ui.js";

const fmt = (v) => (v === null || v === undefined ? "pendiente" : Math.round(v));

export default {
  id: "categories",
  title: "Categorías",
  icon: "▤",
  status: "ready",
  description: "Puntuación por categoría.",
  render({ cat, params, set }) {
    // The retailer filter sets where products are scored; products missing there stay in the list with 0.
    const products = filterProducts(cat.products, { ...params, retailer: "" });
    let rows = categoryScores(products, cat.retailers, params.retailer);
    rows = sortRows(rows, params.sort || "section", {
      section: (r) => `${r.section} ${r.category}`, category: (r) => r.category, count: (r) => r.count, ...SCORE_ACCESSORS,
    });
    const keep = { sort: params.sort };
    const link = (r) => buildHash("products", { category: r.category, section: r.section, retailer: params.retailer, brand: params.brand, q: params.q });

    return [
      pageHeader("Categorías", `${num(rows.length)} categorías · ${num(products.length)} productos` +
        (params.retailer ? ` · puntuación en ${params.retailer}` : ""),
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_categorias.csv", [
          { label: "Sección", key: "section" }, { label: "Categoría", key: "category" }, { label: "Productos", key: "count" },
          ...PILLARS.map((x) => ({ label: x.label, value: (r) => fmt(r[x.id]) })),
          { label: "Overall Score", value: (r) => fmt(r.overall) }, { label: "Pilares con datos", key: "basis" },
        ], rows) }, "Exportar CSV")),
      productFilters(cat, params, (patch, o) => set({ ...keep, ...patch }, o)),
      pillarLegend(),
      rows.length ? h("div", { class: "table-wrap" }, h("table", { class: "table hover" },
        h("thead", {}, h("tr", {},
          sortHeader("Sección", "section", params, set), sortHeader("Categoría", "category", params, set),
          sortHeader("Productos", "count", params, set, "num"), pillarHeaders(params, set))),
        h("tbody", {}, rows.map((r) => h("tr", { tabindex: 0, onclick: () => { location.hash = link(r); } },
          h("td", { class: "muted" }, r.section),
          h("td", {}, h("a", { href: link(r), class: "strong-link" }, r.category)),
          h("td", { class: "num" }, num(r.count)),
          pillarCells(r)))))) : emptyState("Ninguna categoría coincide con los filtros."),
    ];
  },
};
