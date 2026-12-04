// Amazon.es product pages (module amazon_pages): what each ASIN's public page showed at the last read.
// Pure functions (no DOM) so they can be tested with node.

import { parseDate } from "../core/format.js";

/** Who holds the featured offer ("Buy Box"). */
export const BUYBOX_ES = {
  amazon: { label: "Amazon", tone: "ok" },
  brand: { label: "Tienda oficial TP-Link", tone: "ok" },
  third_party: { label: "Tercero", tone: "warn" },
  none: { label: "Sin Buy Box", tone: "bad" },
  unread: { label: "Sin leer", tone: "neutral" },
};

export const STOCK_ES = {
  in_stock: { label: "En stock", tone: "ok" },
  limited: { label: "Pocas unidades", tone: "warn" },
  preorder: { label: "Reserva", tone: "neutral" },
  out_of_stock: { label: "Agotado", tone: "bad" },
  other: { label: "Otro", tone: "neutral" },
};

export const READ_ES = {
  ok: { label: "Leída", tone: "ok" },
  captcha: { label: "Captcha (pendiente)", tone: "warn" },
  not_found: { label: "Ficha no existe", tone: "bad" },
  error: { label: "Error de lectura", tone: "bad" },
};

const BRAND_STORE = /tp-?link|tapo|mercusys/i;

export function buyboxOf(p) {
  if (!p.data_observed_at) return "unread";
  if (!p.has_buybox) return "none";
  if (p.sold_by_amazon) return "amazon";
  if (BRAND_STORE.test(p.buybox_seller || "")) return "brand";
  return "third_party";
}

/** Content checks: what a complete Amazon page should have. Thresholds are TRI defaults, not Amazon rules. */
export const CONTENT_RULES = { images: 7, bullets: 5 };

export function contentGaps(p) {
  if (!p.data_observed_at) return [];
  const gaps = [];
  if (!p.has_aplus) gaps.push("Sin A+");
  if ((p.image_count ?? 0) < CONTENT_RULES.images) gaps.push(`${p.image_count ?? 0} imágenes`);
  if ((p.bullet_count ?? 0) < CONTENT_RULES.bullets) gaps.push(`${p.bullet_count ?? 0} viñetas`);
  if (!p.has_video) gaps.push("Sin vídeo");
  return gaps;
}

const byAsin = (rows) => {
  const m = new Map();
  for (const r of rows || []) {
    if (!m.has(r.asin)) m.set(r.asin, []);
    m.get(r.asin).push(r);
  }
  return m;
};

const json = (v) => {
  if (v == null || typeof v === "object") return v ?? null;
  try { return JSON.parse(v); } catch { return null; }
};

export function normalisePages(raw) {
  if (!raw || !(raw.pages || []).length) return null;
  const offers = byAsin(raw.offers), reviews = byAsin(raw.reviews), history = byAsin(raw.history);
  const rows = raw.pages.map((p) => {
    const hist = (history.get(p.asin) || []).map((x) => ({ ...x, at: parseDate(x.observed_at) }))
      .filter((x) => x.at).sort((a, b) => a.at - b.at);
    const prices = hist.filter((x) => x.price != null);
    const prev = prices.length > 1 ? prices[prices.length - 2].price : null;
    const price = p.price != null ? Number(p.price) : null;
    return {
      ...p,
      price, list_price: p.list_price != null ? Number(p.list_price) : null,
      other_offers_from: p.other_offers_from != null ? Number(p.other_offers_from) : null,
      rating_histogram: json(p.rating_histogram),
      buybox: buyboxOf(p),
      gaps: contentGaps(p),
      priceChange: price != null && prev != null && Number(prev) ? (price - Number(prev)) / Number(prev) : null,
      offers: (offers.get(p.asin) || []).map((o) => ({ ...o, price: o.price != null ? Number(o.price) : null }))
        .sort((a, b) => (a.position ?? 99) - (b.position ?? 99)),
      reviews: (reviews.get(p.asin) || []).sort((a, b) => String(b.review_date || "").localeCompare(String(a.review_date || ""))),
      history: hist,
      lastAttempt: parseDate(p.last_attempt_at),
      dataAt: parseDate(p.data_observed_at),
    };
  });
  return { rows, generatedAt: raw.generated_at || null };
}

/** KPI figures for a set of rows (only rows with a successful read count for page values). */
export function pageTotals(rows) {
  const read = rows.filter((r) => r.dataAt);
  const count = (f) => read.filter(f).length;
  const rated = read.filter((r) => r.rating != null && r.rating_count);
  const votes = rated.reduce((a, r) => a + r.rating_count, 0);
  const since = Date.now() - 30 * 86400000;
  return {
    asins: rows.length, read: read.length,
    amazon: count((r) => r.buybox === "amazon"), brand: count((r) => r.buybox === "brand"),
    thirdParty: count((r) => r.buybox === "third_party"), noBuybox: count((r) => r.buybox === "none"),
    outOfStock: count((r) => r.availability_status === "out_of_stock"),
    withOffers: count((r) => (r.other_offers_count ?? 0) > 1),
    noAplus: count((r) => !r.has_aplus), withGaps: count((r) => r.gaps.length > 0),
    rating: votes ? rated.reduce((a, r) => a + r.rating * r.rating_count, 0) / votes : null, votes,
    badRecent: read.reduce((a, r) => a + r.reviews.filter((v) => v.rating != null && v.rating <= 2
      && v.review_date && Date.parse(v.review_date) >= since).length, 0),
  };
}
