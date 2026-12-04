// Minimal stroke icons (24×24, currentColor) for the icon rail. Drawn here, no icon library.

const PATHS = {
  scorecard: ["M4 20V10", "M10 20V4", "M16 20v-7", "M22 20H2"],
  links: ["M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1", "M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"],
  stock: ["M3 7l9-4 9 4-9 4-9-4z", "M3 7v10l9 4 9-4V7", "M12 11v10"],
  promos: ["M20 12l-8 8-9-9V3h8l9 9z", "M7.5 7.5h.01"],
  analytics: ["M3 3v18h18", "M7 15l4-4 3 3 6-6"],
  alerts: ["M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8", "M10 20a2 2 0 0 0 4 0"],
  coverage: ["M3 3h7v7H3z", "M14 3h7v7h-7z", "M3 14h7v7H3z", "M14 17.5l2 2 4-4"],
  amazon: ["M3 4h2l2.4 11.2a1 1 0 0 0 1 .8h8.9a1 1 0 0 0 1-.8L20 8H6", "M9 20h.01", "M17 20h.01"],
  shelf: ["M4 4h16v16H4z", "M4 12h16", "M8 8h3", "M8 16h3", "M15.5 15.5l2.5 2.5"],
  logout: ["M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4", "M10 16l-4-4 4-4", "M6 12h11"],
  menu: ["M4 6h16", "M4 12h16", "M4 18h16"],
};

export function icon(name, size = 20) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  for (const d of PATHS[name] || []) {
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", d);
    svg.append(p);
  }
  return svg;
}
