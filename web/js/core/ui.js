// Shared UI pieces: KPI tiles, chips, filter bar, product detail drawer.

import { h, clear, extLink, select, debounce } from "./dom.js";
import { num, dateTime, VERIFICATION_ES, LINK_TYPE_ES, ORIGIN_ES } from "./format.js";
import { LINK_STATUS_ES } from "../data/model.js";

export function kpi(label, value, hint, tone = "") {
  return h("div", { class: `kpi ${tone}` },
    h("div", { class: "kpi-label" }, label),
    h("div", { class: "kpi-value" }, typeof value === "number" ? num(value) : value),
    hint && h("div", { class: "kpi-hint" }, hint));
}

export function chip(text, cls = "", attrs = {}) {
  return h("span", { ...attrs, class: `chip ${cls}` }, text);
}

export function pageHeader(title, subtitle, ...actions) {
  return h("header", { class: "page-header" },
    h("div", {}, h("h1", {}, title), subtitle && h("p", { class: "muted" }, subtitle)),
    h("div", { class: "actions" }, actions));
}

/** Standard product filters. `params` come from the URL; `set` updates them and re-renders. */
export function productFilters(cat, params, set, extra = []) {
  const search = h("input", {
    type: "search", class: "search", placeholder: "Buscar modelo, nombre, TC, ASIN…", value: params.q || "",
    "aria-label": "Buscar",
    oninput: debounce((e) => set({ q: e.target.value }, { keepFocus: "search" }), 250),
  });
  search.dataset.focusKey = "search";
  const hasFilters = ["q", "brand", "section", "category", "retailer", "links", ...extra.map((x) => x.key)].some((k) => params[k]);
  return h("div", { class: "filters" },
    search,
    select("Marca", cat.brands, params.brand, (v) => set({ brand: v })),
    select("Sección", cat.sections, params.section, (v) => set({ section: v })),
    select("Categoría", cat.categories, params.category, (v) => set({ category: v })),
    select("Tienda", cat.retailers, params.retailer, (v) => set({ retailer: v })),
    select("Enlaces", Object.entries(LINK_STATUS_ES), params.links, (v) => set({ links: v })),
    extra.map((x) => select(x.label, x.options, params[x.key], (v) => set({ [x.key]: v }))),
    hasFilters && h("button", { class: "btn link", onclick: () => set(Object.fromEntries(
      ["q", "brand", "section", "category", "retailer", "links", ...extra.map((x) => x.key)].map((k) => [k, ""]))) }, "Quitar filtros"));
}

export function productTitle(p) {
  return h("div", { class: "prod-title" },
    h("strong", {}, p.model),
    p.aliases.map((a) => chip(a, "alias", { title: "Modelo retail equivalente" })),
    p.tags.map((t) => chip(t, "tag")));
}

export function thumb(url, alt = "") {
  if (!url) return h("div", { class: "thumb empty" });
  return h("img", {
    class: "thumb", src: url, alt, loading: "lazy", referrerpolicy: "no-referrer",
    onerror: (e) => e.target.replaceWith(h("div", { class: "thumb empty", title: "Imagen no disponible" })),
  });
}

export function verificationBadge(status) {
  const tone = status === "verified" ? "ok" : status === "broken" || status === "error" ? "bad"
    : status === "verified_redirect_generic" ? "warn" : "neutral";
  return chip(VERIFICATION_ES[status] || status || "—", `status ${tone}`);
}

export function originBadge(origin) {
  return chip(ORIGIN_ES[origin] || origin, `origin ${origin}`);
}

