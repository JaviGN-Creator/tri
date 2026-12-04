# Amazon Vendor (SP-API)

Datos de las cuentas Vendor Central de TP-Link en Amazon.es a través de la Selling Partner API.

## Qué carga

| Clave | Informe SP-API | Se guarda |
|---|---|---|
| `sales_manufacturing` / `sales_sourcing` | `GET_VENDOR_SALES_REPORT` (DAY, RETAIL) | ventas pedidas y enviadas, COGS, devoluciones por ASIN y día |
| `traffic` | `GET_VENDOR_TRAFFIC_REPORT` (DAY) | glance views |
| `inventory_manufacturing` / `inventory_sourcing` | `GET_VENDOR_INVENTORY_REPORT` (DAY, RETAIL) | stock vendible, PO abiertas, OOS, sell-through |
| `net_ppm` | `GET_VENDOR_NET_PURE_PRODUCT_MARGIN_REPORT` (DAY) | Net PPM |
| `forecast` | `GET_VENDOR_FORECASTING_REPORT` (RETAIL) | previsión media de unidades por semana |
| `realtime_sales` | `GET_VENDOR_REAL_TIME_SALES_REPORT` | ventas por hora, últimas 24 h |
| Catálogo | Catalog Items API 2022-04-01 | título, marca, modelo, EAN, imágenes, viñetas, BSR (+ histórico de BSR y contenido) |

Solo en la comprobación de acceso (`amazon-check`): tráfico e inventario en tiempo real, promociones, cupones,
Brand Analytics (cesta, recompra) y Product Pricing API. Cada petición queda en `amazon_report_requests`
y el resultado se publica en `exports/amazon_spapi_access.md` (solo nombres, estados y número de filas).

## Tablas

`amazon_report_requests`, `amazon_vendor_metrics` (una fila por cuenta / informe / vista / día / ASIN, con todos
los campos originales en `metrics`), `amazon_catalog_items` (con `product_id`, `variant_id`, `mapping_method`)
y `amazon_catalog_observations` (histórico de BSR y contenido). Vistas web: `web_amazon_daily` (últimas 8
semanas), `web_amazon_items`, `web_amazon_access`.

## Mapeo al Product Master

1. `manual`: `config/amazon_asin_map.csv` (asin, model, pack_size, note).
2. `wtb_link`: el ASIN está en un enlace oficial de Dónde comprar.
3. `ean`: EAN del catálogo de Amazon igual al del producto.
4. `model_number`: número de modelo / pieza de Amazon igual a un único modelo del catálogo (los TC retail se
   resuelven a su equivalente, p. ej. TC70 → Tapo C200). Packs (2-pack, «Pack de 3») eligen la variante.

Nada se mapea por el título. El resto queda `unmapped` y se ve en la web para revisarlo.

## Credenciales y ejecución

Secretos del repositorio: `SPAPI_CLIENT_ID`, `SPAPI_CLIENT_SECRET`, `SPAPI_REFRESH_TOKEN_<CUENTA>` (uno por
cuenta; hoy `_SPAIN` y `_ES`), `SP_API_REGION` (`eu`), `SPAPI_MARKETPLACE` (`A1RKKUPIHCS9HS` o `ES`/`Spain`) y
`TRI_DATABASE_URL` (Supabase, `postgresql+psycopg://...`).

- Diario 06:30 UTC: `amazon-sync --days 14` (Amazon corrige los últimos días; se sobrescriben).
- Manual (Actions → Amazon Vendor → Run workflow): `check` o `sync` con N días (histórico de hasta 1460 días,
  15 días por petición; `createReport` admite 1 petición/minuto tras 15 seguidas, así que un año tarda ~1 h).
- Local: `python -m tri.cli amazon-check` / `amazon-sync` con las variables en `.env`.

## Privacidad

El repositorio es público: los logs solo muestran estados y recuentos; los datos Vendor solo se guardan en
Supabase y nunca se suben al repositorio (`web/data/amazon.json` está en `.gitignore`). Sin `TRI_DATABASE_URL`
el workflow comprueba el acceso pero descarta los datos al terminar.

## Limitaciones

- El precio de venta y la Buy Box no están en los informes Vendor; la Product Pricing API es de vendedores
  (Seller) y su acceso se comprueba en `amazon-check`.
- Valoraciones y opiniones no están en SP-API.
- Promociones y cupones solo se comprueban (no se guardan todavía).
