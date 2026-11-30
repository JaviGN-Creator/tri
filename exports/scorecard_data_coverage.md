# Cobertura de datos del scorecard

Fichas de tienda (enlaces de Dónde comprar) con dato para cada pilar. Presence se calcula con los enlaces y siempre tiene dato. Sin dato no significa puntuación baja: el pilar queda pendiente.

| Tienda | Fichas | Price | Trust | Content | Motivo principal sin datos | Siguiente paso |
|---|---:|---:|---:|---:|---|---|
| Amazon | 385 | 0 | 0 | 0 | La web muestra captcha a visitas automatizadas. | API de Amazon cuando las claves estén guardadas como secretos. |
| PcComponentes | 198 | 0 | 0 | 0 | Bloquea el acceso automatizado (403 / Cloudflare / captcha). Por acuerdo no se intenta rodear. | Informes del KAM o feed de afiliados (Awin). |
| MediaMarkt | 159 | 0 | 0 | 0 | Bloquea el acceso automatizado (403 / Cloudflare / captcha). Por acuerdo no se intenta rodear. | Informes del KAM o feed de afiliados (Tradedoubler). |
| Tienda Oficial Tapo | 114 | 111 | 111 | 111 | La URL no es una ficha de producto: /pages/ofertas |  |
| El Corte Inglés | 89 | 0 | 0 | 0 | No solicitado: El Corte Inglés rechazó las últimas 3 visitas |  |
| FNAC | 23 | 0 | 0 | 0 | No solicitado: FNAC rechazó las últimas 3 visitas |  |
| Worten | 12 | 0 | 0 | 0 | No solicitado: robots.txt de Worten no permite leer sus fichas |  |
| Alcampo | 9 | 4 | 4 | 4 | HTTP 202 |  |
| Carrefour | 3 | 0 | 0 | 0 | HTTP 403 |  |
| **Total** | **992** | **115** | **115** | **115** | | |

Detalle por ficha: `scorecard_data_gaps.csv`.
