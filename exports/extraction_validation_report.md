# Informe de extracción y validación · TP-Link España

- Ejecución del catálogo: #9, estado **completed**, inicio 2026-11-27 20:18 UTC, fin 2026-11-27 20:19 UTC
- Verificación de enlaces: #11, 2026-11-27 20:25 UTC
- Estadísticas de la ejecución: `{"products": 371, "variants": 422, "listings": 831, "new_listings": 1, "removed_listings": 0, "eol_flagged": 0, "no_longer_listed": 30, "equivalences_linked": 9, "canonical_missing": [], "unmapped_candidates": ["TC40GW", "TC43", "TC46", "TC60", "TC65", "TC82", "TC90G KIT", "TL13E", "TL61-5"], "listing_pages": 40, "http_requests": 0, "nav_links": 58}`

## Método

- Fuente: menú de navegación de https://www.tp-link.com/es/ (secciones **Redes** y **Hogar Inteligente**, exportada como *Smart Home*). Categorías y subcategorías se descubren del menú en cada ejecución.
- Las páginas de listado se sirven como HTML estático; se recorren todas sus páginas (`?page=N`).
- Cada variante (pack o versión) tiene su propio identificador oficial y su propia ficha; se visita la ficha y se leen los enlaces del popup *Dónde Comprar*. Se cruzan con los enlaces del listado.
- Ritmo: 1 petición cada 2–3 s con variación aleatoria, reintentos con espera creciente, robots.txt respetado, caché local para reanudar.
- Las URLs originales se guardan tal cual (con parámetros de seguimiento). La URL limpia y la final se guardan aparte.

## Resultados

| Sección | Productos | Variantes | Enlaces | Productos sin enlaces |
|---|---|---|---|---|
| Redes | 267 | 305 | 603 | 2 |
| Smart Home | 153 | 175 | 389 | 8 |

Tipos de enlace: product: 967, search: 25

Estado de verificación de enlaces: No verificable (bloqueo tienda): 858, Verificado: 121, No verificable (robots.txt): 12, Roto (404): 1

Incidencias registradas: 0 errores, 40 avisos, 84 notas.

## Productos excluidos de las exportaciones

- TL-WR1512X (not_listed) https://www.tp-link.com/es/home-networking/wifi-router/tl-wr1512x/v1/
- TL-WR1502X (not_listed) https://www.tp-link.com/es/home-networking/wifi-router/tl-wr1502x/v1/
- TL-WR802N (not_listed) https://www.tp-link.com/es/home-networking/wifi-router/tl-wr802n/v4/
- TL-SG1005D (not_listed) https://www.tp-link.com/es/home-networking/soho-switch/tl-sg1005d/v8/
- TL-SF1005D (not_listed) https://www.tp-link.com/es/home-networking/soho-switch/tl-sf1005d/v14/
- TL-SG105 (not_listed) https://www.tp-link.com/es/home-networking/soho-switch/tl-sg105/v6/
- TL-SG1008D (not_listed) https://www.tp-link.com/es/home-networking/soho-switch/tl-sg1008d/v10/
- TL-SF1008D (not_listed) https://www.tp-link.com/es/home-networking/soho-switch/tl-sf1008d/v1/
- TL-SG108 (not_listed) https://www.tp-link.com/es/home-networking/soho-switch/tl-sg108/v6/
- Archer T3U (not_listed) https://www.tp-link.com/es/home-networking/adapter/archer-t3u/v1/
- Archer T2U (not_listed) https://www.tp-link.com/es/home-networking/adapter/archer-t2u/v3/
- TL-WN823N (not_listed) https://www.tp-link.com/es/home-networking/adapter/tl-wn823n/v4/
- TL-WN821N (not_listed) https://www.tp-link.com/es/home-networking/adapter/tl-wn821n/v1/
- Archer TX20U Nano (not_listed) https://www.tp-link.com/es/home-networking/adapter/archer-tx20u-nano/v1/
- Archer TX1U Nano (not_listed) https://www.tp-link.com/es/home-networking/adapter/archer-tx1u-nano/v1/
- Archer T2UB Nano (not_listed) https://www.tp-link.com/es/home-networking/adapter/archer-t2ub-nano/v1/
- Archer T2U Nano (not_listed) https://www.tp-link.com/es/home-networking/adapter/archer-t2u-nano/v1/
- TL-WN725N (not_listed) https://www.tp-link.com/es/home-networking/adapter/tl-wn725n/v1/
- UB500 (not_listed) https://www.tp-link.com/es/home-networking/adapter/ub500/v2/
- UB4A (not_listed) https://www.tp-link.com/es/home-networking/adapter/ub4a/v1/
- UB5A (not_listed) https://www.tp-link.com/es/home-networking/adapter/ub5a/v3/
- UB500 (not_listed) https://www.tp-link.com/es/home-networking/adapter/ub500/v3/
- Archer TBE552E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-tbe552e/v1/
- Archer TBE400E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-tbe400e/v1/
- Archer TXE75E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-txe75e/v2/
- Archer TXE72E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-txe72e/v1/
- Archer TX55E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-tx55e/v4/
- Archer TX50E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-tx50e/v3/
- Archer TX3000E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-tx3000e/v3/
- Archer TX20E (not_listed) https://www.tp-link.com/es/home-networking/pci-adapter/archer-tx20e/v1/
- KE100 KIT (out_of_scope) https://www.tp-link.com/es/home-networking/smart-thermostat/ke100-kit/
- KE100 (out_of_scope) https://www.tp-link.com/es/home-networking/smart-thermostat/ke100/

