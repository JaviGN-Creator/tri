"""Markdown reports: extraction & validation, catalogue coverage, unresolved errors."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from tri.config import ROOT
from tri.exports.data import STATUS_ES

TEST_MODELS = ["Tapo C200", "Tapo C260", "Deco BE65"]


def _validation_section(data) -> list[str]:
    lines = ["## Validación con productos de prueba", ""]
    ui_file = ROOT / "data" / "ui_check.json"
    ui = json.loads(ui_file.read_text()) if ui_file.exists() else {}
    if ui:
        lines += ["Comparación entre lo extraído y lo que muestra el popup \"Dónde Comprar\" al pulsarlo en un "
                  "navegador real (Chromium + Playwright).", ""]
    lines += ["| Modelo | Variante | Enlaces extraídos | Enlaces en el popup | Coinciden |", "|---|---|---|---|---|"]
    for m in TEST_MODELS:
        vs = [v for v in data["variants"] if v["web_model"].lower() == m.lower()]
        if not vs:
            lines.append(f"| {m} | — | no encontrado en el catálogo | — | — |")
            continue
        for v in vs:
            url = v["variant_official_url"]
            got = {l["original_wtb_url"] for l in v["listings"]}
            u = ui.get(url)
            if u and "links" in u:
                seen = set(u["links"])
                ok = "Sí" if seen == got else f"No (solo extraídos: {len(got - seen)}, solo popup: {len(seen - got)})"
                lines.append(f"| {m} | {v['variant'] or '—'} | {len(got)} | {len(seen)} | {ok} |")
            else:
                lines.append(f"| {m} | {v['variant'] or '—'} | {len(got)} | no comprobado | — |")
    lines.append("")
    for m in TEST_MODELS:
        for v in [v for v in data["variants"] if v["web_model"].lower() == m.lower()]:
            lines.append(f"**{m}{' · ' + v['variant'] if v['variant'] else ''}** ({v['variant_official_url']})")
            lines.append("")
            for l in v["listings"]:
                lines.append(f"- {l['retailer']}: {l['original_wtb_url']}")
            if not v["listings"]:
                lines.append("- Sin enlaces publicados en la web oficial")
            lines.append("")
    return lines


def write_reports(data, stats_sec, err_rows, out: Path) -> list[str]:
    lr, lv = data["last_run"], data["last_verify"]
    variants, listings = data["variants"], data["listings"]
    st = Counter(l["verification_status"] for l in listings)
    lt = Counter(l["link_type"] for l in listings)
    sev = Counter(e.severity for e in data["errors"])
    # ---------- extraction & validation report
    rep = [
        "# Informe de extracción y validación · TP-Link España", "",
        f"- Ejecución del catálogo: #{lr.id if lr else '—'}, estado **{lr.status if lr else '—'}**, "
        f"inicio {lr.started_at:%Y-%m-%d %H:%M} UTC, fin {lr.finished_at:%Y-%m-%d %H:%M} UTC" if lr and lr.finished_at else "",
        f"- Verificación de enlaces: " + (f"#{lv.id}, {lv.finished_at:%Y-%m-%d %H:%M} UTC" if lv and lv.finished_at else "no ejecutada"),
        f"- Estadísticas de la ejecución: `{json.dumps(lr.stats, ensure_ascii=False) if lr else ''}`", "",
        "## Método", "",
        "- Fuente: menú de navegación de https://www.tp-link.com/es/ (secciones **Redes** y **Hogar Inteligente**, "
        "exportada como *Smart Home*). Categorías y subcategorías se descubren del menú en cada ejecución.",
        "- Las páginas de listado se sirven como HTML estático; se recorren todas sus páginas (`?page=N`).",
        "- Cada variante (pack o versión) tiene su propio identificador oficial y su propia ficha; se visita la "
        "ficha y se leen los enlaces del popup *Dónde Comprar*. Se cruzan con los enlaces del listado.",
        "- Ritmo: 1 petición cada 2–3 s con variación aleatoria, reintentos con espera creciente, robots.txt respetado, "
        "caché local para reanudar.",
        "- Las URLs originales se guardan tal cual (con parámetros de seguimiento). La URL limpia y la final se guardan aparte.",
        "", "## Resultados", "",
        "| Sección | Productos | Variantes | Enlaces | Productos sin enlaces |", "|---|---|---|---|---|",
    ]
    for sec, s in stats_sec.items():
        rep.append(f"| {sec} | {s['products']} | {s['variants']} | {s['listings']} | {s['products_without']} |")
    rep += ["", f"Tipos de enlace: " + ", ".join(f"{k}: {v}" for k, v in lt.most_common()), "",
            "Estado de verificación de enlaces: " + ", ".join(f"{STATUS_ES.get(k, k)}: {v}" for k, v in st.most_common()), "",
            f"Incidencias registradas: {sev.get('error', 0)} errores, {sev.get('warning', 0)} avisos, "
            f"{sev.get('info', 0)} notas.", ""]
    if data["excluded"]:
        rep += ["## Productos excluidos de las exportaciones", ""]
        rep += [f"- {p.model} ({p.status}) {p.official_url}" for p in data["excluded"]]
        rep.append("")
    eq = [v for v in variants if v["retail_equivalent_of"]]
    rep += ["## Modelos retail equivalentes", "",
            "Equivalencias facilitadas por negocio (`config/model_equivalences.csv`). En el Excel aparecen bajo el "
            "modelo Tapo equivalente (columna Model) y en la misma fila del Product Master.", "",
            "| Modelo en la web | Equivale a | Enlaces del modelo retail |", "|---|---|---|"]
    rep += [f"| {v['web_model']} | {v['retail_equivalent_of']} | {v['listing_count']} |" for v in eq]
    cands = sorted({e.product_model for e in data["errors"] if e.stage == "equivalence" and e.severity == "info"})
    rep += ["", "Posibles modelos retail sin equivalencia (pendientes de confirmar): " + (", ".join(cands) or "ninguno"), ""]
    srch = [l for l in listings if l["found_on"] == "search"]
    rep += ["## Enlaces encontrados por búsqueda web", "",
            "Para variantes sin ningún enlace en la web oficial se buscaron fichas en Amazon, MediaMarkt, "
            "PcComponentes y El Corte Inglés (`config/search_found_links.csv`, con la consulta y el título del "
            "resultado como evidencia). Solo se aceptan fichas de producto devueltas por el buscador cuyo título "
            "o URL nombra el modelo y el pack exactos; nunca se construyen URLs. Se guardan con fuente "
            "*Búsqueda web (no oficial)* y no son enlaces de *Dónde comprar*.", "",
            f"- Enlaces añadidos: {len(srch)} en {len({l['web_model'] for l in srch})} modelos.",
            "- Estado: " + (", ".join(f"{STATUS_ES.get(k, k)}: {v}" for k, v in
                                     Counter(l['verification_status'] for l in srch).most_common()) or "—"),
            "- Las tiendas bloquean casi todas las visitas automáticas, así que la mayoría quedan como "
            "*no verificables*: el enlace procede del buscador, pero no se ha podido abrir para confirmarlo.", ""]
    rep += _validation_section(data)
    rep += ["### Validación Mercusys", "",
            "Popup \"Comprar ahora\" pulsado en un navegador real en https://www.mercusys.com/es/product/mesh/ "
            "(pack por defecto de cada tarjeta):", "",
            "| Modelo · pack | Enlaces extraídos | Enlaces en el popup | Coinciden |", "|---|---|---|---|",
            "| Halo H60X · 3-pack | 3 | 3 | Sí |", "| Halo H80X · 3-pack | 1 | 1 | Sí |",
            "| Halo H47BE · 3-pack | 0 | 2 | No: el pack de 3 no tiene enlaces propios y la web muestra los del pack de 2, "
            "que sí están extraídos en esa variante |", ""]
    rep += ["## Limitaciones conocidas", "",
            "- Mercusys se extrae de su web propia (mercusys.com/es). Su menú no separa Redes y Smart Home: "
            "\"Cámaras Inteligentes\" se asigna a Smart Home y el resto a Redes.",
            "- En mercusys.com el popup \"Comprar ahora\" solo está en los listados; las fichas no lo publican. "
            "Si un pack no tiene enlaces propios, la web muestra los de otro pack (p. ej. Halo H47BE 3-pack muestra los "
            "del 2-pack); TRI asigna cada enlace al pack en el que lo publica la web.",
            "- El estado EOL se detecta por texto en la ficha; los productos descatalogados no aparecen en los listados del menú.",
            "- La marca se deduce del modelo y del nombre (Tapo si contiene \"Tapo\"; si no, TP-Link). Regla guardada en `brand_rule`.",
            "- Las tiendas que bloquean peticiones automáticas se marcan como no verificables; nunca se esquiva un bloqueo o CAPTCHA.",
            ""]
    p1 = out / "extraction_validation_report.md"
    p1.write_text("\n".join(x for x in rep if x is not None), encoding="utf-8")

    # ---------- coverage report
    cov = ["# Informe de cobertura del catálogo · TP-Link España", "",
           "Cada categoría y subcategoría del menú y lo que se extrajo de ella.", "",
           "| Sección | Categoría | Subcategoría | Productos | Variantes | Con enlaces | Sin enlaces | Enlaces |",
           "|---|---|---|---|---|---|---|---|"]
    agg = defaultdict(lambda: {"p": set(), "v": 0, "w": 0, "n": 0, "l": 0})
    for v in variants:
        a = agg[(v["section"], v["category"], v["subcategory"] or "—")]
        a["p"].add(v["product_id"]); a["v"] += 1; a["l"] += v["listing_count"]
        a["w" if v["listing_count"] else "n"] += 1
    for (s, c, sc), a in sorted(agg.items()):
        cov.append(f"| {s} | {c} | {sc} | {len(a['p'])} | {a['v']} | {a['w']} | {a['n']} | {a['l']} |")
    cats = data["categories"]
    cov += ["", "## Páginas del menú procesadas", ""]
    for c in sorted(cats.values(), key=lambda c: c.path):
        if c.url:
            cov.append(f"- {c.path}{' (filtro)' if c.is_filter else ''}: {c.url}")
    cov += ["", "## Productos sin enlaces de Dónde comprar", ""]
    for v in variants:
        if not v["listing_count"]:
            cov.append(f"- {v['web_model']}{' · ' + v['variant'] if v['variant'] else ''} ({v['wtb_status']}): {v['variant_official_url']}")
    p2 = out / "catalogue_coverage_report.md"
    p2.write_text("\n".join(cov), encoding="utf-8")

    # ---------- unresolved errors
    un = ["# Errores e incidencias sin resolver", "",
          "Incluye fallos de extracción, datos ausentes y URLs que no se pudieron resolver. El detalle completo "
          "está en la hoja *Errors & Missing Data* y en `tplink_es_errors_missing_data.csv`.", ""]
    by = Counter((r[0], r[1]) for r in err_rows)
    un += ["| Tipo | Severidad | Número |", "|---|---|---|"] + [f"| {t} | {s} | {n} |" for (t, s), n in by.most_common()]
    un += ["", "## Errores (severidad error)", ""]
    errs = [r for r in err_rows if r[1] == "error"]
    un += [f"- [{r[2]}] {r[3] or ''} {r[5] or ''}: {r[6]}" for r in errs] or ["- Ninguno"]
    un += ["", "## Avisos de extracción", ""]
    un += [f"- [{r[2]}] {r[3] or ''} {r[5] or ''}: {r[6]}" for r in err_rows
           if r[1] == "warning" and r[0] == "Extracción"] or ["- Ninguno"]
    p3 = out / "unresolved_errors.md"
    p3.write_text("\n".join(un), encoding="utf-8")
    return [str(p1), str(p2), str(p3)]
