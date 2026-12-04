// Shared UI pieces: KPI tiles, chips, filter bar, product detail drawer.

import { h, clear, extLink, select, debounce } from "./dom.js";
import { num, dateTime, VERIFICATION_ES, LINK_TYPE_ES, ORIGIN_ES } from "./format.js";
import { LINK_STATUS_ES } from "../data/model.js";
import { OBS_STATUS, statusOf, reasonOf, hasData } from "../data/coverage.js";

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
    h("div", {}, title && h("h1", {}, title), subtitle && h("p", { class: "muted" }, subtitle)),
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
    h("thead", {}, h("tr", {}, ["Tienda", "Enlace", "Tipo", "ID tienda", "Estado", "Ficha de la tienda", "Revisado"].map((t) => h("th", {}, t)))),
    h("tbody", {}, listings.map((l) => h("tr", {},
      h("td", {}, h("strong", {}, l.retailer)),
      h("td", { class: "url" }, extLink(l.original_url, l.clean_url || l.original_url),
        l.final_url && l.final_url !== l.clean_url && h("div", { class: "muted small" }, "Destino: ", extLink(l.final_url, l.final_url)),
        l.source_note && h("div", { class: "muted small" }, l.source_note)),
      h("td", {}, LINK_TYPE_ES[l.link_type] || l.link_type, l.link_type !== "product" && chip("genérico", "warn")),
      h("td", { class: "mono" }, h("span", { class: "clip", title: l.asin || l.retailer_product_id || "" }, l.asin || l.retailer_product_id || "—")),
      h("td", {}, verificationBadge(l.verification_status)),
      h("td", {}, pageSummary(l)),
      h("td", { class: "nowrap" }, dateTime(l.last_checked)))))));
}

const eur = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
const AVAIL_ES = { in_stock: "En stock", out_of_stock: "Agotado", preorder: "Reserva", unknown: "Stock desconocido" };

