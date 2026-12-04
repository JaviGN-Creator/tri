// Amazon.es product pages: price, Buy Box, other sellers, stock, content and reviews per ASIN, as the public
// page showed them at the last read (module tri/modules/amazon_pages, run on a computer in Spain).

import { h, extLink, select, debounce } from "../core/dom.js";
import { num, dateTime, fold } from "../core/format.js";
import { downloadCsv } from "../core/csv.js";
import { pageHeader, emptyState, chip, kpi, thumb } from "../core/ui.js";
import { BUYBOX_ES, STOCK_ES, READ_ES, CONTENT_RULES, pageTotals } from "../data/amazonPages.js";

const eur = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
const money = (v) => (v == null ? "—" : eur.format(v));
const p0 = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 0 });
const stars = (r, n) => (r == null ? "—" : `${r.toFixed(1)}★${n != null ? ` (${num(n)})` : ""}`);
const yes = (v) => (v ? "Sí" : "No");

const statusChip = (map, key) => { const s = map[key] || { label: key || "—", tone: "neutral" }; return chip(s.label, `status ${s.tone}`); };

const CSV = [
  { label: "ASIN", key: "asin" }, { label: "Marca", value: (r) => r.brand || r.amazon_brand || "" },
  { label: "Modelo", value: (r) => r.model || "" }, { label: "Título Amazon", value: (r) => r.title || "" },
  { label: "Precio (EUR)", value: (r) => r.price ?? "" }, { label: "Precio tachado (EUR)", value: (r) => r.list_price ?? "" },
  { label: "Tipo precio tachado", value: (r) => r.list_price_type || "" },
  { label: "Buy Box", value: (r) => BUYBOX_ES[r.buybox].label }, { label: "Vendedor Buy Box", value: (r) => r.buybox_seller || "" },
  { label: "Envío Buy Box", value: (r) => r.buybox_ships_from || "" },
  { label: "Ofertas", value: (r) => r.other_offers_count ?? "" }, { label: "Oferta más baja (EUR)", value: (r) => r.other_offers_from ?? "" },
  { label: "Disponibilidad", value: (r) => r.availability || "" }, { label: "Cupón", value: (r) => r.coupon || "" },
  { label: "Oferta / badge", value: (r) => r.deal_badge || "" }, { label: "Amazon's Choice", value: (r) => yes(r.amazons_choice) },
  { label: "Comprados mes pasado", value: (r) => r.bought_last_month ?? "" },
  { label: "Valoración", value: (r) => r.rating ?? "" }, { label: "Nº valoraciones", value: (r) => r.rating_count ?? "" },
  { label: "Imágenes", value: (r) => r.image_count ?? "" }, { label: "Viñetas", value: (r) => r.bullet_count ?? "" },
  { label: "Descripción (caracteres)", value: (r) => r.description_chars ?? "" }, { label: "A+", value: (r) => yes(r.has_aplus) },
  { label: "Vídeo", value: (r) => yes(r.has_video) }, { label: "BSR", value: (r) => r.sales_rank ?? "" },
  { label: "Categoría BSR", value: (r) => r.sales_rank_category || "" }, { label: "Leída", value: (r) => r.data_observed_at || "" },
  { label: "Último intento", value: (r) => READ_ES[r.last_status]?.label || r.last_status || "" },
];

function priceCell(r) {
  if (r.price == null) return h("span", { class: "muted" }, "—");
  const ch = r.priceChange;
  return h("div", {}, h("strong", {}, money(r.price)),
    r.list_price != null && h("s", { class: "muted small", title: r.list_price_type === "recommended" ? "Precio recomendado" : "Precio anterior" }, " " + money(r.list_price)),
    ch != null && Math.abs(ch) >= 0.005 && h("div", {}, chip(`${ch > 0 ? "+" : ""}${p0.format(ch)} vs lectura anterior`, `status ${ch > 0 ? "warn" : "ok"}`)));
}

function contentCell(r) {
  if (!r.dataAt) return "—";
  return h("div", { class: "small" },
    `${r.image_count ?? 0} img · ${r.bullet_count ?? 0} viñetas`,
    h("div", {}, r.has_aplus ? chip("A+", "status ok") : chip("Sin A+", "status bad"), " ",
      !!r.has_video && chip("Vídeo", "status ok")));
}

function histogram(hg) {
  if (!hg) return null;
  return h("div", { class: "histo" }, ["5", "4", "3", "2", "1"].map((k) => h("div", { class: "histo-row" },
    h("span", { class: "small" }, `${k}★`),
    h("div", { class: "histo-bar" }, h("div", { style: `width:${Math.max(0, Math.min(100, hg[k] ?? 0))}%` })),
    h("span", { class: "small muted" }, `${hg[k] ?? 0}%`))));
}

