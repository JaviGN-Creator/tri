"""Product thumbnails for the web platform, downloaded from the official sites' image CDNs.

Images are fetched once per URL (incremental), resized to small WebP thumbnails and saved in
``web/img/products/`` with a manifest ``index.json`` mapping each original image URL to its file. The web app
uses the thumbnail when the manifest has it and the original URL otherwise. Only official image hosts are
downloaded; the original URL is always kept in the database.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from sqlalchemy import text

from tri.config import ROOT
from tri.core.http import PoliteClient
from tri.db.session import get_engine, init_db

log = logging.getLogger(__name__)

OUT_DIR = ROOT / "web" / "img" / "products"
OFFICIAL_IMAGE_HOSTS = {"static.tp-link.com", "www.tp-link.com", "static.mercusys.com", "www.mercusys.com"}
THUMB_PX = 320          # longest side; shown at 44-96 px, sharp on 2x screens
WEBP_QUALITY = 80


def thumb_name(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".webp"


def make_thumbnail(content: bytes) -> bytes:
    im = Image.open(io.BytesIO(content))
    im.load()
    im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") or "transparency" in im.info else im.convert("RGB")
    im.thumbnail((THUMB_PX, THUMB_PX), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "WEBP", quality=WEBP_QUALITY, method=6)
    return out.getvalue()


def image_urls() -> list[str]:
    init_db()
    with get_engine().connect() as c:
        rows = c.execute(text("SELECT DISTINCT image_url FROM web_variants WHERE image_url IS NOT NULL "
                              "UNION SELECT DISTINCT variant_image_url FROM web_variants WHERE variant_image_url IS NOT NULL"))
        return sorted({r[0] for r in rows})


def export_images(out_dir: Path | None = None, limit: int | None = None, delay=(1.0, 1.8)) -> dict:
    out = Path(out_dir or OUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "index.json"
    manifest: dict[str, str] = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    urls = image_urls()
    client = PoliteClient(cache=False, delay=delay)
    stats = {"urls": len(urls), "already": 0, "downloaded": 0, "skipped_host": 0, "failed": 0, "failures": []}
    todo = []
    for url in urls:
        name = thumb_name(url)
        if manifest.get(url) == name and (out / name).exists():
            stats["already"] += 1
        elif urlsplit(url).netloc not in OFFICIAL_IMAGE_HOSTS:
            stats["skipped_host"] += 1
        else:
            todo.append(url)
    for i, url in enumerate(todo[:limit] if limit else todo, 1):
        status, content, ctype, err = client.get_bytes(url)
        try:
            if err or not content:
                raise ValueError(err or "empty response")
            (out / thumb_name(url)).write_bytes(make_thumbnail(content))
            manifest[url] = thumb_name(url)
            stats["downloaded"] += 1
        except Exception as e:  # noqa: BLE001 - one bad image must not stop the run
            stats["failed"] += 1
            stats["failures"].append({"url": url, "error": str(e)[:200]})
            log.warning("image %s failed: %s", url, e)
        if i % 25 == 0:
            log.info("images: %d/%d", i, len(todo))
            manifest_path.write_text(json.dumps(manifest, indent=0, sort_keys=True), "utf-8")   # resumable
    manifest_path.write_text(json.dumps(manifest, indent=0, sort_keys=True), "utf-8")
    stats["failures"] = stats["failures"][:20]
    return stats
