// Single entry point for data: modules never know whether rows come from the snapshot or Supabase.

import { buildCatalogue } from "./model.js";
import { loadLocal } from "./local.js";
import { loadSupabase } from "./supabase.js";

export async function loadCatalogue(auth) {
  const raw = auth.mode === "supabase" ? await loadSupabase(auth.client) : await loadLocal();
  const cat = buildCatalogue(raw);
  cat.mode = auth.mode;
  return cat;
}
