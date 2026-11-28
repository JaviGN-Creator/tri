// Formatting and normalisation helpers (Spanish locale).

const nf = new Intl.NumberFormat("es-ES");
const pf = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 0 });
const df = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Madrid" });

export const num = (n) => nf.format(n ?? 0);
export const pct = (n) => pf.format(Number.isFinite(n) ? n : 0);

/** Timestamps from SQLite are naive UTC ("2026-11-27 20:19:40.000000"); Postgres sends ISO with offset. */
export function parseDate(value) {
  if (!value) return null;
  let s = String(value).trim().replace(" ", "T");
  if (!/[zZ]|[+-]\d\d:?\d\d$/.test(s)) s += "Z";
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function dateTime(value) {
  const d = value instanceof Date ? value : parseDate(value);
  return d ? df.format(d) : "—";
}

/** Lower case, no accents, single spaces: used for search. */
export function fold(s) {
  return String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
}

export const VERIFICATION_ES = {
  verified: "Verificado",
  verified_redirect_generic: "Redirige a página genérica",
  broken: "Roto (404)",
  unverifiable_blocked: "No verificable (bloqueo tienda)",
  unverifiable_robots: "No verificable (robots.txt)",
  unverifiable_network: "No verificado (sin acceso de red)",
  error: "Error",
  not_checked: "Sin verificar",
};

export const LINK_TYPE_ES = {
  product: "Producto", search: "Búsqueda", category: "Categoría", homepage: "Página principal", other: "Otro",
};

export const ORIGIN_ES = {
  official: "Web oficial",
  manual: "Manual (Excel)",
  search: "Búsqueda web (no oficial)",
};

export const WTB_STATUS_ES = { has_links: "Con enlaces", no_links: "Sin enlaces", failed: "Fallo de extracción" };
