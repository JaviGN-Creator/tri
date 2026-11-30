// Dónde comprar: coverage matrix (variant × retailer) and the full list of links.
// Links from the official website and links found by web search are always shown apart.

import { h, extLink } from "../core/dom.js";
import { num, pct, dateTime, VERIFICATION_ES, LINK_TYPE_ES, ORIGIN_ES } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { filterProducts } from "../data/model.js";
import { pageHeader, productFilters, productTitle, chip, openProduct, emptyState, verificationBadge, originBadge, kpi } from "../core/ui.js";

const PAGE_SIZE = 150;

const LISTING_CSV = [
  { label: "Marca", value: (l) => l.product.brand }, { label: "Sección", value: (l) => l.product.section },
  { label: "Categoría", value: (l) => l.product.category }, { label: "Modelo", value: (l) => l.product.model },
  { label: "Modelo web", value: (l) => l.variant.retailModel || l.product.model },
  { label: "Variante", value: (l) => l.variant.label }, { label: "Versión", value: (l) => l.variant.hardwareVersion },
  { label: "ID variante web", value: (l) => l.variant.sourceVariantId }, { label: "Tienda", key: "retailer" },
  { label: "Origen", value: (l) => ORIGIN_ES[l.origin] || l.origin }, { label: "Tipo de enlace", value: (l) => LINK_TYPE_ES[l.link_type] || l.link_type },
  { label: "URL original", key: "original_url" }, { label: "URL limpia", key: "clean_url" }, { label: "URL final", key: "final_url" },
  { label: "ID producto tienda", key: "retailer_product_id" }, { label: "ASIN", key: "asin" },
  { label: "Estado", value: (l) => VERIFICATION_ES[l.verification_status] || l.verification_status },
  { label: "Evidencia", key: "source_note" }, { label: "Revisado", key: "last_checked" }, { label: "Primera vez", key: "first_seen" },
];

function cell(listings) {
  if (!listings.length) return h("td", { class: "cell none" }, "");
  const off = listings.filter((l) => l.origin === "official");
  const best = off[0] || listings[0];
  const generic = off.length && off.every((l) => l.link_type !== "product");
  const cls = off.length ? (generic ? "cell generic" : "cell ok") : "cell unofficial";
  const kind = off.length ? (generic ? "generic" : "ok") : "unofficial";
  const title = `${best.retailer}: ${ORIGIN_ES[best.origin]} · ${LINK_TYPE_ES[best.link_type] || best.link_type}` +
    (listings.length > 1 ? ` · ${listings.length} enlaces` : "");
  const link = extLink(best.original_url, "", `dot ${kind}`);
  link.setAttribute("aria-label", title);
  return h("td", { class: cls, title }, link);
}

function matrix(ctx, products) {
  const { cat, params, set } = ctx;
  const retailers = params.retailer ? [params.retailer] : cat.retailers;
  const rows = products.flatMap((p) => p.variants.map((v) => ({ p, v })));
  const page = Math.max(1, Number(params.page) || 1);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const shown = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  if (!rows.length) return emptyState("Ningún producto coincide con los filtros.");
  return [
    h("div", { class: "legend muted small" },
      h("span", { class: "dot ok" }), "enlace oficial a ficha de producto",
      h("span", { class: "dot generic" }), "oficial pero genérico (búsqueda, categoría…)",
      h("span", { class: "dot unofficial" }), "solo búsqueda web o manual (no oficial)",
      h("span", { class: "dot none" }), "sin enlace"),
    h("div", { class: "table-wrap" }, h("table", { class: "table matrix" },
      h("thead", {}, h("tr", {}, h("th", {}, "Producto"), h("th", {}, "Variante"), retailers.map((r) => h("th", { class: "rot" }, h("span", {}, r))))),
      h("tbody", {}, shown.map(({ p, v }) => h("tr", {},
        h("td", { class: "clickable", onclick: () => openProduct(p, cat.retailers) }, productTitle(p), h("div", { class: "muted small" }, p.category)),
        h("td", {}, v.retailModel && chip(v.retailModel, "alias"), v.label || (v.retailModel ? "" : "Unidad"),
          v.hardwareVersion && h("span", { class: "muted small" }, ` ${v.hardwareVersion}`)),
        retailers.map((r) => cell(v.listings.filter((l) => l.retailer === r)))))))),
    pages > 1 && pager(page, pages, set),
  ];
}

function pager(page, pages, set) {
  return h("nav", { class: "pager" },
    h("button", { class: "btn small", disabled: page <= 1, onclick: () => set({ page: page - 1 }) }, "‹ Anterior"),
    h("span", { class: "muted" }, `Página ${page} de ${pages}`),
    h("button", { class: "btn small", disabled: page >= pages, onclick: () => set({ page: page + 1 }) }, "Siguiente ›"));
}

