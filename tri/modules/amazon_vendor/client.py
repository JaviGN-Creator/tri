"""Minimal SP-API client: LWA access tokens, per-operation rate limiting and retries.

Since October 2023 SP-API needs no AWS SigV4 signature: an LWA access token in `x-amz-access-token` is enough.
Errors carry only HTTP status and Amazon's error code/message: never tokens, secrets or presigned URLs.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import requests

from tri.modules.amazon_vendor.config import LWA_URL, Account, SpApiConfig

log = logging.getLogger(__name__)

# Documented default rate limits (requests per second, burst) of the operations used.
RATE_LIMITS = {
    "createReport": (0.0167, 15),
    "getReport": (2.0, 15),
    "getReportDocument": (0.0167, 15),
    "searchCatalogItems": (2.0, 2),
    "getCatalogItem": (2.0, 2),
    "getItemOffers": (0.5, 1),
}


class SpApiError(RuntimeError):
    def __init__(self, operation: str, status: int | None, code: str | None, message: str | None):
        self.operation, self.status, self.code, self.message = operation, status, code, (message or "")[:500]
        super().__init__(f"{operation}: HTTP {status} {code or ''} {self.message}".strip())

    @property
    def unauthorised(self) -> bool:
        return self.status in (401, 403)


@dataclass
class _Bucket:
    rate: float
    burst: int
    tokens: float = field(default=-1.0)
    updated: float = field(default_factory=time.monotonic)

    def take(self, sleep=time.sleep) -> None:
        if self.tokens < 0:
            self.tokens = float(self.burst)
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.updated) * self.rate)
        self.updated = now
        if self.tokens < 1:
            wait = (1 - self.tokens) / self.rate
            log.info("Rate limit: waiting %.0f s", wait)
            sleep(wait)
            self.tokens, self.updated = 1.0, time.monotonic()
        self.tokens -= 1


def _error_of(resp: requests.Response) -> tuple[str | None, str | None]:
    try:
        body = resp.json()
    except ValueError:
        return None, None
    if isinstance(body, dict):
        if body.get("errors"):
            e = body["errors"][0]
            return e.get("code"), e.get("message")
        if "error" in body:  # LWA
            return body.get("error"), body.get("error_description")
    return None, None


class SpApiClient:
    def __init__(self, cfg: SpApiConfig, account: Account, session: requests.Session | None = None,
                 max_retries: int = 5, sleep=time.sleep):
        self.cfg, self.account = cfg, account
        self.http = session or requests.Session()
        self.max_retries, self.sleep = max_retries, sleep
        self._token: str | None = None
        self._token_expiry = 0.0
        self._buckets = {op: _Bucket(r, b) for op, (r, b) in RATE_LIMITS.items()}

    # -- auth ---------------------------------------------------------------------------------------
    def access_token(self) -> str:
        if self._token and time.monotonic() < self._token_expiry - 60:
            return self._token
        resp = self.http.post(LWA_URL, data={
            "grant_type": "refresh_token", "refresh_token": self.account.refresh_token,
            "client_id": self.cfg.client_id, "client_secret": self.cfg.client_secret}, timeout=30)
        if resp.status_code != 200:
            code, msg = _error_of(resp)
            raise SpApiError("lwa_token", resp.status_code, code, msg)
        body = resp.json()
        self._token = body["access_token"]
        self._token_expiry = time.monotonic() + int(body.get("expires_in", 3600))
        return self._token

    # -- requests -----------------------------------------------------------------------------------
    def request(self, operation: str, method: str, path: str, *, params=None, json=None) -> dict:
        bucket = self._buckets.get(operation)
        for attempt in range(self.max_retries + 1):
            if bucket:
                bucket.take(self.sleep)
            try:
                resp = self.http.request(method, self.cfg.endpoint + path, params=params, json=json, timeout=60,
                                         headers={"x-amz-access-token": self.access_token(),
                                                  "user-agent": "TRI/1.0 (Language=Python)",
                                                  "content-type": "application/json"})
            except requests.RequestException as exc:  # network: message has no credentials (only host/path)
                if attempt == self.max_retries:
                    raise SpApiError(operation, None, type(exc).__name__, "network error") from None
                self.sleep(min(60, 2 ** attempt * 2))
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                wait = 60 if resp.status_code == 429 and bucket and bucket.rate < 0.1 else min(60, 2 ** attempt * 2)
                log.info("%s: HTTP %s, retry in %s s", operation, resp.status_code, wait)
                self.sleep(wait)
                continue
            if resp.status_code >= 400:
                code, msg = _error_of(resp)
                raise SpApiError(operation, resp.status_code, code, msg)
            return resp.json() if resp.content else {}
        raise SpApiError(operation, None, "retries_exhausted", None)

    def download(self, url: str) -> bytes:
        """Report documents are presigned S3 URLs: no auth header, and the URL is never logged."""
        for attempt in range(4):
            try:
                resp = self.http.get(url, timeout=120)
                if resp.status_code == 200:
                    return resp.content
                status = resp.status_code
            except requests.RequestException:
                status = None
            if attempt < 3:
                self.sleep(5 * (attempt + 1))
        raise SpApiError("downloadReportDocument", status, None, "download failed")
