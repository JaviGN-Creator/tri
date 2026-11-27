"""Retailer identification and URL analysis, shared by every module that handles retailer URLs.

Retailers are identified by the link's domain. Unknown domains are kept and flagged, never dropped.
Identifiers are only extracted when the URL itself contains them (nothing is guessed).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# domain suffix -> (canonical retailer name, is official TP-Link/Tapo store)
KNOWN_RETAILERS: dict[str, tuple[str, bool]] = {
    "amazon.es": ("Amazon", False),
    "amzn.to": ("Amazon", False),
    "amzn.eu": ("Amazon", False),
    "mediamarkt.es": ("MediaMarkt", False),
    "pccomponentes.com": ("PcComponentes", False),
    "elcorteingles.es": ("El Corte Inglés", False),
    "carrefour.es": ("Carrefour", False),
    "fnac.es": ("FNAC", False),
    "worten.es": ("Worten", False),
    "alcampo.es": ("Alcampo", False),
    "compraonline.alcampo.es": ("Alcampo", False),
    "leroymerlin.es": ("Leroy Merlin", False),
    "bricodepot.es": ("Brico Depôt", False),
    "bricomart.es": ("Bricomart", False),
    "aliexpress.com": ("AliExpress", False),
    "es.aliexpress.com": ("AliExpress", False),
    "lidl.es": ("Lidl", False),
    "coolmod.com": ("Coolmod", False),
    "ldlc.com": ("LDLC", False),
    "beep.es": ("Beep", False),
    "pcbox.com": ("PCBox", False),
    "store.tapo.com": ("Tienda Oficial Tapo", True),
    "es.store.tapo.com": ("Tienda Oficial Tapo", True),
    "tp-link.com": ("TP-Link", True),
    "ebay.es": ("eBay", False),
    "miravia.es": ("Miravia", False),
    "phonehouse.es": ("Phone House", False),
    "electrocosto.com": ("Electrocosto", False),
    "conforama.es": ("Conforama", False),
    "ikea.com": ("IKEA", False),
    "manomano.es": ("ManoMano", False),
    "eci.es": ("El Corte Inglés", False),
}

# Icon file name prefixes used on tp-link.com (fallback when the domain is unknown).
ICON_HINTS = {
    "amazon": "Amazon", "mediamarkt": "MediaMarkt", "pcc": "PcComponentes", "eci": "El Corte Inglés",
    "carrefour": "Carrefour", "fnac": "FNAC", "worten": "Worten", "alcampo": "Alcampo",
    "where-to-buy-tapo": "Tienda Oficial Tapo", "leroy": "Leroy Merlin",
}

TRACKING_PARAMS = re.compile(
    r"^(utm_.*|gclid|gclsrc|gad_source|gbraid|wbraid|fbclid|msclkid|srsltid|_pos|_sid|_ss|_fid|"
    r"ref_|ref|tag|maas|linkcode|linkid|camp|creative|ascsubtag|psc|th|stype|mc_.*|dclid|yclid)$",
    re.I,
)

ASIN_RE = re.compile(r"/(?:dp|gp/product|gp/aw/d|product)/([A-Z0-9]{10})(?:[/?]|$)", re.I)


def registrable_domain(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


@dataclass
class RetailerMatch:
    name: str
    domain: str
    is_official: bool
    identified_by: str   # domain | icon | unknown


def identify_retailer(url: str, icon_url: Optional[str] = None) -> RetailerMatch:
    host = registrable_domain(url)
    for suffix in sorted(KNOWN_RETAILERS, key=len, reverse=True):
        if host == suffix or host.endswith("." + suffix):
            name, off = KNOWN_RETAILERS[suffix]
            return RetailerMatch(name, suffix, off, "domain")
    if icon_url:
        fname = icon_url.rsplit("/", 1)[-1].lower()
        for k, name in ICON_HINTS.items():
            if fname.startswith(k):
                return RetailerMatch(name, host or "unknown", False, "icon")
    return RetailerMatch(host or "desconocido", host or "unknown", False, "unknown")


def clean_url(url: str) -> str:
    """Remove tracking parameters; keep everything else. Original URLs are always stored separately."""
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not TRACKING_PARAMS.match(k)]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))


def extract_asin(url: str) -> Optional[str]:
    if "amazon." not in url and "amzn." not in url:
        return None
    m = ASIN_RE.search(urlsplit(url).path + "/")
    return m.group(1).upper() if m else None


def extract_retailer_product_id(retailer: str, url: str) -> Optional[str]:
    """Retailer product identifier, only when it is explicitly present in the URL."""
    p = urlsplit(url)
    path = p.path
    if retailer == "Amazon":
        return extract_asin(url)
    if retailer == "MediaMarkt":
        m = re.search(r"-(\d{5,})\.html$", path)
        return m.group(1) if m else None
    if retailer == "El Corte Inglés":
        m = re.search(r"/(A\d{6,})", path)
        return m.group(1) if m else None
    if retailer == "PcComponentes":
        seg = path.strip("/").split("/")
        return seg[-1] if len(seg) == 1 and seg[0] and seg[0] not in ("buscar", "search") else None
    if retailer == "Carrefour":
        m = re.search(r"/(VC4A-\d+|R-[\w-]+|\d{6,})/?p?$", path)
        return m.group(1) if m else None
    if retailer == "FNAC":
        m = re.search(r"/a(\d{5,})", path)
        return m.group(1) if m else None
    if retailer == "Worten":
        m = re.search(r"-(\d{6,})$", path.rstrip("/"))
        return m.group(1) if m else None
    if retailer == "Tienda Oficial Tapo":
        m = re.search(r"/products/([^/?]+)", path)
        return m.group(1) if m else None
    return None


SEARCH_HINTS = ("/s?", "/s/", "/search", "/buscar", "/busqueda", "/b?", "?q=", "&q=", "?k=", "&k=",
                "searchterm", "query=", "/es/search")


def classify_link(retailer: str, url: str) -> str:
    """product | search | category | homepage | other."""
    p = urlsplit(url)
    path = p.path.rstrip("/")
    low = url.lower()
    if not path and not p.query:
        return "homepage"
    if retailer == "Amazon":
        if extract_asin(url):
            return "product"
        if path.startswith("/s") or "/stores/" in path or "k=" in p.query:
            return "search" if ("k=" in p.query or path == "/s") else "category"
        return "other"
    if any(h in low for h in SEARCH_HINTS):
        return "search"
    if extract_retailer_product_id(retailer, url):
        return "product"
    if retailer == "MediaMarkt" and "/category/" in path:
        return "category"
    if retailer == "PcComponentes" and path.count("/") >= 2:
        return "category"
    if "/c/" in path or "/category" in path or "/categoria" in path or "/collections/" in path:
        return "category"
    if "/products/" in path or "/product/" in path or "/p/" in path or re.search(r"\d{6,}", path):
        return "product"
    return "other"
