// Hash router: "#/products?q=c200&brand=Tapo". Filters live in the URL so a view can be shared.

export function parseHash(hash = location.hash) {
  if (!hash.startsWith("#/")) return { route: "", params: {} };
  const [path, query = ""] = hash.slice(2).split("?");
  const params = Object.fromEntries(new URLSearchParams(query));
  return { route: decodeURIComponent(path || ""), params };
}

export function buildHash(route, params = {}) {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v !== null && v !== undefined));
  const qs = q.toString();
  return `#/${route}${qs ? "?" + qs : ""}`;
}

/** Update the filters of the current route without adding history entries. */
export function setParams(patch) {
  const { route, params } = parseHash();
  const next = { ...params, ...patch };
  history.replaceState(null, "", buildHash(route, next));
  return next;
}
