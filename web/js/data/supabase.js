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

export async function loadAmazonSupabase(client) {
  const [daily, items, access] = await Promise.all([
    fetchAll(client, "web_amazon_daily", ["day", "account", "asin"]),
    fetchAll(client, "web_amazon_items", "asin"),
    fetchAll(client, "web_amazon_access", ["account", "report_key"]),
  ]);
  return { daily, items, access };
}