let detailEl = null;
function closeDetail() { if (detailEl) { detailEl.remove(); detailEl = null; } document.removeEventListener("keydown", esc); }
function esc(e) { if (e.key === "Escape") closeDetail(); }

function openDetail(r) {
  closeDetail();
  const body = h("div", { class: "drawer-body" },
    h("div", { class: "drawer-head" }, thumb(r.main_image, r.asin),
      h("div", {},
        h("div", { class: "prod-title" }, h("strong", {}, r.model || r.asin), r.brand && chip(r.brand)),
        h("p", {}, r.title || h("span", { class: "muted" }, "Sin título leído")),
        h("p", { class: "muted small" }, `ASIN ${r.asin} · leída ${dateTime(r.data_observed_at) || "nunca"}`,
          r.delivery_location && ` · ${r.delivery_location}`),
        extLink(`https://www.amazon.es/dp/${encodeURIComponent(r.asin)}`, "Ver en Amazon.es ↗", "btn small"))),
    r.last_status !== "ok" && h("p", { class: "notice warn" }, `Último intento: ${READ_ES[r.last_status]?.label || r.last_status}. `,
      r.last_status_detail || "", r.dataAt ? " Se muestran los datos de la última lectura correcta." : ""),
    h("div", { class: "kpis" },
      kpi("Precio", money(r.price), r.list_price != null ? `${r.list_price_type === "recommended" ? "PVPR" : "Antes"} ${money(r.list_price)}` : ""),
      kpi("Buy Box", BUYBOX_ES[r.buybox].label, [r.buybox_seller, r.buybox_ships_from && `envío ${r.buybox_ships_from}`].filter(Boolean).join(" · ")),
      kpi("Ofertas", r.other_offers_count ?? "—", r.other_offers_from != null ? `desde ${money(r.other_offers_from)}` : ""),
      kpi("Valoración", stars(r.rating), r.rating_count != null ? `${num(r.rating_count)} valoraciones` : ""),
      kpi("BSR", r.sales_rank ? num(r.sales_rank) : "—", r.sales_rank_category || "")),
    h("p", { class: "small" }, [r.availability, r.coupon && `Cupón: ${r.coupon}`, r.deal_badge, !!r.amazons_choice && "Amazon's Choice",
      r.best_seller_badge, r.bought_last_month && `${num(r.bought_last_month)}+ comprados el mes pasado`].filter(Boolean).join(" · ")),
    h("h3", {}, `Vendedores (${r.offers.length})`),
    r.offers.length ? h("div", { class: "table-scroll" }, h("table", { class: "table compact" },
      h("thead", {}, h("tr", {}, ["Vendedor", "Precio", "Estado", "Envío", "Valoración vendedor", "Entrega"].map((t, i) => h("th", { class: i === 1 ? "num" : "" }, t)))),
      h("tbody", {}, r.offers.map((o) => h("tr", {},
        h("td", {}, !!o.is_buybox && chip("Buy Box", "status ok"), " ", o.seller || "—"),
        h("td", { class: "num" }, money(o.price)), h("td", {}, o.condition || "—"),
        h("td", {}, o.fba ? "Amazon (FBA)" : o.ships_from || "—"),
        h("td", { class: "small" }, o.seller_rating != null ? `${o.seller_rating}★ · ${num(o.seller_ratings_count)} · ${o.seller_positive_pct ?? "—"}% positivas` : "—"),
        h("td", { class: "small muted" }, o.delivery || "—")))))) : h("p", { class: "muted small" },
      r.other_offers_count ? "El panel de vendedores no se pudo abrir en la última lectura." : "Solo hay una oferta."),
    h("h3", {}, "Contenido"),
    h("p", { class: "small" }, `${r.image_count ?? 0} imágenes (objetivo ${CONTENT_RULES.images}) · ${r.bullet_count ?? 0} viñetas (objetivo ${CONTENT_RULES.bullets}) · `,
      `descripción ${num(r.description_chars ?? 0)} caracteres · A+ ${yes(r.has_aplus)} · Brand Story ${yes(r.has_brand_story)} · vídeo ${yes(r.has_video)} · variaciones ${yes(r.has_variations)}`),
    r.gaps.length > 0 && h("p", {}, r.gaps.map((g) => chip(g, "status warn"))),
    h("h3", {}, "Valoraciones"),
    histogram(r.rating_histogram),
    h("h3", {}, `Opiniones vistas en la ficha (${r.reviews.length})`),
    h("p", { class: "muted small" }, "Amazon muestra unas 8-13 opiniones por ficha sin iniciar sesión; se guardan sin el nombre del autor."),
    r.reviews.slice(0, 30).map((v) => h("article", { class: "review" },
      h("div", {}, h("strong", {}, `${v.rating ?? "—"}★ `), v.title || "",
        h("span", { class: "muted small" }, ` · ${v.review_date || "sin fecha"}${v.country ? ` · ${v.country}` : ""}${v.verified ? " · compra verificada" : ""}${v.translated ? " · traducida" : ""}${v.helpful_votes ? ` · ${v.helpful_votes} útiles` : ""}`)),
      v.variant && h("div", { class: "muted small" }, v.variant),
      v.body && h("p", { class: "small" }, v.body.length > 600 ? v.body.slice(0, 600) + "…" : v.body))),
    r.history.length > 1 && h("h3", {}, "Historial (90 días)"),
    r.history.length > 1 && h("div", { class: "table-scroll" }, h("table", { class: "table compact" },
      h("thead", {}, h("tr", {}, ["Fecha", "Precio", "Buy Box", "Ofertas", "Stock", "Valoración", "BSR"].map((t) => h("th", {}, t)))),
      h("tbody", {}, [...r.history].reverse().slice(0, 60).map((x) => h("tr", {},
        h("td", { class: "nowrap" }, dateTime(x.observed_at)), h("td", {}, money(x.price != null ? Number(x.price) : null)),
        h("td", {}, x.has_buybox ? (x.sold_by_amazon ? "Amazon" : x.buybox_seller || "—") : "Sin Buy Box"),
        h("td", {}, x.other_offers_count ?? "—"), h("td", {}, STOCK_ES[x.availability_status]?.label || "—"),
        h("td", {}, stars(x.rating, x.rating_count)), h("td", {}, x.sales_rank ? num(x.sales_rank) : "—")))))));
  detailEl = h("div", { class: "drawer-backdrop", onclick: (e) => { if (e.target === detailEl) closeDetail(); } },
    h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": r.asin },
      h("button", { class: "drawer-close", "aria-label": "Cerrar", onclick: closeDetail }, "×"), body));
  document.body.append(detailEl);
  document.addEventListener("keydown", esc);
  detailEl.querySelector(".drawer-close").focus();
}

