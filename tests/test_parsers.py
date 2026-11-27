from pathlib import Path

from tri.core.retailers import classify_link, clean_url, extract_asin, identify_retailer
from tri.modules.catalogue_tplink_es.parsers import parse_detail, parse_listing, parse_navigation

FX = Path(__file__).parent / "fixtures"
SECTIONS = {"for-home": "Redes", "smart-home": "Smart Home"}


def test_navigation_has_both_sections():
    nav = parse_navigation((FX / "home.html").read_text(), SECTIONS)
    secs = {n.section for n in nav}
    assert secs == {"Redes", "Smart Home"}
    cats = {(n.section, n.category) for n in nav}
    assert ("Smart Home", "Cámara de Vigilancia") in cats
    assert ("Redes", "Extensión de Red") in cats
    assert not any("business-networking" in n.url for n in nav)


def test_listing_parses_products_and_pagination():
    prods, pages = parse_listing((FX / "listing_cloud_camera_p1.html").read_text(),
                                 "https://www.tp-link.com/es/home-networking/cloud-camera/")
    assert len(prods) == 24 and pages[:2] == [1, 2]
    c260 = next(p for p in prods if p.model == "Tapo C260")
    assert len(c260.variants) == 1 and len(c260.variants[0].wtb) == 5


def test_listing_pack_variants():
    prods, _ = parse_listing((FX / "listing_deco_p1.html").read_text(),
                             "https://www.tp-link.com/es/home-networking/deco/")
    be65 = next(p for p in prods if p.model == "Deco BE65")
    assert [v.pack_label for v in be65.variants] == ["Paquete de 3", "Paquete de 2", "Paquete de 1"]
    assert len({v.source_variant_id for v in be65.variants}) == 3
    assert "%20" in be65.variants[1].url


def test_detail_page():
    d = parse_detail((FX / "detail_tapo_c260.html").read_text(), "u")
    assert d.model == "Tapo C260" and len(d.wtb) == 5 and d.image_url.startswith("https://static.tp-link.com")
    urls = [w.url for w in d.wtb]
    assert any("amazon.es/dp/B0FG2RNTX6" in u and "tag=maas" in u for u in urls)  # tracking kept


def test_retailer_helpers():
    u = "https://www.amazon.es/dp/B0FG2RNTX6?maas=x&ref_=aa_maas&tag=maas"
    assert identify_retailer(u).name == "Amazon"
    assert extract_asin(u) == "B0FG2RNTX6"
    assert clean_url(u) == "https://www.amazon.es/dp/B0FG2RNTX6"
    assert classify_link("Amazon", u) == "product"
    assert classify_link("Amazon", "https://www.amazon.es/s?k=tapo") == "search"
    assert identify_retailer("https://es.store.tapo.com/products/tapo-c260").is_official
