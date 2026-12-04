// Builds the in-memory catalogue from the rows of the web views (web_variants, web_listings, web_runs).
// Pure functions, no DOM: shared by the local snapshot and Supabase sources and covered by tests.

import { fold, parseDate } from "../core/format.js";

export const OFFICIAL_FOUND_ON = new Set(["detail", "listing", "both"]);

/** Main retailers first (CLAUDE.md), then the official Tapo store, then anything new alphabetically. */
export const RETAILER_ORDER = ["Amazon", "MediaMarkt", "PcComponentes", "El Corte Inglés", "Carrefour", "FNAC",
  "Worten", "Alcampo", "Tienda Oficial Tapo"];

export const BRAND_ORDER = ["TP-Link", "Tapo", "Mercusys"];

export function originOf(foundOn) {
  if (OFFICIAL_FOUND_ON.has(foundOn)) return "official";
  if (foundOn === "manual") return "manual";
  if (foundOn === "search") return "search";
  return "other";
}

export function retailerRank(name) {
  const i = RETAILER_ORDER.indexOf(name);
  return i === -1 ? RETAILER_ORDER.length : i;
}

export function sortByOrder(values, order) {
  const idx = (v) => { const i = order.indexOf(v); return i === -1 ? order.length : i; };
  return [...values].sort((a, b) => idx(a) - idx(b) || String(a).localeCompare(String(b), "es"));
}

function tagsOf(raw) {
  if (Array.isArray(raw)) return raw;
  if (!raw) return [];
  try { const v = JSON.parse(raw); return Array.isArray(v) ? v : []; } catch { return String(raw).split(",").map((s) => s.trim()).filter(Boolean); }
}

export function buildCatalogue({ variants = [], listings = [], runs = [], observations = [], generated_at = null } = {}) {
  // Latest state of each retailer page (price, reviews, content), or null when never visited.
  const obsByListing = new Map(observations.map((o) => [o.listing_id, o]));
  const listingsByVariant = new Map();
  for (const l of listings) {
    const row = { ...l, origin: originOf(l.found_on), obs: obsByListing.get(l.listing_id) || null };
    if (!listingsByVariant.has(l.variant_id)) listingsByVariant.set(l.variant_id, []);
    listingsByVariant.get(l.variant_id).push(row);
  }

  // Group variants by canonical product: retail remodels (TC70…) join their Tapo equivalent (C200…).
  const groups = new Map();
  for (const v of variants) {
    const key = v.canonical_product_id ?? v.product_id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(v);
  }

  const products = [];
  const allListings = [];
  for (const [id, rows] of groups) {
    const base = rows.find((r) => r.product_id === id) || rows[0];
    const aliases = [...new Set(rows.filter((r) => r.retail_equivalent_of).map((r) => r.web_model))].sort();
    const product = {
      id,
      brand: base.brand ?? null,
      section: base.section ?? null,
      category: base.category ?? null,
      subcategory: base.subcategory ?? null,
      model: base.retail_equivalent_of || base.model,
      name: base.product_name ?? null,
      officialUrl: base.official_url ?? null,
      imageUrl: base.image_url ?? null,
      tags: tagsOf(base.site_tags),
      aliases,
      extractedAt: parseDate(base.extracted_at),
      variants: [],
    };
    const sorted = [...rows].sort((a, b) =>
      (a.retail_equivalent_of ? 1 : 0) - (b.retail_equivalent_of ? 1 : 0) ||
      (a.pack_size ?? 1) - (b.pack_size ?? 1) || a.variant_id - b.variant_id);
    for (const r of sorted) {
      const vl = (listingsByVariant.get(r.variant_id) || []).sort((a, b) =>
        retailerRank(a.retailer) - retailerRank(b.retailer) ||
        String(a.retailer).localeCompare(String(b.retailer), "es") || a.listing_id - b.listing_id);
      const variant = {
        id: r.variant_id,
        productId: r.product_id,
        retailModel: r.retail_equivalent_of ? r.web_model : null,
        label: r.variant_label || null,
        packSize: r.pack_size ?? 1,
        hardwareVersion: r.hardware_version || null,
        url: r.variant_url || r.official_url || null,
        imageUrl: r.variant_image_url || r.image_url || null,
        sourceVariantId: r.source_variant_id || null,
        wtbStatus: r.wtb_status || "unknown",
        listings: vl,
      };
      for (const l of vl) {
        l.product = product;
        l.variant = variant;
        allListings.push(l);
      }
      product.variants.push(variant);
    }
    finishProduct(product);
    products.push(product);
  }

  products.sort((a, b) =>
    (a.section || "").localeCompare(b.section || "", "es") ||
    (a.category || "").localeCompare(b.category || "", "es") ||
    a.model.localeCompare(b.model, "es", { numeric: true }));

  const retailers = sortByOrder([...new Set(allListings.map((l) => l.retailer))], RETAILER_ORDER);
  const brands = sortByOrder([...new Set(products.map((p) => p.brand).filter(Boolean))], BRAND_ORDER);
  const sections = [...new Set(products.map((p) => p.section).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
  const categories = [...new Set(products.map((p) => p.category).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
  const lastRun = runs
    .map((r) => ({ ...r, finished: parseDate(r.finished_at) }))
    .filter((r) => r.finished && r.status === "completed")
    .sort((a, b) => b.finished - a.finished)[0] || null;

  return {
    products, listings: allListings, retailers, brands, sections, categories,
    variantsCount: products.reduce((n, p) => n + p.variants.length, 0),
    generatedAt: parseDate(generated_at), lastRun, runs,
  };
}

function finishProduct(p) {
  const all = p.variants.flatMap((v) => v.listings);
  p.officialRetailers = [...new Set(all.filter((l) => l.origin === "official").map((l) => l.retailer))];
  p.otherRetailers = [...new Set(all.filter((l) => l.origin !== "official").map((l) => l.retailer))];
  p.listingCount = all.length;
  p.officialCount = all.filter((l) => l.origin === "official").length;
  p.searchCount = all.filter((l) => l.origin === "search").length;
  p.variantsWithoutLinks = p.variants.filter((v) => v.listings.length === 0).length;
  p.linkStatus = linkStatus(all);
  p.searchText = fold([
    p.model, p.name, p.brand, p.category, p.subcategory, ...p.aliases, ...p.tags,
    ...p.variants.flatMap((v) => [v.label, v.hardwareVersion, v.sourceVariantId, v.retailModel]),
    ...all.flatMap((l) => [l.asin, l.retailer_product_id]),
  ].filter(Boolean).join(" "));
}

/** "official" = at least one official link; "unofficial" = only manual/search; "none" = no link at all. */
export function linkStatus(listings) {
  if (listings.some((l) => l.origin === "official")) return "official";
  if (listings.length) return "unofficial";
  return "none";
}

export const LINK_STATUS_ES = {
  official: "Con enlaces oficiales",
  unofficial: "Solo enlaces no oficiales",
  none: "Sin enlaces",
};

/** Search + filters shared by modules. Every term must match (model, TC alias, name, ASIN…). */
export function filterProducts(products, { q = "", brand = "", section = "", category = "", retailer = "", links = "" } = {}) {
  const terms = fold(q).split(" ").filter(Boolean);
  return products.filter((p) =>
    (!brand || p.brand === brand) &&
    (!section || p.section === section) &&
    (!category || p.category === category) &&
    (!retailer || p.officialRetailers.includes(retailer) || p.otherRetailers.includes(retailer)) &&
    (!links || p.linkStatus === links) &&
    terms.every((t) => p.searchText.includes(t)));
}