function filterListings(products, params) {
  const ids = new Set(products.map((p) => p.id));
  return (l) => ids.has(l.product.id) &&
    (!params.retailer || l.retailer === params.retailer) &&
    (!params.origin || l.origin === params.origin) &&
    (!params.ltype || l.link_type === params.ltype) &&
    (!params.vstatus || l.verification_status === params.vstatus);
}

function list(ctx, listings) {
  const { params, set } = ctx;
  const page = Math.max(1, Number(params.page) || 1);
  const pages = Math.max(1, Math.ceil(listings.length / PAGE_SIZE));
  const shown = listings.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  if (!listings.length) return emptyState("Ningún enlace coincide con los filtros.");
  return [
    h("div", { class: "table-wrap" }, h("table", { class: "table" },
      h("thead", {}, h("tr", {}, ["Producto", "Variante", "Tienda", "Origen", "Enlace", "Tipo", "ID tienda", "Estado", "Revisado"].map((t) => h("th", {}, t)))),
      h("tbody", {}, shown.map((l) => h("tr", { class: l.origin !== "official" ? "row-unofficial" : "" },
        h("td", { class: "clickable", onclick: () => openProduct(l.product, ctx.cat.retailers) }, productTitle(l.product)),
        h("td", {}, l.variant.retailModel && chip(l.variant.retailModel, "alias"), l.variant.label || ""),
        h("td", {}, h("strong", {}, l.retailer)),
        h("td", {}, originBadge(l.origin)),
        h("td", { class: "url" }, extLink(l.original_url, l.clean_url || l.original_url),
          l.source_note && h("div", { class: "muted small" }, l.source_note)),
        h("td", {}, LINK_TYPE_ES[l.link_type] || l.link_type),
        h("td", { class: "mono" }, h("span", { class: "clip", title: l.asin || l.retailer_product_id || "" }, l.asin || l.retailer_product_id || "—")),
        h("td", {}, verificationBadge(l.verification_status)),
        h("td", { class: "nowrap" }, dateTime(l.last_checked))))))),
    pages > 1 && pager(page, pages, set),
  ];
}

export default {
  id: "wtb",
  title: "Enlaces de compra",
  icon: "⇄",
  status: "ready",
  description: "Enlaces de compra publicados en la web oficial, por tienda y variante.",
  render(ctx) {
    const { cat, params, set } = ctx;
    const view = params.view === "list" ? "list" : "matrix";
    const products = filterProducts(cat.products, params);
    const listings = cat.listings.filter(filterListings(products, params));
    const variants = products.flatMap((p) => p.variants);
    const withOfficial = variants.filter((v) => v.listings.some((l) => l.origin === "official")).length;
    const onlyUnofficial = variants.filter((v) => v.listings.length && !v.listings.some((l) => l.origin === "official")).length;
    const without = variants.filter((v) => !v.listings.length).length;
    const official = listings.filter((l) => l.origin === "official");

    const extra = view === "list" ? [
      { key: "origin", label: "Origen", options: Object.entries(ORIGIN_ES) },
      { key: "ltype", label: "Tipo de enlace", options: Object.entries(LINK_TYPE_ES) },
      { key: "vstatus", label: "Estado", options: Object.entries(VERIFICATION_ES) },
    ] : [];

    return [
      pageHeader("Enlaces de compra", "Los enlaces encontrados por búsqueda web se muestran aparte: no están publicados en la web oficial.",
        h("div", { class: "segmented" },
          h("button", { class: view === "matrix" ? "on" : "", onclick: () => set({ view: "", page: "" }) }, "Cobertura"),
          h("button", { class: view === "list" ? "on" : "", onclick: () => set({ view: "list", page: "" }) }, "Lista de enlaces")),
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_donde_comprar.csv", LISTING_CSV, listings) }, "Exportar CSV")),
      h("div", { class: "kpis" },
        kpi("Variantes", variants.length),
        kpi("Con enlace oficial", withOfficial, pct(withOfficial / (variants.length || 1)), "ok"),
        kpi("Solo no oficial", onlyUnofficial, "búsqueda web o manual", "warn"),
        kpi("Sin enlaces", without, "", without ? "bad" : ""),
        kpi("Enlaces oficiales", official.length, `${num(official.filter((l) => l.link_type !== "product").length)} genéricos`),
        kpi("Enlaces no oficiales", listings.length - official.length)),
      productFilters(cat, params, set, extra),
      view === "list" ? list(ctx, listings) : matrix(ctx, products),
    ];
  },
};
