// Module registry: the sidebar, the router and the home page are built from this list.
// To add a module: create a file exporting { id, title, icon, status, description, render(ctx) } and list it here.

import products from "./products.js";
import wtb from "./wtb.js";
import { home } from "./home.js";
import { plannedModules } from "./planned.js";

const base = [products, wtb, ...plannedModules];
export const modules = [home(base), ...base];
export const moduleById = (id) => modules.find((m) => m.id === id);
