// Retail scorecard: four pillars and an overall score, per product × retailer, aggregated by product,
// retailer and category. A pillar is only scored where there is real data; elsewhere it stays null
// ("sin datos") and the coverage tracker says why. Nothing is estimated or invented.
//
// Price, Trust and Content use the latest retailer page observation of each listing (listing.obs, from the
// web_observations view). Their rules are PROVISIONAL and kept here, in one place, so they are easy to tune.

import { fold } from "../core/format.js";

export const PILLARS = [
  {
    id: "presence", label: "Presence & Discoverability", short: "Presence", status: "live",
    how: "Presencia de cada producto en cada tienda según los enlaces de compra: ficha de producto enlazada " +
      "desde la web oficial = 100; ficha encontrada por búsqueda web o añadida a mano = 75; solo enlace genérico " +
      "(búsqueda o categoría de la tienda) = 30; sin enlace = 0. La posición en el buscador de cada tienda aún no se mide.",
  },
  {
    id: "price", label: "Price", short: "Price", status: "partial",
    how: "Provisional. Precio actual frente a un precio de referencia de la misma variante: el PVPR que muestra la " +
      "Tienda Oficial Tapo o, si no hay, el precio normal de esa tienda; si tampoco, el precio más bajo visto en otra " +
      "tienda. Igual o por debajo de la referencia = 100; cada 1 % por encima resta 4 puntos (25 % o más = 0). " +
      "Sin precio de referencia o sin precio leído: sin datos.",
  },
  {
    id: "trust", label: "Trust & Social Proof", short: "Trust", status: "partial",
    how: "Provisional. 60 % valoración media (3★ o menos = 0, 5★ = 100) y 40 % número de opiniones " +
      "(escala logarítmica, 100 opiniones o más = 100). Ficha sin opiniones = 0. Si la tienda no muestra opiniones: sin datos.",
  },
  {
    id: "content", label: "Content & Conversion", short: "Content", status: "partial",
    how: "Provisional. Título con el modelo 15; imágenes 25 (6 o más = 25); descripción 20 (500+ caracteres = 20, " +
      "150+ = 10); especificaciones 15; vídeo 10; en stock 15 (reserva 7).",
  },
];

/** Equal weights for now; the overall score uses only the pillars that have data. */
export const WEIGHTS = { presence: 0.25, price: 0.25, trust: 0.25, content: 0.25 };

export const PRESENCE_POINTS = { officialProduct: 100, unofficialProduct: 75, generic: 30, none: 0 };

export const PRICE_RULES = { pointsPerPctAbove: 4 };
export const TRUST_RULES = { ratingWeight: 0.6, volumeWeight: 0.4, ratingFloor: 3, fullVolume: 100 };
export const CONTENT_POINTS = { title: 15, images: 25, fullImages: 6, description: 20, descriptionFull: 500,
  descriptionMin: 150, specs: 15, video: 10, inStock: 15, preorder: 7 };

/** Retailers that only sell some brands. */
const RETAILER_BRANDS = { "Tienda Oficial Tapo": ["Tapo"] };

export function retailerApplies(retailer, product) {
  const only = RETAILER_BRANDS[retailer];
  return !only || only.includes(product.brand);
}

const clamp = (x, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));
const isNum = (x) => typeof x === "number" && Number.isFinite(x);

function mean(values) {
  const v = values.filter((x) => x !== null && x !== undefined);
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
}

const listingsAt = (product, retailer) =>
  product.variants.flatMap((v) => v.listings).filter((l) => l.retailer === retailer);

// ---------------------------------------------------------------- Presence

export function presenceFor(product, retailer) {
  const ls = listingsAt(product, retailer);
  if (ls.some((l) => l.origin === "official" && l.link_type === "product")) return PRESENCE_POINTS.officialProduct;
  if (ls.some((l) => l.link_type === "product")) return PRESENCE_POINTS.unofficialProduct;
  if (ls.length) return PRESENCE_POINTS.generic;
  return PRESENCE_POINTS.none;
}

// ---------------------------------------------------------------- Price

/** Reference price of a variant: PVPR shown anywhere, else official store regular price, else lowest elsewhere. */
export function referencePrice(variant, excludeListing = null) {
  const obs = variant.listings.map((l) => [l, l.obs]).filter(([, o]) => o && isNum(o.price));
  const pvpr = obs.map(([, o]) => o.recommended_price).filter(isNum);
  if (pvpr.length) return { value: Math.max(...pvpr), basis: "PVPR" };
  const official = obs.filter(([l]) => l.is_official_store).map(([, o]) => (isNum(o.regular_price) ? o.regular_price : o.price));
  if (official.length && !(excludeListing && excludeListing.is_official_store)) {
    return { value: Math.max(...official), basis: "precio de la tienda oficial" };
  }
  const others = obs.filter(([l]) => l !== excludeListing).map(([, o]) => o.price);
  if (others.length) return { value: Math.min(...others), basis: "precio más bajo en otra tienda" };
  return null;
}

export function priceScore(listing) {
  const o = listing.obs;
  if (!o || !isNum(o.price) || !listing.variant) return null;
  const ref = referencePrice(listing.variant, listing);
  if (!ref || !(ref.value > 0)) return null;
  const pctAbove = (o.price / ref.value - 1) * 100;
  return pctAbove <= 0 ? 100 : clamp(100 - pctAbove * PRICE_RULES.pointsPerPctAbove, 0, 100);
}

