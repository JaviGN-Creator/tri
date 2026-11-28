// Local mode: reads the snapshot written by `python -m tri.cli export-web`.

export async function loadLocal(url = "data/catalogue.json") {
  const res = await fetch(url, { cache: "no-cache" });
  if (!res.ok) throw new Error(`No se pudo leer ${url} (HTTP ${res.status}). Ejecuta: python -m tri.cli export-web`);
  return res.json();
}
