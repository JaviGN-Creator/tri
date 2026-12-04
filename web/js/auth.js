// Authentication. Local mode has no login. Supabase mode uses email + password accounts created by an
// administrator (public sign-up disabled in Supabase), with password reset and invitation links.

import { h, clear } from "./core/dom.js";

const SUPABASE_JS = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.120.0/+esm";

export async function initAuth() {
  const cfg = window.TRI_CONFIG || {};
  if (!cfg.supabaseUrl || !cfg.supabaseAnonKey) return { mode: "local", user: null };

  // Invitation and recovery links arrive as "#access_token=…&type=invite|recovery".
  const authHash = new URLSearchParams(location.hash.startsWith("#/") ? "" : location.hash.slice(1));
  const mustSetPassword = ["invite", "recovery"].includes(authHash.get("type"));

  const { createClient } = await import(SUPABASE_JS);
  const client = createClient(cfg.supabaseUrl, cfg.supabaseAnonKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
  });
  const { data } = await client.auth.getSession();
  if (authHash.has("access_token") || authHash.has("error")) history.replaceState(null, "", location.pathname + "#/");
  if (authHash.get("error_description")) {
    sessionStorage.setItem("tri_auth_error", authHash.get("error_description"));
  }
  return { mode: "supabase", client, user: data.session?.user ?? null, mustSetPassword };
}

export function signOut(auth) {
  if (auth.mode !== "supabase") return;
  auth.client.auth.signOut().finally(() => location.reload());
}

function authCard(title, subtitle, form) {
  return h("main", { class: "auth" },
    h("div", { class: "auth-card" },
      h("div", { class: "brand-mark" }, h("img", { class: "brand-logo", src: "img/tplink-logo-dark.png", alt: "TP-Link", width: 640, height: 241 }), h("span", { class: "brand-sub" }, "Retail Intelligence")),
      h("h1", {}, title),
      subtitle && h("p", { class: "muted" }, subtitle),
      form));
}

function message(el, text, kind = "error") {
  clear(el);
  if (text) el.append(h("p", { class: `notice ${kind}`, role: "alert" }, text));
}

const ERR_ES = {
  "Invalid login credentials": "Email o contraseña incorrectos.",
  "Email not confirmed": "Tu email aún no está confirmado. Revisa la invitación que recibiste.",
};

/** Renders the login screen and resolves when the user is signed in. */
export function showLogin(root, auth) {
  return new Promise((resolve) => {
    const msg = h("div");
    const email = h("input", { type: "email", name: "email", autocomplete: "username", required: true, placeholder: "nombre@empresa.com" });
    const password = h("input", { type: "password", name: "password", autocomplete: "current-password", required: true });
    const submit = h("button", { type: "submit", class: "btn primary" }, "Entrar");
    const form = h("form", {
      class: "auth-form",
      onsubmit: async (e) => {
        e.preventDefault();
        submit.disabled = true;
        message(msg, "");
        const { data, error } = await auth.client.auth.signInWithPassword({ email: email.value.trim(), password: password.value });
        submit.disabled = false;
        if (error) return message(msg, ERR_ES[error.message] || error.message);
        auth.user = data.user;
        resolve(auth);
      },
    },
    h("label", {}, "Email", email),
    h("label", {}, "Contraseña", password),
    msg, submit,
    h("button", {
      type: "button", class: "btn link",
      onclick: async () => {
        if (!email.value.trim()) return message(msg, "Escribe tu email y vuelve a pulsar.");
        const { error } = await auth.client.auth.resetPasswordForEmail(email.value.trim(), { redirectTo: location.origin + location.pathname });
        message(msg, error ? error.message : "Si el email tiene cuenta, recibirás un enlace para crear una contraseña nueva.", error ? "error" : "ok");
      },
    }, "¿Has olvidado la contraseña?"),
    h("p", { class: "muted small" }, "El acceso es solo por invitación. Pide una cuenta al administrador de TRI."));
    const pending = sessionStorage.getItem("tri_auth_error");
    if (pending) { sessionStorage.removeItem("tri_auth_error"); message(msg, pending); }
    clear(root).append(authCard("Iniciar sesión", null, form));
    email.focus();
  });
}

/** After an invitation or recovery link: the user is signed in and chooses a password. */
export function showSetPassword(root, auth) {
  return new Promise((resolve) => {
    const msg = h("div");
    const p1 = h("input", { type: "password", autocomplete: "new-password", required: true, minlength: 8 });
    const p2 = h("input", { type: "password", autocomplete: "new-password", required: true, minlength: 8 });
    const form = h("form", {
      class: "auth-form",
      onsubmit: async (e) => {
        e.preventDefault();
        if (p1.value.length < 8) return message(msg, "Usa al menos 8 caracteres.");
        if (p1.value !== p2.value) return message(msg, "Las contraseñas no coinciden.");
        const { error } = await auth.client.auth.updateUser({ password: p1.value });
        if (error) return message(msg, error.message);
        auth.mustSetPassword = false;
        resolve(auth);
      },
    },
    h("label", {}, "Contraseña nueva", p1),
    h("label", {}, "Repite la contraseña", p2),
    msg, h("button", { type: "submit", class: "btn primary" }, "Guardar y entrar"));
    clear(root).append(authCard("Crea tu contraseña", auth.user?.email, form));
    p1.focus();
  });
}
