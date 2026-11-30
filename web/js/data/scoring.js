// Retail scorecard: four pillars and an overall score, per product × retailer, aggregated by product,
// retailer and category. Only pillars with real data are scored; the others stay null ("pendiente") and
// the overall score says how many pillars it is based on. Nothing is estimated or invented.

export const PILLARS = [
  {
    id: "presence", label: "Presence & Discoverability", short: "Presence", status: "live",
    how: "Presencia de cada producto en cada tienda según los enlaces de compra: ficha de producto enlazada " +
      "desde la web oficial = 100; ficha encontrada por búsqueda web o añadida a mano = 75; solo enlace genérico " +
      "(búsqueda o categoría de la tienda) = 30; sin enlace = 0. La posición en el buscador de cada tienda aún no se mide.",
  },
  {
    id: "price", label: "Price", short: "Price", status: "pending",
    how: "Pendiente: precio actual frente al PVP y entre tiendas. Fuente prevista: Amazon PA-API; " +
      "MediaMarkt, PcComponentes y el resto sin fuente de precio todavía.",
  },
  {
    id: "trust", label: "Trust & Social Proof", short: "Trust", status: "pending",
    how: "Pendiente: valoración media y número de opiniones por tienda.",
  },
  {
    id: "content", label: "Content & Conversion", short: "Content", status: "pending",
    how: "Pendiente: título, imágenes, descripción y especificaciones de la ficha de la tienda frente a la oficial; stock.",
  },
];

/** Equal weights for now; the overall score uses only the pillars that have data. */
export const WEIGHTS = { presence: 0.25, price: 0.25, trust: 0.25, content: 0.25 };

export const PRESENCE_POINTS = { officialProduct: 100, unofficialProduct: 75, generic: 30, none: 0 };

/** Retailers that only sell some brands. */
const RETAILER_BRANDS = { "Tienda Oficial Tapo": ["Tapo"] };

export function retailerApplies(retailer, product) {
  const only = RETAILER_BRANDS[retailer];
  return !only || only.includes(product.brand);
}

export function presenceFor(product, retailer) {
  const ls = product.variants.flatMap((v) => v.listings).filter((l) => l.retailer === retailer);
  if (ls.some((l) => l.origin === "official" && l.link_type === "product")) return PRESENCE_POINTS.officialProduct;
  if (ls.some((l) => l.link_type === "product")) return PRESENCE_POINTS.unofficialProduct;
  if (ls.length) return PRESENCE_POINTS.generic;
  return PRESENCE_POINTS.none;
}

export function overall(scores) {
  const live = PILLARS.filter((p) => scores[p.id] !== null && scores[p.id] !== undefined);
  if (!live.length) return { value: null, basis: 0 };
  const w = live.reduce((s, p) => s + WEIGHTS[p.id], 0);
  return { value: live.reduce((s, p) => s + scores[p.id] * WEIGHTS[p.id], 0) / w, basis: live.length };
}

function mean(values) {
  const v = values.filter((x) => x !== null && x !== undefined);
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
}

function card(pillarValues) {
  const scores = { presence: pillarValues.presence ?? null, price: null, trust: null, content: null };
  const o = overall(scores);
  return { ...scores, overall: o.value, basis: o.basis };
}

/** Scores of one product, optionally restricted to one retailer. */
export function productScore(product, retailers, retailer = "") {
  const rs = (retailer ? [retailer] : retailers).filter((r) => retailerApplies(r, product));
  if (!rs.length) return card({ presence: null });
  return card({ presence: mean(rs.map((r) => presenceFor(product, r))) });
}

/** One row per retailer, over the given products. */
export function retailerScores(products, retailers) {
  return retailers.map((r) => {
    const ps = products.filter((p) => retailerApplies(r, p));
    const values = ps.map((p) => presenceFor(p, r));
    return {
      retailer: r,
      products: ps.length,
      listed: values.filter((v) => v > 0).length,
      direct: values.filter((v) => v >= PRESENCE_POINTS.unofficialProduct).length,
      ...card({ presence: mean(values) }),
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
    return { ...g, count: g.products.length, ...card({ presence: mean(per.map((s) => s.presence)) }) };
  });
}

export function summaryScores(products, retailers) {
  return card({ presence: mean(products.map((p) => productScore(p, retailers).presence)) });
}
