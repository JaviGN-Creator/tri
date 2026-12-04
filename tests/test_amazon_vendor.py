"""Amazon Vendor module against a fake SP-API (no network, no credentials)."""
from __future__ import annotations

import gzip
import json
from datetime import date

import pytest
from sqlalchemy import select, text

from tri.modules.amazon_vendor import reports as rep
from tri.modules.amazon_vendor.catalog import pack_from_text, parse_item
from tri.modules.amazon_vendor.config import ConfigError, load_config, resolve_marketplace
from tri.modules.amazon_vendor.mapping import model_keys, norm_model

ENV = {"SPAPI_CLIENT_ID": "cid", "SPAPI_CLIENT_SECRET": "csecret", "SPAPI_REFRESH_TOKEN_SPAIN": "rt-spain-SECRET",
       "SPAPI_REFRESH_TOKEN_ES": "rt-es-SECRET", "SP_API_REGION": "eu", "SPAPI_MARKETPLACE": "Spain"}


def test_config_accounts_and_marketplace():
    cfg = load_config(ENV)
    assert [a.label for a in cfg.accounts] == ["es", "spain"]
    assert cfg.marketplace_id == "A1RKKUPIHCS9HS"
    assert cfg.endpoint == "https://sellingpartnerapi-eu.amazon.com"
    assert "SECRET" not in repr(cfg) and "SECRET" not in repr(cfg.accounts[0])
    assert resolve_marketplace("A1RKKUPIHCS9HS") == "A1RKKUPIHCS9HS"
    for v in ("ES", "es-ES", "Amazon.es", "Spain (A1RKKUPIHCS9HS)", "SPAPI_MARKETPLACE=A1RKKUPIHCS9HS", " 'Spain' "):
        assert resolve_marketplace(v) == "A1RKKUPIHCS9HS", v
    assert load_config({**ENV, "SP_API_REGION": "EU-West-1"}).region == "eu"
    alt = load_config({"LWA_CLIENT_ID": "a", "LWA_CLIENT_SECRET": "b", "VENDOR_SPAIN_REFRESH_TOKEN": "t1",
                       "VENDOR_ES_REFRESH_TOKEN": "t2", "SP_API_REGION": "eu", "MARKETPLACE_ID": "A1RKKUPIHCS9HS"})
    assert [a.label for a in alt.accounts] == ["es", "spain"] and alt.client_id == "a"
    with pytest.raises(ConfigError):
        load_config({"SPAPI_CLIENT_ID": "x"})


def test_day_windows_respect_max_span():
    w = rep.day_windows(date(2026, 11, 30), 40)
    assert w[0][0] == date(2026, 10, 22) and w[-1][1] == date(2026, 11, 30)
    assert all((b - a).days + 1 <= 15 for a, b in w)
    assert rep.last_full_week(date(2026, 12, 4)) == (date(2026, 11, 22), date(2026, 11, 28))
    assert rep.last_full_week(date(2026, 12, 4))[0].weekday() == 6   # Sunday


def test_normalise_row_money_and_dates():
    r = rep.normalise_row({"asin": "b0abc", "startDate": "2026-11-01", "endDate": "2026-11-01",
                           "orderedRevenue": {"amount": 123.4, "currencyCode": "EUR"}, "orderedUnits": 3,
                           "glanceViews": None})
    assert r["asin"] == "B0ABC" and r["ordered_revenue"] == 123.4 and r["currency"] == "EUR"
    assert r["ordered_units"] == 3 and r["glance_views"] is None
    assert rep.normalise_row({"startDate": "2026-11-01"}) is None


def test_model_normalisation():
    assert norm_model("Tapo C200") == norm_model("C200") == "c200"
    assert norm_model("Deco X50(3-pack)") == "decox50"
    assert "ax55" in model_keys("Archer AX55")
    assert pack_from_text("TP-Link Deco X50 Pack de 3") == 3 and pack_from_text("Tapo C200") is None
    assert pack_from_text("Deco X50 (3-pack)") == 3 and pack_from_text("Deco X50 Pack") is None


def test_parse_catalog_item():
    item = {"asin": "B0TEST", "summaries": [{"marketplaceId": "A1RKKUPIHCS9HS", "itemName": "Tapo C200", "brand": "Tapo",
                                             "modelNumber": "Tapo C200", "browseClassification": {"displayName": "Cámaras"}}],
            "identifiers": [{"marketplaceId": "A1RKKUPIHCS9HS", "identifiers": [{"identifierType": "EAN", "identifier": "6935364"}]}],
            "images": [{"marketplaceId": "A1RKKUPIHCS9HS", "images": [{"variant": "MAIN", "link": "https://m.media-amazon.com/x.jpg"},
                                                                   {"variant": "PT01", "link": "y"}]}],
            "salesRanks": [{"marketplaceId": "A1RKKUPIHCS9HS", "displayGroupRanks": [{"title": "Electrónica", "rank": 42}],
                            "classificationRanks": [{"title": "Cámaras IP", "rank": 3}]}],
            "attributes": {"bullet_point": [{"value": "a"}, {"value": "b"}]}}
    p = parse_item(item, "A1RKKUPIHCS9HS")
    assert p["eans"] == ["6935364"] and p["image_count"] == 2 and p["bullet_count"] == 2
    assert p["sales_rank"] == 42 and p["sales_rank_category"] == "Electrónica"


# --- end to end with a fake API -----------------------------------------------------------------------------

class Resp:
    def __init__(self, status, body=None, content=None):
        self.status_code, self._body = status, body
        self.content = content if content is not None else (json.dumps(body).encode() if body is not None else b"")

    def json(self):
        if self._body is None:
            raise ValueError
        return self._body


