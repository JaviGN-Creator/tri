// Placeholders for modules on the roadmap. Each lists what it will show and where the data will come from,
// so the navigation and layout are ready before the data exists.

import { h } from "../core/dom.js";
import { pageHeader, chip } from "../core/ui.js";

function planned(id, title, icon, description, features, sources) {
  return {
    id, title, icon, status: "planned", description,
    render() {
      return [
        pageHeader(title, description),
        h("section", { class: "card planned" },
          chip("Próximamente", "status neutral"),
          h("h2", {}, "Qué mostrará"), h("ul", {}, features.map((f) => h("li", {}, f))),
          h("h2", {}, "Fuentes de datos previstas"), h("ul", {}, sources.map((s) => h("li", {}, s))),
          h("p", { class: "muted small" }, "Usará los mismos productos y enlaces del Product Master y de Dónde comprar.")),
      ];
    },
  };
}

export const plannedModules = [
  planned("prices", "Precios", "€", "Precio de venta por tienda y su evolución.",
    ["Precio actual por variante y tienda", "Histórico y cambios de precio", "Diferencias frente al PVP recomendado y entre tiendas"],
    ["Amazon Product Advertising API (acceso disponible)", "Datos estructurados de las fichas de producto", "Importación Excel / CSV"]),
  planned("stock", "Stock", "▤", "Disponibilidad por tienda y variante.",
    ["Disponible / agotado / sin datos por tienda", "Histórico de roturas de stock", "Productos sin oferta activa"],
    ["Amazon Product Advertising API", "Fichas de producto de las tiendas, respetando sus políticas de acceso", "Importación manual"]),
  planned("promos", "Promociones", "%", "Descuentos y campañas activas.",
    ["Descuentos activos y su duración", "Campañas por tienda (Black Friday, Prime Day…)", "Precios promocionales incoherentes entre tiendas"],
    ["Precios históricos del módulo Precios", "Calendario de campañas (manual)"]),
  planned("content", "Content audit", "✎", "Calidad del contenido en las fichas de las tiendas.",
    ["Título, imágenes, descripción y especificaciones frente a la ficha oficial", "Puntuación de contenido por tienda", "Fichas incompletas o incorrectas"],
    ["Ficha oficial (Product Master)", "Fichas de las tiendas", "Revisión manual"]),
  planned("analytics", "Analytics", "◔", "Ventas y rendimiento de marketing.",
    ["Sell-out y sell-in por tienda", "Resultados de campañas, KPI y ROI", "Cuadros de mando y exportación a Excel"],
    ["Importación de informes Excel / CSV", "APIs de plataformas cuando haya acceso"]),
  planned("alerts", "Alertas", "◬", "Avisos de cambios relevantes.",
    ["Enlaces nuevos, rotos o eliminados en la web oficial", "Bajadas de precio y roturas de stock", "Resumen por email"],
    ["Historial de enlaces (ya se guarda)", "Módulos Precios y Stock"]),
];
