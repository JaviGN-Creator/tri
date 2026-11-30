# TRI · Plataforma web

Interfaz web de TRI: HTML + CSS + JavaScript (módulos ES) sin paso de compilación ni dependencias de npm.
La única librería externa es `@supabase/supabase-js` (versión fija, cargada desde jsDelivr) y solo en modo Supabase.

## Modos de datos

| Modo | Cuándo | Login | Datos |
|---|---|---|---|
| **Copia local** | `config.js` sin valores (por defecto) | No | `web/data/catalogue.json`, generado con `python -m tri.cli export-web` (también lo genera `export` y la tarea semanal) |
| **Supabase** | `config.js` con URL y clave *anon* | Email + contraseña | Vistas `web_variants`, `web_listings`, `web_runs` en Supabase, en vivo |

Las dos fuentes devuelven exactamente las mismas filas: las vistas se definen una sola vez en
`tri/db/views.py` y se crean en SQLite y en PostgreSQL con `init-db`. La app no sabe de dónde vienen los datos
(`js/data/source.js`).

## Probar en local

```bash
python -m tri.cli export-web
cd web && python -m http.server 8000
# abrir http://localhost:8000
```

Tests de la capa de datos: `node --test web/tests/*.test.mjs`

## Fotos de producto

`python -m tri.cli export-images` descarga las imágenes de las fichas oficiales (static.tp-link.com y
static.mercusys.com), con pausas entre peticiones, y guarda miniaturas WebP de 320 px en `web/img/products/`
con un índice `index.json` (URL original → fichero). Solo descarga las nuevas; `run-all` lo ejecuta cada semana.
La web usa la miniatura cuando existe y, si no, la URL oficial. La URL original sigue guardada en la base de datos.

## Estructura

```
web/
  index.html, config.js, css/app.css
  js/app.js                 arranque: login → datos → navegación
  js/auth.js                login, invitación y recuperación de contraseña (Supabase Auth)
  js/data/model.js          construye el catálogo: fusiona modelos TC con su Tapo, separa enlaces oficiales y no oficiales
  js/data/{local,supabase,source}.js
  js/core/                  DOM seguro (sin innerHTML), router por hash, formato es-ES, CSV
  js/data/scoring.js        puntuaciones: Presence & Discoverability, Price, Trust & Social Proof,
                            Content & Conversion y Overall Score (pesos y reglas en un solo sitio)
  js/modules/registry.js    pestañas del scorecard y barra de iconos (RAIL)
  js/core/icons.js          iconos de la barra (SVG propios)
  js/modules/planned.js     Stock, Promociones, Analytics, Alertas (pendientes)
  js/modules/retailers.js   puntuación por tienda
  js/modules/products.js    puntuación por producto (con filtro de tienda, puntúa solo en esa tienda)
  js/modules/categories.js  puntuación por categoría
  js/modules/wtb.js         enlaces de compra (cobertura y lista)
  js/data/coverage.js       qué fichas de tienda tienen datos por pilar y por qué faltan
  js/modules/coverage.js    Cobertura de datos: tracking de lo que falta para el scorecard
```

Añadir un módulo: crear `js/modules/<id>.js` que exporte `{ id, title, icon, status, description, render(ctx) }`
y añadirlo en `registry.js`. `ctx` trae el catálogo (`cat`), los filtros de la URL (`params`) y `set()` para cambiarlos.

## Puntuaciones

Arriba, un resumen pequeño (Overall Score, los cuatro pilares, productos y variantes sin enlace) que sigue los
filtros; debajo, pestañas por tienda, producto y categoría, cada una con los filtros y las cinco columnas de
puntuación (0-100). A la izquierda, una barra estrecha de iconos para las demás secciones (Enlaces de compra,
Cobertura de datos y, pendientes, Stock, Promociones, Analytics y Alertas).

- **Presence & Discoverability** (con datos): por producto y tienda, ficha enlazada desde la web oficial = 100,
  ficha encontrada por búsqueda web o manual = 75, solo enlace genérico = 30, sin enlace = 0. La Tienda Oficial
  Tapo solo cuenta para productos Tapo. La posición en el buscador de cada tienda aún no se mide.
- **Price**, **Trust & Social Proof** y **Content & Conversion** (datos parciales, reglas provisionales en
  `scoring.js`): se calculan con la última lectura de cada ficha de tienda (`web_observations`). Solo hay datos
  donde la tienda permite leer la ficha (hoy Tienda Oficial Tapo y Alcampo). Donde no, la celda queda «—» y el
  tooltip dice por qué; la sección *Cobertura de datos* resume por tienda cuántas fichas tienen dato y el motivo
  de cada hueco, con CSV de todas las fichas.
  - Price: precio frente al PVPR (o precio de la tienda oficial, o el más bajo en otra tienda). ≤ referencia = 100;
    −4 puntos por cada 1 % por encima.
  - Trust: 60 % valoración (3★ = 0, 5★ = 100) + 40 % nº de opiniones (log, 100+ = 100). Sin opiniones = 0.
  - Content: título con el modelo 15, imágenes 25, descripción 20, especificaciones 15, vídeo 10, en stock 15.
- **Overall Score**: media ponderada (25 % cada pilar) de los pilares con datos; indica en cuántos se basa.

## Reglas de datos en la interfaz

- Los modelos retail TC (p. ej. TC70) se muestran dentro de su producto Tapo equivalente (Tapo C200), como
  variante con su propia ficha y enlaces. Los TC sin equivalencia confirmada siguen como producto propio.
- Los enlaces de la web oficial y los no oficiales (búsqueda web, manual) se muestran siempre por separado.
- Un producto sin enlaces sigue en el catálogo; si la extracción falló, se indica que no es prueba de ausencia.
- Todo texto se inserta como texto (nunca HTML) y solo se enlazan URLs `http(s)`.

## Puesta en marcha con Supabase (plan gratuito)

1. Crear el proyecto en Supabase (región UE). En *Authentication → Sign In / Providers*: dejar **Email**
   activo y **desactivar "Allow new users to sign up"** (solo por invitación).
2. En *Authentication → URL Configuration*: poner como *Site URL* la dirección donde se publique la web.
3. Crear las tablas y vistas desde un ordenador con el repositorio:
   ```bash
   pip install 'psycopg[binary]>=3.1'
   export TRI_DATABASE_URL='postgresql+psycopg://…'   # cadena de conexión de Supabase (no subirla al repo)
   python -m tri.cli init-db && python -m tri.cli run-all --no-verify
   ```
4. Ejecutar `supabase/web_access.sql` en el *SQL Editor* (lectura solo para usuarios con sesión).
5. En GitHub → *Settings → Secrets and variables → Actions*:
   - secreto `TRI_DATABASE_URL` (la tarea semanal escribirá en Supabase),
   - variables `TRI_SUPABASE_URL` y `TRI_SUPABASE_ANON_KEY` (la clave *anon* es pública por diseño).
6. En *Settings → Pages*: origen **GitHub Actions**. El flujo `web-deploy.yml` publica la web con esa
   configuración y **sin** la copia local de datos.
7. Invitar a cada compañero desde *Authentication → Users → Invite user*. Recibe un email, entra y crea su contraseña.

Nunca poner en `config.js` ni en el repositorio la clave `service_role` ni la contraseña de la base de datos.
