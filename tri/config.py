"""Central configuration. Values come from environment variables (or a local .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _f(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def normalize_db_url(url: str) -> str:
    """Accept the connection string exactly as Supabase shows it (postgresql://… or postgres://…), select the
    psycopg 3 driver (the one installed) and percent-encode a password that contains @ / ? # [ ] or spaces,
    which would otherwise break the URL."""
    from urllib.parse import quote

    url = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    if not url.startswith("postgresql"):
        return url
    scheme, rest = url.split("://", 1)
    # The credentials end at the LAST "@" before the host (passwords may contain "@").
    slash = rest.find("/", rest.rfind("@") + 1) if "@" in rest else -1
    netloc, path = (rest[:slash], rest[slash:]) if slash >= 0 else (rest, "")
    if "@" not in netloc:
        return url
    creds, host = netloc.rsplit("@", 1)
    if ":" in creds:
        user, password = creds.split(":", 1)
        creds = f"{user}:{quote(password, safe='%!$&()*+,;=-._~')}"
    return f"{scheme}://{creds}@{host}{path}"


@dataclass(frozen=True)
class Settings:
    database_url: str = normalize_db_url(
        os.environ.get("TRI_DATABASE_URL") or f"sqlite:///{ROOT / 'data' / 'tri.db'}")
    cache_dir: Path = Path(os.environ.get("TRI_CACHE_DIR", ROOT / "data" / "http_cache"))
    exports_dir: Path = Path(os.environ.get("TRI_EXPORTS_DIR", ROOT / "exports"))
    # Polite pacing: a random delay between min and max seconds before each request to the same host.
    delay_min: float = _f("TRI_DELAY_MIN", 2.0)
    delay_max: float = _f("TRI_DELAY_MAX", 3.0)
    timeout: float = _f("TRI_HTTP_TIMEOUT", 30.0)
    max_retries: int = int(os.environ.get("TRI_MAX_RETRIES", 3))
    user_agent: str = os.environ.get(
        "TRI_USER_AGENT",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36",
    )
    accept_language: str = "es-ES,es;q=0.9,en;q=0.6"
    # Hours a cached page stays valid (lets an interrupted run resume without re-fetching).
    cache_ttl_hours: float = _f("TRI_CACHE_TTL_HOURS", 20.0)


settings = Settings()

# Brands in TRI's scope. Products of other brands found on official sites (e.g. Kasa) are kept in the
# database with status "out_of_scope" and excluded from exports.
IN_SCOPE_BRANDS = tuple(b.strip() for b in os.environ.get("TRI_BRANDS", "TP-Link,Tapo,Mercusys").split(","))


@dataclass(frozen=True)
class TPLinkESConfig:
    base_url: str = "https://www.tp-link.com"
    locale_path: str = "/es/"
    source_code: str = "tplink_es"
    # Navigation sections in scope: data-id of the nav <li> -> label used in TRI.
    sections: dict = field(default_factory=lambda: {"for-home": "Redes", "smart-home": "Smart Home"})
    max_pages_per_listing: int = 50


tplink_es = TPLinkESConfig()
