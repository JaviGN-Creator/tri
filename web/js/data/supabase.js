// Live mode: reads the web views from Supabase with the signed-in user's session (RLS applies).

const PAGE = 1000; // PostgREST default max rows per request

async function fetchAll(client, view, orderBy) {
  const rows = [];
  for (let from = 0; ; from += PAGE) {
    let query = client.from(view).select("*");
    for (const col of [orderBy].flat()) query = query.order(col);
    const { data, error } = await query.range(from, from + PAGE - 1);
    if (error) throw new Error(`Supabase (${view}): ${error.message}`);
    rows.push(...data);
    if (data.length < PAGE) return rows;
  }
}

export async function loadSupabase(client) {
  const [variants, listings, runs, observations] = await Promise.all([
    fetchAll(client, "web_variants", "variant_id"),
    fetchAll(client, "web_listings", "listing_id"),
    fetchAll(client, "web_runs", "run_id"),
    fetchAll(client, "web_observations", "listing_id"),
  ]);
  return { variants, listings, runs, observations, generated_at: new Date().toISOString() };
}

/** A view that does not exist yet (module not run on this database) gives no rows instead of an error. */
const optional = (p) => p.catch((err) => { console.warn(err.message || err); return []; });

export async function loadAmazonSupabase(client) {
  const [daily, items, access, pages, offers, reviews, history] = await Promise.all([
    optional(fetchAll(client, "web_amazon_daily", ["day", "account", "asin"])),
    optional(fetchAll(client, "web_amazon_items", "asin")),
    optional(fetchAll(client, "web_amazon_access", ["account", "report_key"])),
    optional(fetchAll(client, "web_amazon_pages", "asin")),
    optional(fetchAll(client, "web_amazon_offers", ["asin", "position"])),
    optional(fetchAll(client, "web_amazon_reviews", ["asin", "review_id"])),
    optional(fetchAll(client, "web_amazon_page_history", ["asin", "observed_at"])),
  ]);
  return { daily, items, access, pages, offers, reviews, history };
}