// ---------------------------------------------------------------- Trust

export function trustScore(listing) {
  const o = listing.obs;
  if (!o || !isNum(o.review_count)) return null;
  if (o.review_count === 0) return 0;
  const r = isNum(o.rating) ? clamp((o.rating - TRUST_RULES.ratingFloor) / (5 - TRUST_RULES.ratingFloor)) : 0;
  const vol = clamp(Math.log10(1 + o.review_count) / Math.log10(1 + TRUST_RULES.fullVolume));
  return 100 * (TRUST_RULES.ratingWeight * r + TRUST_RULES.volumeWeight * vol);
}

// ---------------------------------------------------------------- Content

/** Last token of the model (C230, BE65, AX55…) appears in the retailer's title. */
export function titleHasModel(title, model) {
  if (!title || !model) return false;
  const key = fold(model).split(" ").filter(Boolean).pop()?.replace(/[^a-z0-9]/g, "");
  return Boolean(key) && fold(title).replace(/[^a-z0-9]/g, "").includes(key);
}

export function contentScore(listing) {
  const o = listing.obs;
  if (!o || (o.title == null && o.image_count == null && o.description_chars == null)) return null;
  const P = CONTENT_POINTS;
  let s = 0;
  if (titleHasModel(o.title, listing.product?.model)) s += P.title;
  if (isNum(o.image_count)) s += P.images * clamp(o.image_count / P.fullImages);
  if (isNum(o.description_chars)) s += o.description_chars >= P.descriptionFull ? P.description : o.description_chars >= P.descriptionMin ? P.description / 2 : 0;
  if (o.has_specs) s += P.specs;
  if (o.has_video) s += P.video;
  if (o.availability === "in_stock") s += P.inStock;
  else if (o.availability === "preorder") s += P.preorder;
  return s;
}

const LISTING_SCORERS = { price: priceScore, trust: trustScore, content: contentScore };

/** Pillar value of one product at one retailer: mean over its listings there that have data. */
function dataPillarFor(product, retailer, pillar) {
  return mean(listingsAt(product, retailer).map(LISTING_SCORERS[pillar]));
}

// ---------------------------------------------------------------- Aggregation

export function overall(scores) {
  const live = PILLARS.filter((p) => scores[p.id] !== null && scores[p.id] !== undefined);
  if (!live.length) return { value: null, basis: 0 };
  const w = live.reduce((s, p) => s + WEIGHTS[p.id], 0);
  return { value: live.reduce((s, p) => s + scores[p.id] * WEIGHTS[p.id], 0) / w, basis: live.length };
}

function card(values) {
  const scores = { presence: null, price: null, trust: null, content: null, ...values };
  const o = overall(scores);
  return { ...scores, overall: o.value, basis: o.basis };
}

const DATA_PILLARS = ["price", "trust", "content"];

function cellsFor(product, retailer) {
  return {
    presence: presenceFor(product, retailer),
    ...Object.fromEntries(DATA_PILLARS.map((k) => [k, dataPillarFor(product, retailer, k)])),
  };
}

/** Scores of one product, optionally restricted to one retailer. */
export function productScore(product, retailers, retailer = "") {
  const rs = (retailer ? [retailer] : retailers).filter((r) => retailerApplies(r, product));
  if (!rs.length) return card({});
  const cells = rs.map((r) => cellsFor(product, r));
  return card(Object.fromEntries(["presence", ...DATA_PILLARS].map((k) => [k, mean(cells.map((c) => c[k]))])));
}

/** One row per retailer, over the given products. `withData` counts products with a value per pillar. */
export function retailerScores(products, retailers) {
  return retailers.map((r) => {
    const ps = products.filter((p) => retailerApplies(r, p));
    const cells = ps.map((p) => cellsFor(p, r));
    const values = cells.map((c) => c.presence);
    return {
      retailer: r,
      products: ps.length,
      listed: values.filter((v) => v > 0).length,
      direct: values.filter((v) => v >= PRESENCE_POINTS.unofficialProduct).length,
      withData: Object.fromEntries(DATA_PILLARS.map((k) => [k, cells.filter((c) => c[k] !== null).length])),
      ...card(Object.fromEntries(["presence", ...DATA_PILLARS].map((k) => [k, mean(cells.map((c) => c[k]))]))),
    };
  });
}

/** One row per category, over the given products and retailers. */
export function categoryScores(products, retailers, retailer = "") {
  const groups = new Map();
  for (const p of products) {
    const key = `${p.section || ""}\u0000${p.category || "Sin categoría"}`;
    if (!groups.has(key)) groups.set(key, { section: p.section, category: p.category || "Sin categoría", products: [] });
    groups.get(key).products.push(p);
  }
  return [...groups.values()].map((g) => {
    const per = g.products.map((p) => productScore(p, retailers, retailer));
    return { ...g, count: g.products.length,
      ...card(Object.fromEntries(["presence", ...DATA_PILLARS].map((k) => [k, mean(per.map((s) => s[k]))]))) };
  });
}

export function summaryScores(products, retailers) {
  const per = products.map((p) => productScore(p, retailers));
  return card(Object.fromEntries(["presence", ...DATA_PILLARS].map((k) => [k, mean(per.map((s) => s[k]))])));
}