## Modelos retail equivalentes

Equivalencias facilitadas por negocio (`config/model_equivalences.csv`). En el Excel aparecen bajo el modelo Tapo equivalente (columna Model) y en la misma fila del Product Master.

| Modelo en la web | Equivale a | Enlaces del modelo retail |
|---|---|---|
| TC70 | Tapo C200 | 5 |
| TC71 | Tapo C210 | 4 |
| TC72 | Tapo C220 | 3 |
| TC82 KIT | Tapo C400 KIT | 3 |
| TC40 | Tapo C500 | 3 |
| TC41 | Tapo C510W | 1 |
| TC42 | Tapo C520WS | 3 |
| TC90 KIT | Tapo C610 KIT | 4 |
| TC92 KIT | Tapo C660 KIT | 2 |

Posibles modelos retail sin equivalencia (pendientes de confirmar): TC40GW, TC43, TC46, TC60, TC65, TC82, TC90G KIT, TL13E, TL61-5

## Enlaces encontrados por búsqueda web

Para variantes sin ningún enlace en la web oficial se buscaron fichas en Amazon, MediaMarkt, PcComponentes y El Corte Inglés (`config/search_found_links.csv`, con la consulta y el título del resultado como evidencia). Solo se aceptan fichas de producto devueltas por el buscador cuyo título o URL nombra el modelo y el pack exactos; nunca se construyen URLs. Se guardan con fuente *Búsqueda web (no oficial)* y no son enlaces de *Dónde comprar*.

- Enlaces añadidos: 83 en 49 modelos.
- Estado: No verificable (bloqueo tienda): 81, Verificado: 2
- Las tiendas bloquean casi todas las visitas automáticas, así que la mayoría quedan como *no verificables*: el enlace procede del buscador, pero no se ha podido abrir para confirmarlo.

## Validación con productos de prueba

Comparación entre lo extraído y lo que muestra el popup "Dónde Comprar" al pulsarlo en un navegador real (Chromium + Playwright).

| Modelo | Variante | Enlaces extraídos | Enlaces en el popup | Coinciden |
|---|---|---|---|---|
| Tapo C200 | — | 2 | 2 | Sí |
| Tapo C260 | — | 5 | 5 | Sí |
| Deco BE65 | Paquete de 1 | 2 | 2 | Sí |
| Deco BE65 | Paquete de 2 | 5 | 5 | Sí |
| Deco BE65 | Paquete de 3 | 3 | 3 | Sí |

