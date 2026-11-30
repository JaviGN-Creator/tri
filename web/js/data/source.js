// Single entry point for data: modules never know whether rows come from the snapshot or Supabase.

import { buildCatalogue } from "./model.js";
import { loadLocal } from "./local.js";
import { loadSupabase } from "./supabase.js";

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

export async function loadCatalogue(auth) {
  const [raw, thumbs] = await Promise.all([
    auth.mode === "supabase" ? loadSupabase(auth.client) : loadLocal(),
    loadThumbnails(),
  ]);
  const cat = applyThumbnails(buildCatalogue(raw), thumbs);
  cat.mode = auth.mode;
  return cat;
}
