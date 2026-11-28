// TRI web configuration. Empty values = local mode: no login, data from data/catalogue.json.
// For the shared platform the deploy fills these from repository variables (see web/README.md).
// The Supabase "anon" key is public by design; data access is protected by login + Row Level Security.
// Never put the service_role key or a database password here.
window.TRI_CONFIG = {
  supabaseUrl: "",
  supabaseAnonKey: "",
};
