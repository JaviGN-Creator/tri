-- TRI web platform · access rules for Supabase (run once in the SQL editor, after `python -m tri.cli init-db`
-- has created the tables and the web_* views with TRI_DATABASE_URL pointing at Supabase).
--
-- Model: only signed-in users (accounts created/invited by the admin; public sign-up disabled) can READ.
-- Nobody writes through the web API: the scraper writes with the database connection string, which is
-- kept as the GitHub secret TRI_DATABASE_URL and bypasses RLS as the table owner.
-- Idempotent: safe to run again after new tables are added.

do $$
declare t text;
begin
  foreach t in array array['brands','categories','products','model_equivalences','product_categories',
                           'product_variants','retailers','retailer_listings','url_history','scraping_runs',
                           'page_checkpoints','extraction_errors','listing_observations',
                           'amazon_report_requests','amazon_vendor_metrics','amazon_catalog_items',
                           'amazon_catalog_observations']
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('revoke insert, update, delete, truncate on public.%I from authenticated', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('drop policy if exists tri_read_authenticated on public.%I', t);
    execute format('create policy tri_read_authenticated on public.%I for select to authenticated using (true)', t);
  end loop;
end $$;

-- Views used by the web app (created by init-db with security_invoker = on, so the policies above apply).
alter view public.web_variants set (security_invoker = on);
alter view public.web_listings set (security_invoker = on);
alter view public.web_runs set (security_invoker = on);
alter view public.web_observations set (security_invoker = on);
revoke all on public.web_variants, public.web_listings, public.web_runs, public.web_observations from anon;
grant select on public.web_variants, public.web_listings, public.web_runs, public.web_observations to authenticated;

-- Amazon Vendor (SP-API) views.
alter view public.web_amazon_daily set (security_invoker = on);
alter view public.web_amazon_items set (security_invoker = on);
alter view public.web_amazon_access set (security_invoker = on);
revoke all on public.web_amazon_daily, public.web_amazon_items, public.web_amazon_access from anon;
grant select on public.web_amazon_daily, public.web_amazon_items, public.web_amazon_access to authenticated;
