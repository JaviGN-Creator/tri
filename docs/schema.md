# Esquema de base de datos · TRI Product Master

Definido en `tri/db/models.py` (SQLAlchemy 2.0). El mismo esquema funciona en SQLite (local, por defecto
`data/tri.db`) y en PostgreSQL / Supabase: basta con cambiar `TRI_DATABASE_URL`.

```mermaid
erDiagram
    brands ||--o{ products : brand_id
    categories ||--o{ categories : parent_id
    categories ||--o{ products : "category_id / subcategory_id"
    products ||--o{ products : canonical_product_id
    products ||--o{ product_categories : ""
    categories ||--o{ product_categories : ""
    products ||--o{ product_variants : product_id
    product_variants ||--o{ retailer_listings : variant_id
    retailers ||--o{ retailer_listings : retailer_id
    retailer_listings ||--o{ url_history : listing_id
    retailer_listings ||--o{ listing_observations : listing_id
    scraping_runs ||--o{ url_history : run_id
    scraping_runs ||--o{ extraction_errors : run_id
    scraping_runs ||--o{ page_checkpoints : run_id
```

| Tabla | Qué guarda | Clave única (deduplicación) |
|---|---|---|
| `brands` | TP-Link, Tapo, Mercusys… | `name` |
| `categories` | Jerarquía: nivel 0 sección (Redes / Smart Home), 1 categoría, 2 subcategoría. Nombres en español tal como aparecen en la web. `is_filter` marca las subcategorías que son filtros (`?filterby=`). | `(source, path)` |
| `products` | Un modelo con ficha oficial (la clave ignora el segmento de versión `/vN/` de la URL, así `/tl-sg105/` y `/tl-sg105/v6/` son el mismo producto) (p. ej. *Deco BE65*). Marca, sección, categoría, subcategoría, nombre completo, URL oficial, imagen, estado (`active`, `eol`, `not_listed`, `out_of_scope` para marcas fuera de alcance como Kasa), etiquetas de la web (*Nuevo*, *TOP VENTAS*), EAN (reservado). | `(source, product_key)` = ruta de la URL oficial |
| `model_equivalences` | Equivalencias de negocio: modelo retail (TC70) → modelo canónico (Tapo C200). Se mantienen en `config/model_equivalences.csv` y se sincronizan en cada ejecución. El producto alias guarda `canonical_product_id` y toma la marca del canónico. | `alias_model` |
| `product_categories` | Todas las páginas de listado en las que aparece un producto. | `(product_id, category_id)` |
| `product_variants` | Variante vendible: pack (*Paquete de 2*) y versión hardware, con su identificador oficial (`data-id`) y su URL. `wtb_status`: `has_links`, `no_links`, `failed`. | `(product_id, variant_key)` |
| `retailers` | Tiendas, identificadas por dominio. `identified_by` indica si se reconoció por dominio, por icono o es desconocida. | `name`, `domain` |
| `retailer_listings` | Cada enlace de *Dónde comprar*: URL original (con seguimiento), URL limpia, URL final, ID de producto de la tienda, ASIN, tipo de enlace (`product`, `search`, `category`, `homepage`, `other`), fuente `found_on` (`detail`, `listing`, `both` = web oficial; `manual` = plantilla Excel; `search` = encontrado por búsqueda web, no oficial), evidencia `source_note` (consulta y título del resultado), estado de verificación, fecha. `active=false` cuando desaparece de la web (los enlaces `manual` y `search` nunca se desactivan por un scrape). | `(variant_id, original_url)` |
| `listing_observations` | Lo que mostraba la ficha de la tienda en cada visita: precio, precio tachado, PVPR, disponibilidad, valoración y nº de opiniones, título, nº de imágenes, longitud de la descripción, viñetas, especificaciones, vídeo, EAN. `status`: `ok`, `partial`, `blocked`, `robots`, `not_found`, `error`, `no_source` (tienda sin fuente permitida), `generic_link`; `status_detail` explica el motivo. Solo se añade (historial); las filas "sin datos" solo se repiten si cambia el motivo. Lo que la ficha no muestra queda en NULL. | — |
| `url_history` | Altas, bajas, reapariciones, cambios de URL final y de estado. Nunca se borra historial. | — |
| `scraping_runs` | Cada ejecución con parámetros, estado y estadísticas. | — |
| `page_checkpoints` | Páginas procesadas por ejecución (reanudación con `--resume`). | `(run_id, url, stage)` |
| `extraction_errors` | Todo fallo o dato ausente con etapa, severidad (`error`, `warning`, `info`), URL y modelo. | — |

## Reglas de actualización incremental

- Productos, variantes y enlaces se insertan o actualizan por su clave única; `first_seen` se conserva y `last_seen` se actualiza.
- Un enlace que ya no aparece se marca `active=false` y se anota en `url_history`, **solo** si la ficha se leyó bien en esa ejecución (un fallo no se interpreta como ausencia).
- Un producto que deja de aparecer en todos los listados pasa a `not_listed`.
- Los productos `eol` / `not_listed` se mantienen en la base de datos y se excluyen de las exportaciones.

## Vistas para la plataforma web

`tri/db/views.py` define `web_variants`, `web_listings`, `web_observations` (estado del último intento de cada ficha
de tienda y valores de la última lectura correcta) y `web_runs`, que `init-db` crea en SQLite y en PostgreSQL
(en PostgreSQL con `security_invoker`, para que se apliquen las políticas RLS de `supabase/web_access.sql`).
Solo exponen productos `active` y enlaces activos, con el modelo canónico ya resuelto para los modelos retail (TC).
La web lee estas vistas en vivo (Supabase) o su copia `web/data/catalogue.json` (`python -m tri.cli export-web`).
