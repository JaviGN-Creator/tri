// Productos: one row per product (TC retail models merged into their Tapo product) with its scorecard.
// With a retailer filter, the scores are for that retailer only.

import { h } from "../core/dom.js";
import { num } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { filterProducts, LINK_STATUS_ES } from "../data/model.js";
import { PILLARS, productScore } from "../data/scoring.js";
import {
  pageHeader, productFilters, productTitle, thumb, chip, openProduct, emptyState,
  sortHeader, sortRows, pillarHeaders, pillarCells, pillarLegend, SCORE_ACCESSORS,
} from "../core/ui.js";

const PAGE_SIZE = 100;
const fmt = (v) => (v === null || v === undefined ? "pendiente" : Math.round(v));

function csvColumns() {
  return [
    { label: "Marca", value: (r) => r.p.brand }, { label: "Sección", value: (r) => r.p.section },
    { label: "Categoría", value: (r) => r.p.category }, { label: "Subcategoría", value: (r) => r.p.subcategory },
    { label: "Modelo", value: (r) => r.p.model }, { label: "Modelos retail equivalentes", value: (r) => r.p.aliases },
    { label: "Nombre", value: (r) => r.p.name }, { label: "Variantes", value: (r) => r.p.variants.length },
    { label: "Tiendas (web oficial)", value: (r) => r.p.officialRetailers },
    { label: "Tiendas (no oficial)", value: (r) => r.p.otherRetailers },
    { label: "Estado enlaces", value: (r) => LINK_STATUS_ES[r.p.linkStatus] },
    ...PILLARS.map((x) => ({ label: x.label, value: (r) => fmt(r.s[x.id]) })),
    { label: "Overall Score", value: (r) => fmt(r.s.overall) }, { label: "Pilares con datos", value: (r) => r.s.basis },
    { label: "URL oficial", value: (r) => r.p.officialUrl },
  ];
}

export default {
  id: "products",
  title: "Productos",
  icon: "▦",
  status: "ready",
  description: "Catálogo oficial con su puntuación en las tiendas.",
  render({ cat, params, set }) {
    // The retailer filter sets where products are scored; products missing there stay in the list with 0.
    const products = filterProducts(cat.products, { ...params, retailer: "" });
    let rows = products.map((p) => ({ p, s: productScore(p, cat.retailers, params.retailer) }));
    rows = sortRows(rows, params.sort, {
      model: (r) => r.p.model, category: (r) => r.p.category, variants: (r) => r.p.variants.length,
      ...Object.fromEntries(Object.entries(SCORE_ACCESSORS).map(([k, f]) => [k, (r) => f(r.s)])),
    });
    const page = Math.max(1, Number(params.page) || 1);
    const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    const shown = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
    const variants = products.reduce((n, p) => n + p.variants.length, 0);
    const keep = { sort: params.sort };

    const table = rows.length ? h("div", { class: "table-wrap" }, h("table", { class: "table hover" },
      h("thead", {}, h("tr", {},
        h("th", {}, ""), sortHeader("Producto", "model", params, set), sortHeader("Categoría", "category", params, set),
        h("th", {}, "Tiendas"), pillarHeaders(params, set))),
      h("tbody", {}, shown.map(({ p, s }) => h("tr", {
        tabindex: 0, onclick: () => openProduct(p, cat.retailers), onkeydown: (e) => { if (e.key === "Enter") openProduct(p, cat.retailers); },
      },
        h("td", {}, thumb(p.imageUrl, p.model)),
        h("td", { class: "name" }, productTitle(p), h("div", { class: "muted small clamp" }, p.name || "")),
        h("td", {}, p.category, p.subcategory && h("div", { class: "muted small" }, p.subcategory)),
        h("td", { class: "retailers" }, p.officialRetailers.length ? p.officialRetailers.map((r) => chip(r, "retailer"))
          : chip("Sin enlaces oficiales", "warn"), p.otherRetailers.map((r) => chip(r, "retailer unofficial"))),
        pillarCells(s)))))) : emptyState("Ningún producto coincide con los filtros.");

    return [
      pageHeader("Productos", `${num(products.length)} productos · ${num(variants)} variantes` +
        (params.retailer ? ` · puntuación en ${params.retailer}` : " · puntuación en todas las tiendas"),
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_productos.csv", csvColumns(), rows) }, "Exportar CSV")),
      productFilters(cat, params, (patch, o) => set({ ...keep, ...patch }, o)),
      pillarLegend(),
      table,
      pages > 1 && h("nav", { class: "pager" },
        h("button", { class: "btn small", disabled: page <= 1, onclick: () => set({ ...keep, page: page - 1 }) }, "‹ Anterior"),
        h("span", { class: "muted" }, `Página ${page} de ${pages}`),
        h("button", { class: "btn small", disabled: page >= pages, onclick: () => set({ ...keep, page: page + 1 }) }, "Siguiente ›")),
    ];
  },
};
