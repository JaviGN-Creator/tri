// Module registry: the sidebar menu and the router are built from this list.
// To add a view: create a file exporting { id, title, icon, status, description, render(ctx) } and list it here.
// `group: "main"` views form the menu (by retailer, product and category); "more" views go below it.

import retailers from "./retailers.js";
import products from "./products.js";
import categories from "./categories.js";
import wtb from "./wtb.js";

export const modules = [
  { ...retailers, group: "main" },
  { ...products, group: "main" },
  { ...categories, group: "main" },
  { ...wtb, group: "more" },
];
export const DEFAULT_MODULE = "retailers";
export const moduleById = (id) => modules.find((m) => m.id === id);
