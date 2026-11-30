"""Retailer page parsers (fixtures saved from the real pages, gzip-compressed) and pipeline helpers."""
import gzip
from pathlib import Path

from tri.modules.retail_pages.parsers import parse_alcampo, parse_euro, parse_jsonld_page, parse_tapo_store
from tri.modules.retail_pages.pipeline import shopify_js_url
from tri.modules.retail_pages.sources import host_min_delays, source_for

FX = Path(__file__).parent / "fixtures"


def fx(name: str) -> str:
    return gzip.open(FX / f"{name}.gz", "rt", encoding="utf-8").read()


def test_parse_euro_formats():
    assert parse_euro("€1.299,99") == 1299.99
    assert parse_euro("59,89 € Unidad") == 59.89
    assert parse_euro("549.99") == 549.99
    assert parse_euro("PVPR €609,99") == 609.99
    assert parse_euro("1.299") == 1299.0
    assert parse_euro("sin precio") is None
    assert parse_euro(None) is None


def test_tapo_store_with_reviews():
    d = parse_tapo_store(fx("tapo_c230.html"), fx("tapo_c230.js"))
    assert (d.price, d.regular_price, d.recommended_price) == (32.99, 34.99, 46.99)
    assert d.availability == "in_stock" and d.currency == "EUR"
    assert (d.rating, d.review_count) == (4.67, 12)
    assert d.image_count == 9 and d.has_video is False
    assert d.description_chars > 1000 and d.bullet_count == 8 and d.has_specs is True
    assert d.gtin == "8885021371658"
    assert "C230" in d.title and d.complete


def test_tapo_store_without_reviews_records_zero_not_rating():
    d = parse_tapo_store(fx("tapo_deco_be65_3pack.html"), fx("tapo_deco_be65_3pack.js"))
    assert d.review_count == 0 and d.rating is None
    assert (d.price, d.regular_price, d.recommended_price) == (549.99, 649.99, 609.99)
    assert d.image_count == 8


def test_tapo_store_without_product_json_keeps_page_values():
    d = parse_tapo_store(fx("tapo_c230.html"), None)
    assert d.price == 32.99 and d.review_count == 12
    assert d.availability == "in_stock"            # from the page's schema.org offer


def test_alcampo_page():
    d = parse_alcampo(fx("alcampo_re450.html"))
    assert d.price == 59.89 and d.availability == "in_stock"
    assert d.review_count == 0 and d.rating is None
    assert d.image_count == 5 and d.description_chars > 1000 and d.has_specs is True
    assert "RE450" in d.title


def test_generic_jsonld_does_not_invent_reviews():
    d = parse_jsonld_page(fx("alcampo_re450.html"))
    assert d.price == 59.89
    assert d.review_count is None and d.rating is None   # not in its JSON-LD: unknown, not 0


def test_waf_challenge_page_has_no_product_data():
    html = "<html><head><title>x</title></head><body><h1>JavaScript is disabled</h1></body></html>"
    d = parse_alcampo(html)
    assert d.price is None and not d.complete


def test_shopify_js_url_and_sources():
    assert shopify_js_url("https://es.store.tapo.com/products/tapo-c230?variant=1") == \
        "https://es.store.tapo.com/products/tapo-c230.js"
    assert source_for("MediaMarkt").method is None and source_for("PcComponentes").method is None
    assert source_for("Amazon").method is None
    assert source_for("Tienda Oficial Tapo").method == "shopify_tapo"
    assert source_for("Tienda nueva").method == "schema_org_jsonld"
    assert host_min_delays()["www.compraonline.alcampo.es"] >= 10
