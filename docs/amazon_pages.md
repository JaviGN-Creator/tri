# Amazon.es: fichas de producto

Lee la ficha pública `https://www.amazon.es/dp/<ASIN>` de cada ASIN de TP-Link, Tapo y Mercusys y guarda lo que ve
cualquier visitante. Complementa al módulo Amazon Vendor (SP-API), que no da precio de venta, Buy Box ni opiniones
(la Product Pricing API devuelve 403 a las cuentas Vendor y las opiniones no están en SP-API).

## Qué guarda

| Tabla | Contenido |
|---|---|
| `amazon_page_observations` | Una fila por visita (histórico): precio, precio tachado (PVPR o anterior), disponibilidad, Buy Box (vendedor, ID, envío, si vende Amazon), nº de ofertas y precio más bajo, cupón, badge de oferta, Amazon's Choice, «comprados el mes pasado», valoración, nº de valoraciones, histograma, viñetas, caracteres de descripción, A+, Brand Story, imágenes, vídeos, variaciones, marca y modelo, BSR. También las visitas con captcha / ficha inexistente / error, para que un hueco no se confunda con «no está a la venta». |
| `amazon_offer_observations` | Cada oferta del panel «Otros vendedores» en esa visita: vendedor e ID, precio, estado (nuevo / 2ª mano), envío (FBA o vendedor), valoración del vendedor, entrega. |
| `amazon_reviews` | Opiniones que se ven en la ficha (8-13 por producto sin iniciar sesión), sin el nombre del autor: nota, título, texto, fecha, país, compra verificada, votos útiles, variante, traducida. Deduplicadas por ID. |

Vistas web: `web_amazon_pages` (última lectura por ASIN + enlace al Product Master), `web_amazon_offers`,
`web_amazon_reviews`, `web_amazon_page_history` (90 días). Sección web: **Amazon.es: fichas**.

ASIN que se leen: los del catálogo Vendor (`amazon_catalog_items`) y los de los enlaces oficiales de Dónde comprar.
Primero los nunca leídos, luego los leídos hace más tiempo. Mapeo al Product Master: el del catálogo Vendor
(manual, enlace oficial, EAN, modelo; TC retail → equivalente) o, si no, el enlace oficial de Dónde comprar.

## Reglas de lectura

- Solo páginas públicas `/dp/` (permitidas en robots.txt). Sin iniciar sesión, sin cesta, sin formularios. El panel de
  vendedores se abre con un clic, como haría una persona. Cookies no esenciales: «Rechazar».
- Ritmo humano: 25-60 s aleatorios entre productos, desplazamiento por la página, 80 productos por ejecución.
- Si aparece un captcha se registra y **la ejecución se detiene**. Nunca se resuelve ni se rodea.
- Los datos solo van a `TRI_DATABASE_URL` (Supabase). `data/tri.db` está en un repositorio público y el comando se
  niega a escribir en él salvo con `--allow-local-db` (desarrollo).

## Dónde se ejecuta

**En un ordenador con conexión normal en España**, no en GitHub Actions ni en la nube. Probado el 2026-12-04:

- Desde un servidor en la nube: la 1ª ficha se lee y a partir de la 2ª Amazon responde con captcha (8 de 8). Además
  Amazon muestra el precio y la entrega para Estados Unidos. Los runners de GitHub Actions son también IPs de centro
  de datos, así que tendrían el mismo problema.
- Desde un navegador en Madrid: fichas completas (precio, Buy Box, 11 ofertas en el panel, contenido, valoración,
  13 opiniones), entrega «Madrid 28050».

### Windows (instalación una vez)

1. Instalar Python 3.11+ y Git, y clonar el repositorio.
2. En PowerShell, dentro de la carpeta del repositorio:
   `powershell -ExecutionPolicy Bypass -File tools\amazon_pages_windows.ps1`
   - crea `.venv`, instala dependencias (`requirements-browser.txt` = Playwright) y usa Microsoft Edge;
   - pide la cadena de Supabase (Session pooler) si no está en `.env`;
   - lee 2 fichas de prueba con la ventana visible;
   - programa la tarea «TRI Amazon.es» a las 09:40 y 16:10 (±25 min), 80 fichas cada vez.
     Con ~400 ASIN, cada ficha se relee cada 2-3 días. Registro en `data\amazon_pages.log`.

Manual: `python -m tri.cli amazon-pages --limit 20 --channel msedge [--headed] [--asins B0..,B0..] [--no-offers]`.
Código de salida 3 = se detuvo por captcha (se continúa en la siguiente ejecución).

## Limitaciones y riesgos

- **Condiciones de uso de Amazon**: prohíben el uso de robots o herramientas de extracción de datos. robots.txt permite
  `/dp/`, el ritmo es el de una persona y no se rodea ninguna protección, pero sigue siendo una lectura automatizada.
  La alternativa sin ese riesgo es un proveedor con licencia (ver abajo).
- Si Amazon empieza a mostrar captcha también desde casa, el módulo simplemente se detiene; probar con `--headed`
  (ventana visible) o bajar `--limit`. No hay más remedio técnico permitido.
- Opiniones: solo las 8-13 que muestra la ficha. El listado completo (`/product-reviews/`) exige iniciar sesión desde
  2024 y no se usa.
- El panel de vendedores carga ~10 ofertas; el total sale del contador de la ficha.
- Precio y entrega dependen del código postal de la sesión (por defecto el de la IP).
- Los selectores de Amazon cambian: si un campo deja de aparecer queda NULL (nunca se inventa); revisar
  `tri/modules/amazon_pages/extract.js`.

## Alternativas con licencia (sin leer páginas)

- **Keepa API** (de pago, desde ~49 €/mes): precio y Buy Box históricos, ofertas de terceros, valoración y nº de
  opiniones por ASIN, sin captcha y desde GitHub Actions. Requiere aprobación (servicio de pago).
- **SP-API Product Pricing** (`getItemOffers`, `getCompetitivePricing`): Buy Box y ofertas, gratis, pero solo para una
  cuenta **Seller** (las cuentas Vendor reciben 403). Si TP-Link tiene cuenta Seller en Amazon.es, es la mejor opción
  para precio y Buy Box.
- **Brand Analytics / informes Vendor** (rol pendiente en la app de SP-API): tráfico, ventas, inventario.
