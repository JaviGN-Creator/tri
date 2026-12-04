// Single entry point for data: modules never know whether rows come from the snapshot or Supabase.

import { buildCatalogue } from "./model.js";
import { loadLocal } from "./local.js";
import { loadSupabase, loadAmazonSupabase } from "./supabase.js";
import { normaliseAmazon } from "./amazon.js";
import { normalisePages } from "./amazonPages.js";

const THUMBS = "img/products/";

/** Manifest of thumbnails downloaded from the official sites (`python -m tri.cli export-images`). Optional. */
async function loadThumbnails() {
  try {
    const res = await fetch(THUMBS + "index.json", { cache: "no-cache" });
    return res.ok ? await res.json() : {};
  } catch {
    return {};
  }
}

/** Use the local thumbnail when there is one; the official image URL stays available as `*SourceUrl`. */
export function applyThumbnails(cat, manifest) {
  const local = (url) => (url && manifest[url] ? THUMBS + manifest[url] : url);
  for (const p of cat.products) {
    p.imageSourceUrl = p.imageUrl;
    p.imageUrl = local(p.imageUrl);
    for (const v of p.variants) {
      v.imageSourceUrl = v.imageUrl;
      v.imageUrl = local(v.imageUrl);
    }
  }
  return cat;
}

/** Amazon data (Vendor SP-API + Amazon.es product pages) is optional: missing views or snapshot just leave the section empty. */
async function loadAmazon(auth) {
  try {
    if (auth.mode === "supabase") return await loadAmazonSupabase(auth.client);
    const res = await fetch("data/amazon.json", { cache: "no-cache" });
    return res.ok ? await res.json() : null;
  } catch (err) {
    console.warn("Amazon Vendor:", err.message || err);
    return null;
  }
}

export async function loadCatalogue(auth) {
  const [raw, thumbs, amazon] = await Promise.all([
    auth.mode === "supabase" ? loadSupabase(auth.client) : loadLocal(),
    loadThumbnails(),
    loadAmazon(auth),
  ]);
  const cat = applyThumbnails(buildCatalogue(raw), thumbs);
  cat.mode = auth.mode;
  cat.amazon = normaliseAmazon(amazon);
  cat.amazonPages = normalisePages(amazon);
  return cat;
}
