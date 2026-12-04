// Data coverage of the scorecard: for each retailer, how many of its product pages (Where to Buy links)
// have data for each pillar, and why the rest do not. Pure functions over the catalogue, covered by tests.

export const OBS_STATUS = {
  ok: { label: "Con datos", tone: "ok" },
  partial: { label: "Datos parciales", tone: "warn" },
  blocked: { label: "Bloqueada", tone: "bad" },
  robots: { label: "robots.txt", tone: "bad" },
  not_found: { label: "Ficha no existe", tone: "bad" },
  error: { label: "Error", tone: "bad" },
  no_source: { label: "Sin fuente", tone: "neutral" },
  generic_link: { label: "Enlace genérico", tone: "neutral" },
  not_visited: { label: "No visitada", tone: "neutral" },
};

const HAS = {
  price: (o) => o?.price != null,
  trust: (o) => o?.review_count != null,
  content: (o) => o != null && (o.title != null || o.image_count != null || o.description_chars != null),
};

export const DATA_PILLAR_IDS = Object.keys(HAS);

export function hasData(listing, pillar) {
  return HAS[pillar](listing.obs);
}

export function statusOf(listing) {
  return listing.obs?.last_status || "not_visited";
}

/** Why a listing has no data (Spanish, from the pipeline), or a generic text. */
export function reasonOf(listing) {
  const o = listing.obs;
  if (!o) return "Aún no visitada por el lector de fichas.";
  return o.last_status_detail || OBS_STATUS[o.last_status]?.label || o.last_status;
}

/** One row per retailer: listings, listings with data per pillar, status counts and the main gap. */
export function coverageByRetailer(listings, retailers) {
  return retailers.map((retailer) => {
    const ls = listings.filter((l) => l.retailer === retailer);
    const statuses = {};
    const reasons = new Map();
    for (const l of ls) {
      const st = statusOf(l);
      statuses[st] = (statuses[st] || 0) + 1;
      if (!DATA_PILLAR_IDS.some((p) => hasData(l, p))) {
        const r = reasonOf(l);
        reasons.set(r, (reasons.get(r) || 0) + 1);
      }
    }
    const mainGap = [...reasons.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || "";
    const lastAttempt = ls.map((l) => l.obs?.last_attempt_at).filter(Boolean).sort().pop() || null;
    return {
      retailer, listings: ls.length, statuses, mainGap, lastAttempt,
      ...Object.fromEntries(DATA_PILLAR_IDS.map((p) => [p, ls.filter((l) => hasData(l, p)).length])),
    };
  });
}

/** Short text for a pillar cell without data at one retailer, used as tooltip in the scorecard. */
export function gapHint(listings, retailer) {
  const row = coverageByRetailer(listings, [retailer])[0];
  return row.mainGap ? `Sin datos en ${retailer}: ${row.mainGap}` : null;
}