**Tapo C200** (https://www.tp-link.com/es/home-networking/cloud-camera/tapo-c200/)

- Amazon: https://www.amazon.es/dp/B0CDCL38KZ?maas=maas_adg_493127EC29CD8A9D19BFF358966064A9_afap_abs&ref_=aa_maas&tag=maas
- Tienda Oficial Tapo: https://es.store.tapo.com/products/tapo-c200-camara-de-vigilancia-wi-fi-inteligente-360o?_pos=1&_sid=da34f6b21&_ss=r

**Tapo C260** (https://www.tp-link.com/es/home-networking/cloud-camera/tapo-c260/)

- Amazon: https://www.amazon.es/dp/B0FG2RNTX6?maas=maas_adg_2F07CAE3E2E04A1FBCF6B91DA4DC4043_afap_abs&ref_=aa_maas&tag=maas
- El Corte Inglés: https://www.elcorteingles.es/electronica/A58181550-camara-de-vigilancia-tapo-c260-resolucion-4k-360-reconocimiento-facial-deteccion-ia-vision-nocturna-alarma-de-luz-y-sonido/?stype=text_box_multi&parentCategoryId=999.51569013&color=Sin+especificar
- MediaMarkt: https://www.mediamarkt.es/es/product/_camara-de-vigilancia-ip-tp-link-tapo-c260-4k-8mp-funcion-de-vision-nocturna-audio-bidireccional-con-cancelacion-de-ruido-blanco-1612294.html
- PcComponentes: https://www.pccomponentes.com/camara-ip-tp-link-tapo-c260-8mp-4k-vision-nocturna-deteccion-facial-wi-fi-alexa-google
- Tienda Oficial Tapo: https://es.store.tapo.com/products/tapo-c260?_pos=7&_fid=6575c297f&_ss=c

**Deco BE65 · Paquete de 1** (https://www.tp-link.com/es/home-networking/deco/deco-be65/(eu)%20v2%20(1-pack)/)

- Amazon: https://www.amazon.es/dp/B0CJJ712ZX?maas=maas_adg_B9870AA69D44EF3F7A0CFA6B730D3AFF_afap_abs&ref_=aa_maas&tag=maas
- PcComponentes: https://www.pccomponentes.com/wifi-mesh-tp-link-deco-be65-1-nodo-11000-mbps-control-parental-alexa-y-google-assistant

**Deco BE65 · Paquete de 2** (https://www.tp-link.com/es/home-networking/deco/deco-be65/(eu)%20v2%20(2-pack)/)

- Amazon: https://www.amazon.es/dp/B0CJJ733W3?maas=maas_adg_A10EB2120451433627BE78EF5C66AF23_afap_abs&ref_=aa_maas&tag=maas
- El Corte Inglés: https://www.elcorteingles.es/electronica/A51900744-sistema-wi-fi-7-mesh-tp-link-deco-be65-be11000-ia-seguridad-avanzada-puertos-25-gbps-pack-de-2/?gad_source=1&gclid=Cj0KCQjw2N2_BhCAARIsAK4pEkWNb9G0mRLALrHk5X_I5Dla2ToOMjLvm2jMapNAE9z0db1rf73Di3caAmfCEALw_wcB&gclsrc=aw.ds
- MediaMarkt: https://www.mediamarkt.es/es/product/_sistema-wifi-mesh-tp-link-deco-be65-paquete-de-2-5760-mbps-wi-fi-7-de-triple-banda-de-11gbps-blanco-1572463.html?srsltid=AfmBOoqEryKBQIkfF_ESs_FYcLglHAtkgFXj8eOFr3vqbOYOXJs9QgR9
- PcComponentes: https://www.pccomponentes.com/tp-link-deco-be9300-pack-doble-sistema-mesh-wifi-7-triple-banda-25g-homeshield-mlo
- Tienda Oficial Tapo: https://es.store.tapo.com/products/deco-be65pack-de-2-sistema-wi-fi-7-mesh-be9300-de-triple-banda

**Deco BE65 · Paquete de 3** (https://www.tp-link.com/es/home-networking/deco/deco-be65/(eu)%20v2%20(3-pack)/)

- Amazon: https://www.amazon.es/dp/B0BRRH519K?maas=maas_adg_C745890868FB6D42C2B7AEB11684FB16_afap_abs&ref_=aa_maas&tag=maas
- MediaMarkt: https://www.mediamarkt.es/es/product/_sistema-wifi-mesh-deco-be65-tp-link-25-gbits-mu-mimo-blanco-153911136.html
- Tienda Oficial Tapo: https://es.store.tapo.com/products/deco-be65pack-de-3-sistema-wi-fi-7-mesh-be9300-de-triple-banda

### Validación Mercusys

Popup "Comprar ahora" pulsado en un navegador real en https://www.mercusys.com/es/product/mesh/ (pack por defecto de cada tarjeta):

| Modelo · pack | Enlaces extraídos | Enlaces en el popup | Coinciden |
|---|---|---|---|
| Halo H60X · 3-pack | 3 | 3 | Sí |
| Halo H80X · 3-pack | 1 | 1 | Sí |
| Halo H47BE · 3-pack | 0 | 2 | No: el pack de 3 no tiene enlaces propios y la web muestra los del pack de 2, que sí están extraídos en esa variante |

## Limitaciones conocidas

- Mercusys se extrae de su web propia (mercusys.com/es). Su menú no separa Redes y Smart Home: "Cámaras Inteligentes" se asigna a Smart Home y el resto a Redes.
- En mercusys.com el popup "Comprar ahora" solo está en los listados; las fichas no lo publican. Si un pack no tiene enlaces propios, la web muestra los de otro pack (p. ej. Halo H47BE 3-pack muestra los del 2-pack); TRI asigna cada enlace al pack en el que lo publica la web.
- El estado EOL se detecta por texto en la ficha; los productos descatalogados no aparecen en los listados del menú.
- La marca se deduce del modelo y del nombre (Tapo si contiene "Tapo"; si no, TP-Link). Regla guardada en `brand_rule`.
- Las tiendas que bloquean peticiones automáticas se marcan como no verificables; nunca se esquiva un bloqueo o CAPTCHA.
