// Inicio: summary of the catalogue and Where to Buy coverage, and the state of every module.

import { h } from "../core/dom.js";
import { num, pct, dateTime } from "../core/format.js";
import { pageHeader, kpi, chip } from "../core/ui.js";
import { buildHash } from "../core/router.js";

function bars(rows, total) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return h("div", { class: "bars" }, rows.map((r) => h("a", { class: "bar-row", href: r.href },
    h("span", { class: "bar-label" }, r.label),
    h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: `width:${(r.value / max) * 100}%` })),
    h("span", { class: "bar-value" }, num(r.value), total ? h("span", { class: "muted" }, ` · ${pct(r.value / total)}`) : ""))));
}

export function home(modules) {
  return {
    id: "home",
    title: "Inicio",
    icon: "⌂",
    status: "ready",
    render({ cat }) {
      const variants = cat.products.flatMap((p) => p.variants);
      const official = cat.listings.filter((l) => l.origin === "official");
      const withOfficial = variants.filter((v) => v.listings.some((l) => l.origin === "official")).length;
      const without = variants.filter((v) => !v.listings.length).length;

      const byRetailer = cat.retailers.map((r) => ({
        label: r,
        value: new Set(official.filter((l) => l.retailer === r).map((l) => l.variant.id)).size,
        href: buildHash("wtb", { retailer: r }),
      })).sort((a, b) => b.value - a.value);
      const byBrand = cat.brands.map((b) => ({
        label: b, value: cat.products.filter((p) => p.brand === b).length, href: buildHash("products", { brand: b }),
      }));
      const bySection = cat.sections.map((s) => ({
        label: s, value: cat.products.filter((p) => p.section === s).length, href: buildHash("products", { section: s }),
      }));

      return [
        pageHeader("Inicio", cat.lastRun ? `Datos de la última extracción: ${dateTime(cat.lastRun.finished)}` : "Sin ejecuciones registradas"),
        h("div", { class: "kpis" },
          kpi("Productos", cat.products.length, `${num(cat.brands.length)} marcas`),
          kpi("Variantes", variants.length, "packs y versiones"),
          kpi("Enlaces oficiales", official.length, `${num(cat.retailers.length)} tiendas`),
          kpi("Variantes con enlace oficial", withOfficial, pct(withOfficial / (variants.length || 1)), "ok"),
          kpi("Enlaces no oficiales", cat.listings.length - official.length, "búsqueda web o manual", "warn"),
          kpi("Variantes sin enlaces", without, "", without ? "bad" : "")),
        h("div", { class: "grid-2" },
          h("section", { class: "card" }, h("h2", {}, "Variantes con enlace oficial por tienda"), bars(byRetailer, variants.length)),
          h("div", { class: "stack" },
            h("section", { class: "card" }, h("h2", {}, "Productos por marca"), bars(byBrand)),
            h("section", { class: "card" }, h("h2", {}, "Productos por sección"), bars(bySection)))),
        h("section", { class: "card" }, h("h2", {}, "Módulos"),
          h("div", { class: "modules" }, modules.filter((m) => m.id !== "home").map((m) => h("a", { class: `module ${m.status}`, href: buildHash(m.id) },
            h("div", { class: "module-head" }, h("span", { class: "icon" }, m.icon), h("strong", {}, m.title),
              m.status === "ready" ? chip("Disponible", "status ok") : chip("Próximamente", "status neutral")),
            h("p", { class: "muted small" }, m.description))))),
      ];
    },
  };
}