export default {
  id: "amazon-pages",
  title: "Amazon.es: fichas",
  status: "ready",
  description: "Precio, Buy Box, vendedores, stock, contenido y opiniones de cada ASIN en Amazon.es.",
  render({ cat, params, set }) {
    const ap = cat.amazonPages;
    const header = pageHeader("Amazon.es: fichas",
      "Lo que muestra la ficha pública de cada ASIN de TP-Link, Tapo y Mercusys: precio, quién tiene la Buy Box, otros vendedores, " +
      "stock, contenido y opiniones. Se lee despacio desde un ordenador en España; una ficha sin leer no significa que no exista.");
    if (!ap) {
      return [header, emptyState(cat.mode === "supabase"
        ? "Aún no hay lecturas de fichas de Amazon.es. Se cargan con «python -m tri.cli amazon-pages» desde el ordenador configurado (ver docs/amazon_pages.md)."
        : "Las lecturas de Amazon.es solo se muestran con Supabase (datos en vivo): no se guardan en el repositorio público.")];
    }
    const q = fold(params.q || "");
    const rows = ap.rows.filter((r) => (!params.brand || (r.brand || r.amazon_brand) === params.brand)
      && (!params.buybox || r.buybox === params.buybox)
      && (!params.stock || r.availability_status === params.stock)
      && (!params.gaps || (params.gaps === "any" ? r.gaps.length > 0 : params.gaps === "aplus" ? r.dataAt && !r.has_aplus : r.gaps.length === 0))
      && (!q || fold([r.asin, r.model, r.title, r.buybox_seller].join(" ")).includes(q)));
    const sorts = {
      bsr: (a, b) => (a.sales_rank ?? 1e12) - (b.sales_rank ?? 1e12),
      price: (a, b) => (b.price ?? -1) - (a.price ?? -1),
      rating: (a, b) => (a.rating ?? 9) - (b.rating ?? 9),
      offers: (a, b) => (b.other_offers_count ?? -1) - (a.other_offers_count ?? -1),
    };
    rows.sort(sorts[params.sort] || sorts.bsr);
    const t = pageTotals(rows);
    const brands = [...new Set(ap.rows.map((r) => r.brand || r.amazon_brand).filter(Boolean))].sort();
    const show = rows.slice(0, 400);
    const filterKeys = ["q", "brand", "buybox", "stock", "gaps"];
    const share = (n) => (t.read ? p0.format(n / t.read) : "—");
    const search = h("input", { type: "search", class: "search", placeholder: "Buscar ASIN, modelo, título, vendedor…", value: params.q || "",
      "aria-label": "Buscar", dataset: { focusKey: "search" },
      oninput: debounce((e) => set({ q: e.target.value }, { keepFocus: "search" }), 250) });

    return [
      header,
      h("div", { class: "filters" },
        search,
        select("Marca", brands, params.brand, (v) => set({ brand: v })),
        select("Buy Box", Object.entries(BUYBOX_ES).map(([k, v]) => [k, v.label]), params.buybox, (v) => set({ buybox: v })),
        select("Stock", Object.entries(STOCK_ES).map(([k, v]) => [k, v.label]), params.stock, (v) => set({ stock: v })),
        select("Contenido", [["any", "Con huecos"], ["aplus", "Sin A+"], ["ok", "Completo"]], params.gaps, (v) => set({ gaps: v })),
        select("Orden", [["bsr", "BSR"], ["price", "Precio"], ["rating", "Peor valoración"], ["offers", "Más ofertas"]], params.sort, (v) => set({ sort: v === "bsr" ? "" : v })),
        filterKeys.some((k) => params[k]) && h("button", { class: "btn link", onclick: () => set(Object.fromEntries(filterKeys.map((k) => [k, ""]))) }, "Quitar filtros"),
        h("button", { class: "btn", onclick: () => downloadCsv("TRI_amazon_fichas.csv", CSV, rows) }, "Exportar CSV")),
      h("div", { class: "kpis" },
        kpi("Fichas leídas", `${num(t.read)} / ${num(t.asins)}`),
        kpi("Buy Box Amazon", share(t.amazon), `${num(t.amazon)} ASIN`),
        kpi("Buy Box de terceros", t.thirdParty, share(t.thirdParty), t.thirdParty ? "warn" : ""),
        kpi("Sin Buy Box", t.noBuybox, share(t.noBuybox), t.noBuybox ? "warn" : ""),
        kpi("Agotadas", t.outOfStock, share(t.outOfStock), t.outOfStock ? "warn" : ""),
        kpi("Valoración media", t.rating != null ? `${t.rating.toFixed(2)}★` : "—",
          `${num(t.votes)} valoraciones · ${num(t.badRecent)} opiniones ≤2★ en 30 días`, t.badRecent ? "warn" : ""),
        kpi("Sin A+", t.noAplus, share(t.noAplus), t.noAplus ? "warn" : "")),
      rows.length ? h("section", { class: "card" },
        h("h2", {}, `Por ASIN (${num(rows.length)})`),
        rows.length > show.length && h("p", { class: "muted small" }, `Se muestran ${show.length}. El CSV incluye todos.`),
        h("div", { class: "table-scroll" }, h("table", { class: "table compact clickable" },
          h("thead", {}, h("tr", {}, ["Producto", "ASIN", "Precio", "Buy Box", "Ofertas", "Stock", "Valoración", "Contenido", "BSR", "Leída"]
            .map((x, i) => h("th", { class: [2, 4, 8].includes(i) ? "num" : "" }, x)))),
          h("tbody", {}, show.map((r) => h("tr", { onclick: () => openDetail(r), tabindex: 0, onkeydown: (e) => { if (e.key === "Enter") openDetail(r); } },
            h("td", {}, r.model ? h("strong", {}, r.model) : h("span", { class: "muted small" }, r.title ? r.title.slice(0, 70) : "Sin mapear"),
              (r.brand || r.amazon_brand) && h("span", { class: "muted small" }, ` · ${r.brand || r.amazon_brand}`),
              r.mapping_method === "unmapped" && h("div", {}, chip("Sin mapear", "status warn"))),
            h("td", { class: "nowrap mono" }, extLink(`https://www.amazon.es/dp/${encodeURIComponent(r.asin)}`, r.asin)),
            h("td", { class: "num" }, priceCell(r)),
            h("td", {}, statusChip(BUYBOX_ES, r.buybox), r.buybox === "third_party" && h("div", { class: "muted small" }, r.buybox_seller)),
            h("td", { class: "num" }, r.other_offers_count ?? "—", r.other_offers_from != null && h("div", { class: "muted small" }, `desde ${money(r.other_offers_from)}`)),
            h("td", {}, r.availability_status ? statusChip(STOCK_ES, r.availability_status) : "—"),
            h("td", { class: "nowrap" }, stars(r.rating, r.rating_count)),
            h("td", {}, contentCell(r)),
            h("td", { class: "num" }, r.sales_rank ? num(r.sales_rank) : "—"),
            h("td", { class: "nowrap small" }, r.dataAt ? dateTime(r.data_observed_at) : "—",
              r.last_status !== "ok" && h("div", {}, statusChip(READ_ES, r.last_status))))))))) : emptyState("Ningún ASIN coincide con los filtros."),
      h("p", { class: "muted small" }, "Buy Box = la oferta destacada con el botón «Añadir a la cesta». Objetivos de contenido de TRI: ",
        `${CONTENT_RULES.images} imágenes, ${CONTENT_RULES.bullets} viñetas, A+ y vídeo.`),
    ];
  },
};
