// Product Master: the official catalogue, one row per product (TC retail models merged into their Tapo equivalent).

import { h } from "../core/dom.js";
import { num } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { filterProducts, LINK_STATUS_ES } from "../data/model.js";
import { pageHeader, productFilters, productTitle, thumb, chip, openProduct, emptyState } from "../core/ui.js";

const PAGE_SIZE = 100;

const CSV_COLUMNS = [
  { label: "Marca", key: "brand" }, { label: "Sección", key: "section" }, { label: "Categoría", key: "category" },
  { label: "Subcategoría", key: "subcategory" }, { label: "Modelo", key: "model" },
  { label: "Modelos retail equivalentes", value: (p) => p.aliases }, { label: "Nombre", key: "name" },
  { label: "Variantes", value: (p) => p.variants.length },
  { label: "Packs", value: (p) => [...new Set(p.variants.map((v) => v.label).filter(Boolean))] },
  { label: "Tiendas (web oficial)", value: (p) => p.officialRetailers },
  { label: "Tiendas (no oficial)", value: (p) => p.otherRetailers },
  { label: "Enlaces", key: "listingCount" }, { label: "Estado enlaces", value: (p) => LINK_STATUS_ES[p.linkStatus] },
  { label: "Etiquetas web", value: (p) => p.tags }, { label: "URL oficial", key: "officialUrl" },
  { label: "Imagen", key: "imageUrl" },
];

export default {
  id: "products",
  title: "Product Master",
  icon: "▦",
  status: "ready",
  description: "Catálogo oficial de TP-Link, Tapo y Mercusys en España.",
  render(ctx) {
    const { cat, params, set } = ctx;
    const rows = filterProducts(cat.products, params);
    const page = Math.max(1, Number(params.page) || 1);
    const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    const shown = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
    const variants = rows.reduce((n, p) => n + p.variants.length, 0);

    const table = rows.length ? h("div", { class: "table-wrap" }, h("table", { class: "table hover" },
      h("thead", {}, h("tr", {}, ["", "Modelo", "Nombre", "Marca", "Categoría", "Variantes", "Tiendas oficiales", "No oficial"].map((t) => h("th", {}, t)))),
      h("tbody", {}, shown.map((p) => h("tr", { tabindex: 0, onclick: () => openProduct(p), onkeydown: (e) => { if (e.key === "Enter") openProduct(p); } },
        h("td", {}, thumb(p.imageUrl, p.model)),
        h("td", {}, productTitle(p)),
        h("td", { class: "name" }, p.name || h("span", { class: "muted" }, "—")),
        h("td", {}, p.brand),
        h("td", {}, p.category, p.subcategory && h("div", { class: "muted small" }, p.subcategory)),
        h("td", { class: "num" }, p.variants.length, p.variantsWithoutLinks > 0 && h("div", { class: "small warn-text" }, `${p.variantsWithoutLinks} sin enlace`)),
        h("td", {}, p.officialRetailers.length ? p.officialRetailers.map((r) => chip(r, "retailer")) : chip("Sin enlaces oficiales", "warn")),
        h("td", {}, p.otherRetailers.map((r) => chip(r, "retailer unofficial")))))))) : emptyState("Ningún producto coincide con los filtros.");

    return [
      pageHeader("Product Master", `${num(rows.length)} productos · ${num(variants)} variantes`,
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_product_master.csv", CSV_COLUMNS, rows) }, "Exportar CSV")),
      productFilters(cat, params, set),
      table,
      pages > 1 && h("nav", { class: "pager" },
        h("button", { class: "btn small", disabled: page <= 1, onclick: () => set({ page: page - 1 }) }, "‹ Anterior"),
        h("span", { class: "muted" }, `Página ${page} de ${pages}`),
        h("button", { class: "btn small", disabled: page >= pages, onclick: () => set({ page: page + 1 }) }, "Siguiente ›")),
    ];
  },
};
