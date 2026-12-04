"""SP-API settings from environment variables. Values are never logged.

    SPAPI_CLIENT_ID, SPAPI_CLIENT_SECRET   LWA app credentials
    SPAPI_REFRESH_TOKEN_<LABEL>            one per authorised vendor account (e.g. _SPAIN, _ES)
    SP_API_REGION                          eu | na | fe (default eu)
    SPAPI_MARKETPLACE                      marketplace id (A1RKKUPIHCS9HS) or a country name/code (ES, Spain)
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

ENDPOINTS = {
    "eu": "https://sellingpartnerapi-eu.amazon.com",
    "na": "https://sellingpartnerapi-na.amazon.com",
    "fe": "https://sellingpartnerapi-fe.amazon.com",
}
LWA_URL = "https://api.amazon.com/auth/o2/token"
MARKETPLACES = {"es": "A1RKKUPIHCS9HS", "spain": "A1RKKUPIHCS9HS", "españa": "A1RKKUPIHCS9HS",
                "espana": "A1RKKUPIHCS9HS", "amazon.es": "A1RKKUPIHCS9HS"}
TOKEN_PREFIX = "SPAPI_REFRESH_TOKEN_"


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Account:
    label: str            # lower-case suffix of the secret name: SPAPI_REFRESH_TOKEN_SPAIN -> "spain"
    refresh_token: str

    def __repr__(self) -> str:  # never show the token
        return f"Account({self.label!r})"


@dataclass(frozen=True)
class SpApiConfig:
    client_id: str
    client_secret: str
    region: str
    endpoint: str
    marketplace_id: str
    accounts: tuple[Account, ...]

    def __repr__(self) -> str:
        return (f"SpApiConfig(region={self.region!r}, marketplace_id={self.marketplace_id!r}, "
                f"accounts={[a.label for a in self.accounts]})")


def resolve_marketplace(value: str | None) -> str:
    v = (value or "").strip()
    if not v:
        return MARKETPLACES["es"]
    if re.fullmatch(r"A[0-9A-Z]{9,15}", v):
        return v
    if v.lower() in MARKETPLACES:
        return MARKETPLACES[v.lower()]
    raise ConfigError("SPAPI_MARKETPLACE is not a marketplace id nor a known country (ES / Spain)")


def load_config(env=os.environ) -> SpApiConfig:
    missing = [k for k in ("SPAPI_CLIENT_ID", "SPAPI_CLIENT_SECRET") if not env.get(k, "").strip()]
    if missing:
        raise ConfigError("Missing environment variables: " + ", ".join(missing))
    region = (env.get("SP_API_REGION") or env.get("SPAPI_REGION") or "eu").strip().lower()
    if region in ("europe", "eu-west-1"):
        region = "eu"
    if region not in ENDPOINTS:
        raise ConfigError("SP_API_REGION must be eu, na or fe")
    accounts = tuple(Account(k[len(TOKEN_PREFIX):].lower(), v.strip())
                     for k, v in sorted(env.items()) if k.startswith(TOKEN_PREFIX) and v.strip())
    if not accounts:
        raise ConfigError(f"No {TOKEN_PREFIX}<LABEL> variables found")
    return SpApiConfig(env["SPAPI_CLIENT_ID"].strip(), env["SPAPI_CLIENT_SECRET"].strip(), region,
                       ENDPOINTS[region], resolve_marketplace(env.get("SPAPI_MARKETPLACE")), accounts)