/** What the retailer page showed last time (price, stock, reviews), or why there is no data. */
export function pageSummary(l) {
  const o = l.obs;
  if (!o || o.price == null && o.review_count == null && o.title == null) {
    const st = OBS_STATUS[statusOf(l)] || OBS_STATUS.not_visited;
    return h("span", { title: reasonOf(l) }, chip(st.label, `status ${st.tone}`));
  }
  const parts = [];
  if (o.price != null) {
    parts.push(h("strong", {}, eur.format(o.price)));
    if (o.regular_price != null) parts.push(h("s", { class: "muted small" }, " " + eur.format(o.regular_price)));
    if (o.recommended_price != null) parts.push(h("span", { class: "muted small" }, ` · PVPR ${eur.format(o.recommended_price)}`));
  }
  const line2 = [o.availability && AVAIL_ES[o.availability],
    o.review_count != null && (o.review_count ? `${(o.rating ?? 0).toFixed(1)}★ (${num(o.review_count)})` : "Sin opiniones"),
    o.image_count != null && `${num(o.image_count)} imágenes`].filter(Boolean).join(" · ");
  return h("div", { title: `Leída ${dateTime(o.data_observed_at)}` }, ...parts, line2 && h("div", { class: "muted small" }, line2));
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

/** Tooltips for pillars without data at one retailer: the reason recorded for that product's page. */
function gapHints(p, retailer) {
  const ls = p.variants.flatMap((v) => v.listings).filter((l) => l.retailer === retailer);
  if (!ls.length) return {};
  return Object.fromEntries(["price", "trust", "content"].map((k) => {
    const miss = ls.find((l) => !hasData(l, k));
    return [k, miss ? `Sin datos: ${reasonOf(miss)}` : null];
  }));
}

function scoreBreakdown(p, retailers) {
  const rows = retailers.filter((r) => retailerApplies(r, p)).map((r) => ({ retailer: r, ...productScore(p, retailers, r) }));
  if (!rows.length) return null;
  const total = productScore(p, retailers);
  return h("div", { class: "table-scroll breakdown" }, h("table", { class: "table compact" },
    h("thead", {}, h("tr", {}, h("th", {}, "Tienda"), PILLARS.map((x) => h("th", { class: "score-h" }, x.short)), h("th", { class: "score-h" }, "Overall"))),
    h("tbody", {},
      rows.map((r) => h("tr", {}, h("td", {}, r.retailer), pillarCells(r, gapHints(p, r.retailer)))),
      h("tr", { class: "total" }, h("td", {}, h("strong", {}, "Todas las tiendas")), pillarCells(total)))));
}

export function openProduct(p, retailers = []) {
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
    retailers.length > 0 && h("h3", {}, "Puntuación por tienda"),
    retailers.length > 0 && scoreBreakdown(p, retailers),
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

// ---------- Scorecard ----------
import { PILLARS, productScore, retailerApplies } from "../data/scoring.js";

function tone(v) {
  return v >= 70 ? "high" : v >= 40 ? "mid" : "low";
}

/** A 0-100 score with a small bar; null renders as pending. */
export function scoreCell(value, pillar) {
  if (value === null || value === undefined) {
    return h("td", { class: "score pending", title: pillar?.how || "Sin datos todavía" }, h("span", { class: "score-pending" }, "—"));
  }
  const v = Math.round(value);
  return h("td", { class: `score ${tone(v)}`, title: pillar?.how || "" },
    h("span", { class: "score-num" }, v),
    h("span", { class: "score-bar" }, h("span", { style: `width:${Math.max(2, v)}%` })));
}

export function overallCell(row) {
  if (row.overall === null || row.overall === undefined) return scoreCell(null, { how: "Sin pilares con datos" });
  const td = scoreCell(row.overall, { how: `Media ponderada de los pilares con datos (${row.basis} de ${PILLARS.length}).` });
  if (row.basis < PILLARS.length) td.append(h("span", { class: "score-basis" }, `${row.basis}/${PILLARS.length} pilares`));
  return td;
}

/** Sortable header: params.sort = "key" or "-key" (descending). */
export function sortHeader(label, key, params, set, cls = "") {
  const cur = params.sort || "";
  const active = cur === key || cur === `-${key}`;
  const next = cur === `-${key}` ? key : `-${key}`;
  return h("th", { class: `sortable ${cls} ${active ? "sorted" : ""}`, onclick: () => set({ sort: next }), title: "Ordenar" },
    label, active ? (cur.startsWith("-") ? " ↓" : " ↑") : "");
}

export function sortRows(rows, sort, accessors) {
  if (!sort) return rows;
  const desc = sort.startsWith("-");
  const get = accessors[desc ? sort.slice(1) : sort];
  if (!get) return rows;
  return [...rows].sort((a, b) => {
    const x = get(a), y = get(b);
    if (x === null || x === undefined) return 1;
    if (y === null || y === undefined) return -1;
    const c = typeof x === "number" ? x - y : String(x).localeCompare(String(y), "es", { numeric: true });
    return desc ? -c : c;
  });
}

/** The four pillars + overall as sortable headers. */
export function pillarHeaders(params, set) {
  return [...PILLARS.map((p) => {
    const th = sortHeader(p.short, p.id, params, set, `score-h ${p.status}`);
    th.title = p.how;
    if (p.status !== "live") th.append(h("span", { class: "th-note" }, p.status === "partial" ? "parcial" : "pendiente"));
    return th;
  }), sortHeader("Overall", "overall", params, set, "score-h")];
}

/** hints: optional { pillarId: text } shown as tooltip when that pillar has no data in this row. */
export function pillarCells(row, hints = {}) {
  return [...PILLARS.map((p) => {
    const value = row[p.id];
    if ((value === null || value === undefined) && hints[p.id]) return scoreCell(null, { how: hints[p.id] });
    return scoreCell(value, p);
  }), overallCell(row)];
}

export const PILLAR_STATUS_ES = { live: "Con datos", partial: "Datos parciales", pending: "Pendiente" };

export const SCORE_ACCESSORS = Object.fromEntries([...PILLARS.map((p) => [p.id, (r) => r[p.id]]), ["overall", (r) => r.overall]]);

/** Legend explaining each pillar and whether it has data. */
export function pillarLegend() {
  return h("details", { class: "pillars" },
    h("summary", {}, "Cómo se puntúa"),
    h("div", { class: "pillar-grid" }, PILLARS.map((p) => h("div", { class: "pillar" },
      h("div", { class: "pillar-head" }, h("strong", {}, p.label),
        chip(PILLAR_STATUS_ES[p.status], p.status === "live" ? "status ok" : p.status === "partial" ? "status warn" : "status neutral")),
      h("p", { class: "muted small" }, p.how))),
      h("div", { class: "pillar" }, h("div", { class: "pillar-head" }, h("strong", {}, "¿Qué falta?")),
        h("p", { class: "muted small" }, "Price, Trust y Content solo tienen datos en las tiendas cuyas fichas se pueden leer. ",
          h("a", { href: "#/coverage" }, "Ver cobertura de datos por tienda"), ".")),
      h("div", { class: "pillar" }, h("div", { class: "pillar-head" }, h("strong", {}, "Overall Score")),
        h("p", { class: "muted small" }, "Media ponderada (25 % cada pilar) de los pilares que ya tienen datos. Indica en cuántos se basa."))));
}
