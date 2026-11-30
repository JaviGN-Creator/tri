// Sections on the roadmap, reachable from the icon rail. They say what they will show and where the data
// will come from; nothing is shown as data until a source exists.

import { h } from "../core/dom.js";
import { pageHeader, chip } from "../core/ui.js";

function planned(id, title, icon, description, features, sources) {
  return {
    id, title, icon, status: "planned", description, group: "rail",
    render() {
      return [
        pageHeader(title, description),
        h("section", { class: "card planned" },
          chip("Próximamente", "status neutral"),
          h("h2", {}, "Qué mostrará"), h("ul", {}, features.map((f) => h("li", {}, f))),
          h("h2", {}, "Fuentes de datos previstas"), h("ul", {}, sources.map((s) => h("li", {}, s)))),
      ];
    },
  };
}

export const plannedModules = [
  planned("stock", "Stock", "stock", "Disponibilidad por tienda y variante.",
    ["Disponible / agotado / sin datos por tienda", "Histórico de roturas de stock"],
    ["Amazon Product Advertising API", "Fichas de las tiendas, respetando sus políticas de acceso", "Importación manual"]),
  planned("promos", "Promociones", "promos", "Descuentos y campañas activas.",
    ["Descuentos activos y su duración", "Campañas por tienda", "Precios promocionales incoherentes entre tiendas"],
    ["Histórico de precios (pilar Price)", "Calendario de campañas (manual)"]),
  planned("analytics", "Analytics", "analytics", "Ventas y rendimiento de marketing.",
    ["Sell-out y sell-in por tienda", "Resultados de campañas, KPI y ROI"],
    ["Importación de informes Excel / CSV", "APIs de plataformas cuando haya acceso"]),
  planned("alerts", "Alertas", "alerts", "Avisos de cambios relevantes.",
    ["Enlaces nuevos, rotos o eliminados", "Bajadas de puntuación, precio o stock", "Resumen por email"],
    ["Historial de enlaces (ya se guarda)", "Pilares de la puntuación"]),
];
