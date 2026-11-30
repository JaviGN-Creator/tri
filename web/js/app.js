// TRI web platform: boot (auth → data → shell) and routing between modules.

import { h, clear } from "./core/dom.js";
import { dateTime } from "./core/format.js";
import { parseHash, buildHash, setParams } from "./core/router.js";
import { closeDrawer } from "./core/ui.js";
import { initAuth, showLogin, showSetPassword, signOut } from "./auth.js";
import { loadCatalogue } from "./data/source.js";
import { modules, moduleById } from "./modules/registry.js";

const root = document.getElementById("app");

function loading(text) {
  clear(root).append(h("div", { class: "loading" }, h("div", { class: "spinner" }), h("p", {}, text)));
}

function fatal(err) {
  console.error(err);
  clear(root).append(h("div", { class: "loading" },
    h("h1", {}, "No se pudieron cargar los datos"),
    h("p", { class: "notice error" }, err.message || String(err)),
    h("button", { class: "btn", onclick: () => location.reload() }, "Reintentar")));
}

function shell(auth, cat) {
  const main = h("main", { class: "content", id: "content", tabindex: -1 });
  const nav = h("nav", { class: "nav", "aria-label": "Módulos" },
    h("div", { class: "nav-group" }, "Disponibles"),
    modules.filter((m) => m.status === "ready").map(navLink),
    h("div", { class: "nav-group" }, "Próximamente"),
    modules.filter((m) => m.status !== "ready").map(navLink));
  const sourceLabel = cat.mode === "supabase" ? "Datos en vivo" : "Copia local";
  const sidebar = h("aside", { class: "sidebar" },
    h("a", { class: "brand-mark", href: "#/" }, h("img", { class: "brand-logo", src: "img/tplink-logo-dark.png", alt: "TP-Link", width: 640, height: 241 }), h("span", { class: "brand-sub" }, "Retail Intelligence")),
    nav,
    h("div", { class: "sidebar-foot" },
      h("div", { class: `source ${cat.mode}` }, sourceLabel),
      h("div", { class: "muted small" }, "Última extracción"),
      h("div", { class: "small" }, cat.lastRun ? dateTime(cat.lastRun.finished) : "—"),
      auth.user && h("div", { class: "user small" }, auth.user.email),
      auth.mode === "supabase" && h("button", { class: "btn small", onclick: () => signOut(auth) }, "Cerrar sesión")));
  const menuBtn = h("button", { class: "menu-btn", "aria-label": "Menú", onclick: () => document.body.classList.toggle("nav-open") }, "☰");
  clear(root).append(h("div", { class: "layout" }, sidebar, h("div", { class: "main-col" },
    h("div", { class: "topbar" }, menuBtn, h("img", { class: "brand-logo", src: "img/tplink-logo-dark.png", alt: "TP-Link", width: 640, height: 241 }), h("span", { class: "brand-sub" }, "TRI")), main)));
  return main;
}

function navLink(m) {
  return h("a", { href: buildHash(m.id), class: `nav-link ${m.status}`, dataset: { id: m.id } },
    h("span", { class: "icon", "aria-hidden": "true" }, m.icon), h("span", {}, m.title));
}

function render(main, cat, focus) {
  closeDrawer();
  document.body.classList.remove("nav-open");
  const { route, params } = parseHash();
  const mod = moduleById(route) || moduleById("home");
  document.querySelectorAll(".nav-link").forEach((a) => a.classList.toggle("current", a.dataset.id === mod.id));
  document.title = `${mod.title} · TRI`;
  const set = (patch, opts = {}) => {
    setParams({ page: "", ...patch });
    render(main, cat, opts.keepFocus);
  };
  clear(main).append(...[mod.render({ cat, params, set })].flat(Infinity).filter(Boolean));
  if (focus) {
    const el = main.querySelector(`[data-focus-key="${focus}"]`);
    if (el) { el.focus(); el.setSelectionRange?.(el.value.length, el.value.length); }
  }
}

async function boot() {
  loading("Cargando…");
  try {
    const auth = await initAuth();
    if (auth.mode === "supabase") {
      if (!auth.user) await showLogin(root, auth);
      if (auth.mustSetPassword) await showSetPassword(root, auth);
    }
    loading("Cargando catálogo…");
    const cat = await loadCatalogue(auth);
    const main = shell(auth, cat);
    if (!location.hash.startsWith("#/")) history.replaceState(null, "", "#/");
    window.addEventListener("hashchange", () => { render(main, cat); main.scrollTo?.(0, 0); });
    render(main, cat);
  } catch (err) {
    fatal(err);
  }
}

boot();