SALES_DOC = {"reportSpecification": {}, "salesByAsin": [
    {"asin": "B0C200TEST", "startDate": "2026-11-20", "endDate": "2026-11-20",
     "orderedRevenue": {"amount": 100.0, "currencyCode": "EUR"}, "orderedUnits": 4},
    {"asin": "B0UNKNOWN1", "startDate": "2026-11-20", "endDate": "2026-11-20",
     "orderedRevenue": {"amount": 50.0, "currencyCode": "EUR"}, "orderedUnits": 1}]}


class FakeSession:
    def __init__(self):
        self.calls, self.n = [], 0

    def post(self, url, data=None, timeout=None):
        assert data["refresh_token"].startswith("rt-")
        if data["refresh_token"] == "rt-es-SECRET":
            return Resp(400, {"error": "invalid_grant", "error_description": "The request has an invalid grant parameter"})
        return Resp(200, {"access_token": "at", "expires_in": 3600})

    def request(self, method, url, params=None, json=None, timeout=None, headers=None):
        self.calls.append((method, url.split(".com", 1)[1]))
        path = url.split(".com", 1)[1]
        if path.endswith("/reports") and method == "POST":
            if json["reportType"] != "GET_VENDOR_SALES_REPORT":
                return Resp(403, {"errors": [{"code": "Unauthorized", "message": "Access to requested resource is denied."}]})
            self.n += 1
            return Resp(202, {"reportId": f"R{self.n}"})
        if "/reports/R" in path:
            return Resp(200, {"processingStatus": "DONE", "reportDocumentId": "D1"})
        if "/documents/" in path:
            return Resp(200, {"reportDocumentId": "D1", "url": "https://s3.example/doc", "compressionAlgorithm": "GZIP"})
        if path.startswith("/catalog/"):
            return Resp(200, {"items": [{"asin": "B0C200TEST", "summaries": [{"marketplaceId": "A1RKKUPIHCS9HS",
                       "itemName": "TP-Link Tapo C200 cámara", "modelNumber": "Tapo C200", "brand": "Tapo"}]}]})
        if "/pricing/" in path:
            return Resp(403, {"errors": [{"code": "Unauthorized", "message": "denied"}]})
        raise AssertionError(path)

    def get(self, url, timeout=None):
        return Resp(200, content=gzip.compress(json.dumps(SALES_DOC).encode()))


@pytest.fixture()
def db_env(tmp_path, monkeypatch):
    from tri.db import session as sess
    from tri.db.models import Brand, Product, ProductVariant
    monkeypatch.setattr(sess, "_engine", None)
    sess.init_db(f"sqlite:///{tmp_path / 't.db'}")
    db = sess.get_session()
    b = Brand(name="Tapo"); db.add(b); db.flush()
    p = Product(source="tplink_es", product_key="/es/c200", brand_id=b.id, model="Tapo C200", official_url="u",
                main_section="Smart Home", status="active")
    db.add(p); db.flush()
    db.add(ProductVariant(product_id=p.id, variant_key="default", pack_size=1)); db.commit(); db.close()
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr("tri.config.settings", type("S", (), {"exports_dir": tmp_path})(), raising=False)
    return tmp_path


def test_check_and_sync_end_to_end(db_env, monkeypatch):
    from tri.db.session import get_session
    from tri.db.models import AmazonCatalogItem, AmazonVendorMetric, AmazonReportRequest
    from tri.modules.amazon_vendor import client as cl, pipeline
    fake = FakeSession()
    monkeypatch.setattr(cl.requests, "Session", lambda: fake)
    monkeypatch.setattr(cl.time, "sleep", lambda s: None)
    monkeypatch.setattr(rep.time, "sleep", lambda s: None)
    monkeypatch.setattr(pipeline.settings, "exports_dir", db_env, raising=False)
    out = pipeline.run(mode="check", today=date(2026, 12, 4))
    assert out["accounts"] == {"es": "auth_failed", "spain": "auth_ok"}
    assert out["catalog"]["mapping"] == {"model_number": 1, "unmapped": 1}
    report = (db_env / "amazon_spapi_access.md").read_text()
    assert "SECRET" not in report and "s3.example" not in report
    assert "⛔ sin permiso" in report and "✅ autorizado, con datos" in report and "login fallido" in report

    out = pipeline.run(mode="sync", days=20, today=date(2026, 12, 4))   # 2 windows; same rows -> upsert
    db = get_session()
    assert db.scalars(select(AmazonVendorMetric)).all().__len__() == 4   # manufacturing + sourcing views
    metrics = list(db.scalars(select(AmazonVendorMetric).where(AmazonVendorMetric.distributor_view == "MANUFACTURING")))
    assert len(metrics) == 2 and {m.ordered_units for m in metrics} == {4, 1}
    item = db.scalars(select(AmazonCatalogItem).where(AmazonCatalogItem.asin == "B0C200TEST")).one()
    assert item.mapping_method == "model_number" and item.variant_id is not None
    reqs = db.scalars(select(AmazonReportRequest.status)).all()
    assert "unauthorised" in reqs and "auth_failed" in reqs
    with db.bind.connect() as c:
        rows = c.execute(text("SELECT asin, ordered_units FROM web_amazon_daily ORDER BY asin")).all()
        assert rows == [("B0C200TEST", 4), ("B0UNKNOWN1", 1)]
        assert c.execute(text("SELECT model FROM web_amazon_items WHERE asin='B0C200TEST'")).scalar() == "Tapo C200"
        assert c.execute(text("SELECT COUNT(*) FROM web_amazon_access")).scalar() > 5