function listingTable(listings) {
  return h("div", { class: "table-scroll" }, h("table", { class: "table compact" },
    h("thead", {}, h("tr", {}, ["Tienda", "Enlace", "Tipo", "ID tienda", "Estado", "Revisado"].map((t) => h("th", {}, t)))),
    h("tbody", {}, listings.map((l) => h("tr", {},
      h("td", {}, h("strong", {}, l.retailer)),
      h("td", { class: "url" }, extLink(l.original_url, l.clean_url || l.original_url),
        l.final_url && l.final_url !== l.clean_url && h("div", { class: "muted small" }, "Destino: ", extLink(l.final_url, l.final_url)),
        l.source_note && h("div", { class: "muted small" }, l.source_note)),
      h("td", {}, LINK_TYPE_ES[l.link_type] || l.link_type, l.link_type !== "product" && chip("genérico", "warn")),
      h("td", { class: "mono" }, h("span", { class: "clip", title: l.asin || l.retailer_product_id || "" }, l.asin || l.retailer_product_id || "—")),
      h("td", {}, verificationBadge(l.verification_status)),
      h("td", { class: "nowrap" }, dateTime(l.last_checked)))))));
}

/** Variant links split into official ones and, separately, unofficial ones (manual / web search). */
export function variantLinks(v) {
  const official = v.listings.filter((l) => l.origin === "official");
  const manual = v.listings.filter((l) => l.origin === "manual");
  const search = v.listings.filter((l) => l.origin === "search" || l.origin === "other");
  if (!v.listings.length) {
    return h("p", { class: "notice warn" }, v.wtbStatus === "failed"
      ? "La extracción falló para esta variante: no es prueba de que no haya enlaces."
      : "La web oficial no publica enlaces de Dónde comprar para esta variante.");
  }
  return h("div", {},
    official.length ? listingTable(official) : h("p", { class: "muted" }, "Sin enlaces en la web oficial."),
    manual.length > 0 && h("div", { class: "unofficial" }, h("h4", {}, originBadge("manual"), " añadidos a mano"), listingTable(manual)),
    search.length > 0 && h("div", { class: "unofficial" },
      h("h4", {}, originBadge("search"), " no publicados en la web oficial, pendientes de confirmar"),
      listingTable(search)));
}

let drawerEl = null;

export function closeDrawer() {
  if (drawerEl) { drawerEl.remove(); drawerEl = null; }
  document.removeEventListener("keydown", escClose);
}
function escClose(e) { if (e.key === "Escape") closeDrawer(); }

export function openProduct(p) {
  closeDrawer();
  const body = h("div", { class: "drawer-body" },
    h("div", { class: "drawer-head" },
      thumb(p.imageUrl, p.model),
      h("div", {},
        productTitle(p),
        h("p", {}, p.name || h("span", { class: "muted" }, "Sin nombre en la web oficial")),
        h("p", { class: "muted small" }, [p.brand, p.section, p.category, p.subcategory].filter(Boolean).join(" · ")),
        p.officialUrl && extLink(p.officialUrl, "Ficha oficial en tp-link.com ↗", "btn small"))),
    p.aliases.length > 0 && h("p", { class: "notice info" },
      `Incluye ${p.aliases.join(", ")}: modelo${p.aliases.length > 1 ? "s" : ""} retail equivalente${p.aliases.length > 1 ? "s" : ""} con su propia ficha y enlaces.`),
    h("h3", {}, `Variantes (${p.variants.length})`),
    p.variants.map((v) => h("section", { class: "variant" },
      h("div", { class: "variant-head" },
        h("strong", {}, v.retailModel ? `${v.retailModel} (retail)` : p.model),
        v.label && chip(v.label), v.hardwareVersion && chip(v.hardwareVersion, "muted"),
        v.sourceVariantId && h("span", { class: "muted small mono" }, `ID web ${v.sourceVariantId}`),
        v.url && extLink(v.url, "ficha ↗", "small")),
      variantLinks(v))),
    h("p", { class: "muted small" }, "Extraído: ", dateTime(p.extractedAt)));
  drawerEl = h("div", { class: "drawer-backdrop", onclick: (e) => { if (e.target === drawerEl) closeDrawer(); } },
    h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": p.model },
      h("button", { class: "drawer-close", "aria-label": "Cerrar", onclick: closeDrawer }, "×"),
      body));
  document.body.append(drawerEl);
  document.addEventListener("keydown", escClose);
  drawerEl.querySelector(".drawer-close").focus();
}

export function emptyState(text) {
  return h("div", { class: "empty-state" }, text);
}

export { clear };
