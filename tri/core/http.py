"""Polite HTTP client shared by all acquisition modules.

- Respects robots.txt per host.
- Random delay (jitter) between requests to the same host, like a person browsing; a longer
  ``Crawl-delay`` declared in robots.txt is honoured.
- Retries with exponential backoff on network errors, 429 and 5xx.
- Optional on-disk cache so an interrupted run can resume without re-downloading.
- Never tries to solve or bypass CAPTCHAs or anti-bot pages: those are reported as blocked.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

from tri.config import settings

log = logging.getLogger(__name__)

BLOCK_MARKERS = (
    "captcha", "robot check", "are you a human", "access denied", "cf-chl", "px-captcha",
    "validatecaptcha", "datadome", "perimeterx", "request unsuccessful", "incapsula",
)


@dataclass
class FetchResult:
    url: str
    final_url: Optional[str]
    status: Optional[int]
    text: str = ""
    redirects: list = field(default_factory=list)
    error: Optional[str] = None
    blocked: bool = False
    from_cache: bool = False
    disallowed: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and self.status is not None and 200 <= self.status < 300 and not self.blocked


class PoliteClient:
    def __init__(self, cache: bool = True, delay: tuple[float, float] | None = None,
                 host_min_delay: dict[str, float] | None = None):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": settings.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": settings.accept_language,
        })
        self.cache = cache
        self.delay = delay or (settings.delay_min, settings.delay_max)
        self._last: dict[str, float] = {}
        self.host_min_delay = host_min_delay or {}   # slower pace for hosts that ask for it
        self._robots: dict[str, Optional[RobotFileParser]] = {}
        settings.cache_dir.mkdir(parents=True, exist_ok=True)
        self.requests_made = 0

    # ---------- robots ----------
    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            rp = RobotFileParser()
            try:
                self._wait(parts.netloc)
                r = self.session.get(host + "/robots.txt", timeout=settings.timeout)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                else:
                    rp = None  # no robots file -> allowed
            except requests.RequestException as e:  # unreachable robots -> be permissive but log
                log.warning("robots.txt not readable for %s: %s", host, e)
                rp = None
            self._robots[host] = rp
        rp = self._robots[host]
        return True if rp is None else rp.can_fetch(settings.user_agent, url)

    # ---------- pacing ----------
    def crawl_delay(self, netloc: str) -> float:
        for key, rp in self._robots.items():
            if rp is not None and urlsplit(key).netloc == netloc:
                try:
                    return float(rp.crawl_delay(settings.user_agent) or 0)
                except (TypeError, ValueError):
                    return 0.0
        return 0.0

    def _wait(self, netloc: str) -> None:
        last = self._last.get(netloc)
        target = max(random.uniform(*self.delay), self.crawl_delay(netloc))
        if netloc in self.host_min_delay:
            target = max(target, self.host_min_delay[netloc] + random.uniform(0, 3))
        if last is not None:
            elapsed = time.monotonic() - last
            if elapsed < target:
                time.sleep(target - elapsed)
        self._last[netloc] = time.monotonic()

    # ---------- cache ----------
    def _cache_path(self, url: str) -> Path:
        return settings.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _cache_get(self, url: str) -> Optional[FetchResult]:
        p = self._cache_path(url)
        if not (self.cache and p.exists()):
            return None
        if time.time() - p.stat().st_mtime > settings.cache_ttl_hours * 3600:
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
        return FetchResult(**d, from_cache=True)

    def _cache_put(self, res: FetchResult) -> None:
        if not self.cache or not res.ok:
            return
        d = {k: getattr(res, k) for k in ("url", "final_url", "status", "text", "redirects")}
        self._cache_path(res.url).write_text(json.dumps(d), encoding="utf-8")

    # ---------- fetch ----------
    def get(self, url: str, *, use_cache: bool = True, check_robots: bool = True,
            allow_redirects: bool = True) -> FetchResult:
        if use_cache:
            c = self._cache_get(url)
            if c:
                return c
        if check_robots and not self.allowed(url):
            return FetchResult(url, None, None, error="disallowed by robots.txt", disallowed=True)
        netloc = urlsplit(url).netloc
        last_err = None
        for attempt in range(settings.max_retries + 1):
            self._wait(netloc)
            try:
                self.requests_made += 1
                r = self.session.get(url, timeout=settings.timeout, allow_redirects=allow_redirects)
                hist = [{"url": h.url, "status": h.status_code} for h in r.history]
                ctype = r.headers.get("content-type", "")
                text = r.text if not ctype or any(t in ctype for t in ("html", "json", "javascript", "xml")) else ""
                low = text[:20000].lower()
                # 202 + HTML is how JavaScript challenges (e.g. AWS WAF) answer: treated as a block, never solved.
                blocked = r.status_code in (202, 403, 429, 503) or any(m in low for m in BLOCK_MARKERS)
                res = FetchResult(url, r.url, r.status_code, text, hist, blocked=blocked)
                if r.status_code == 429 or 500 <= r.status_code < 600:
                    last_err = f"HTTP {r.status_code}"
                    if attempt < settings.max_retries:
                        time.sleep(min(60, (2 ** attempt) * 5 + random.uniform(0, 3)))
                        continue
                    res.error = last_err
                    return res
                if use_cache:
                    self._cache_put(res)
                return res
            except requests.RequestException as e:
                last_err = f"{type(e).__name__}: {e}"
                log.warning("GET %s failed (attempt %d): %s", url, attempt + 1, last_err)
                if attempt < settings.max_retries:
                    time.sleep(min(60, (2 ** attempt) * 5 + random.uniform(0, 3)))
        return FetchResult(url, None, None, error=last_err)


    def get_bytes(self, url: str, *, check_robots: bool = True) -> tuple[Optional[int], bytes, str, Optional[str]]:
        """Binary download (images) with the same robots.txt check, pacing and retries.

        Returns (status, content, content_type, error)."""
        if check_robots and not self.allowed(url):
            return None, b"", "", "disallowed by robots.txt"
        netloc = urlsplit(url).netloc
        err = None
        for attempt in range(settings.max_retries + 1):
            self._wait(netloc)
            try:
                self.requests_made += 1
                r = self.session.get(url, timeout=settings.timeout, headers={"Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
                if r.status_code == 429 or 500 <= r.status_code < 600:
                    err = f"HTTP {r.status_code}"
                    if attempt < settings.max_retries:
                        time.sleep(min(60, (2 ** attempt) * 5 + random.uniform(0, 3)))
                        continue
                    return r.status_code, b"", "", err
                return r.status_code, r.content, r.headers.get("content-type", ""), None if r.ok else f"HTTP {r.status_code}"
            except requests.RequestException as e:
                err = f"{type(e).__name__}: {e}"
                if attempt < settings.max_retries:
                    time.sleep(min(60, (2 ** attempt) * 5 + random.uniform(0, 3)))
        return None, b"", "", err
