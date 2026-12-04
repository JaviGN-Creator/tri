"""Which source TRI uses for each retailer's product pages, and why some retailers have none yet.

Central place to change when a retailer gets a new source (API, affiliate feed, KAM report import).
``method=None`` means TRI does not request that retailer's pages at all: the reason is shown in the web
scorecard so a missing pillar is never mistaken for a bad score.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class RetailerSource:
    method: Optional[str]          # parser in parsers.PARSERS, or None = no allowed source yet
    reason: Optional[str] = None   # why there is no source / what is pending (Spanish, shown in the web)
    next_step: Optional[str] = None
    min_delay: Optional[float] = None   # seconds between requests to this retailer, when 2-3 s is too fast


NO_SOURCE_BLOCKS = ("Bloquea el acceso automatizado (403 / Cloudflare / captcha). Por acuerdo no se intenta "
                    "rodear.")

RETAILER_SOURCES: dict[str, RetailerSource] = {
    "Tienda Oficial Tapo": RetailerSource("shopify_tapo"),
    # Alcampo answers with a JavaScript challenge (AWS WAF) after a few quick visits: go slower.
    "Alcampo": RetailerSource("alcampo", min_delay=15),
    # Pages are requested politely; when the retailer refuses, the listing is recorded as blocked.
    "El Corte Inglés": RetailerSource("schema_org_jsonld"),
    "FNAC": RetailerSource("schema_org_jsonld"),
    "Carrefour": RetailerSource("schema_org_jsonld"),
    "Worten": RetailerSource("schema_org_jsonld"),
    "MediaMarkt": RetailerSource(None, NO_SOURCE_BLOCKS,
                                 "Informes del KAM o feed de afiliados (Tradedoubler)."),
    "PcComponentes": RetailerSource(None, NO_SOURCE_BLOCKS,
                                    "Informes del KAM o feed de afiliados (Awin)."),
    "Amazon": RetailerSource(None, "Desde la nube Amazon muestra captcha. Las fichas se leen aparte, desde un "
                                   "ordenador en España (sección «Amazon.es: fichas»).",
                             "python -m tri.cli amazon-pages (docs/amazon_pages.md)."),
}

DEFAULT_SOURCE = RetailerSource("schema_org_jsonld")

# Hosts of each retailer, for per-retailer pacing in the HTTP client.
RETAILER_HOSTS = {"Alcampo": ("www.compraonline.alcampo.es", "www.alcampo.es")}


def host_min_delays() -> dict[str, float]:
    return {h: src.min_delay for name, src in RETAILER_SOURCES.items() if src.min_delay
            for h in RETAILER_HOSTS.get(name, ())}


def source_for(retailer: str) -> RetailerSource:
    return RETAILER_SOURCES.get(retailer, DEFAULT_SOURCE)
