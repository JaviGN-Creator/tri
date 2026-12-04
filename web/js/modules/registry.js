// Navigation is built from this list.
// - group "scorecard": tabs under the summary (by retailer, product and category); one rail icon for all three.
// - group "rail": other sections, one icon each in the left rail.
// To add a section: create a module { id, title, icon, status, description, render(ctx) } and list it here.

import retailers from "./retailers.js";
import products from "./products.js";
import categories from "./categories.js";
import wtb from "./wtb.js";
import coverage from "./coverage.js";
import amazon from "./amazon.js";
import amazonPages from "./amazonPages.js";
import { plannedModules } from "./planned.js";

export const modules = [
  { ...retailers, group: "scorecard", tab: "Por tienda" },
  { ...products, group: "scorecard", tab: "Por producto" },
  { ...categories, group: "scorecard", tab: "Por categoría" },
  { ...wtb, group: "rail", icon: "links" },
  { ...coverage, group: "rail", icon: "coverage" },
  { ...amazon, group: "rail", icon: "amazon" },
  { ...amazonPages, group: "rail", icon: "shelf" },
  ...plannedModules,
];

export const RAIL = [
  { id: "retailers", title: "Scorecard", icon: "scorecard", match: (m) => m.group === "scorecard" },
  ...modules.filter((m) => m.group === "rail").map((m) => ({ id: m.id, title: m.title, icon: m.icon, planned: m.status === "planned", match: (x) => x.id === m.id })),
];

export const DEFAULT_MODULE = "retailers";
export const moduleById = (id) => modules.find((m) => m.id === id);
