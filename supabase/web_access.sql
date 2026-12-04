-- TRI web platform · access rules for Supabase.
--
-- Model: only signed-in users (accounts invited by the admin; public sign-up disabled) can READ.
-- Nobody writes through the web API: the jobs write with the database connection string, which is kept as
-- the GitHub secret TRI_DATABASE_URL and bypasses RLS as the table owner.
--
-- Applied automatically by `python -m tri.cli init-db` on Supabase (and by the "Supabase: preparar" workflow);
-- it can also be pasted into the SQL editor. Idempotent. It covers EVERY table in the public schema, so tables
-- added by future modules are locked down the next time init-db runs (Supabase would otherwise let the
-- anonymous key read new tables).

do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public'
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('revoke insert, update, delete, truncate on public.%I from authenticated', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('drop policy if exists tri_read_authenticated on public.%I', t);
    execute format('create policy tri_read_authenticated on public.%I for select to authenticated using (true)', t);
  end loop;

  -- Views read by the web app: run with the caller's rights (security_invoker), so the policies above apply.
  for t in select viewname from pg_views where schemaname = 'public'
  loop
    execute format('alter view public.%I set (security_invoker = on)', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select on public.%I to authenticated', t);
  end loop;
end $$;
