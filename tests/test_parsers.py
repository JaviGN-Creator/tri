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


def test_mercusys_listing_and_nav():
    from tri.modules.catalogue_mercusys_es.parsers import parse_detail as m_detail
    from tri.modules.catalogue_mercusys_es.parsers import parse_listing as m_listing
    from tri.modules.catalogue_mercusys_es.parsers import parse_navigation as m_nav
    nav = m_nav((FX / "mercusys_home.html").read_text(), {"smart-camera": "Smart Home"}, "Redes")
    assert any(n.category == "Cámaras Inteligentes" and n.section == "Smart Home" for n in nav)
    prods, _ = m_listing((FX / "mercusys_listing_mesh.html").read_text(), "https://www.mercusys.com/es/product/mesh/")
    h60x = next(p for p in prods if p.model == "Halo H60X")
    assert [v.pack_label for v in h60x.variants] == ["3-pack", "2-pack"]
    assert len(h60x.variants[0].wtb) == 3 and h60x.variants[0].wtb[0].icon_alt
    assert m_detail((FX / "mercusys_detail_h47be.html").read_text(), "u")["version"] == "V2"


def test_product_key_ignores_version_segment():
    from tri.modules.catalogue_tplink_es.pipeline import product_key
    base = "https://www.tp-link.com/es/home-networking/soho-switch/tl-sg105/"
    assert product_key(base) == product_key(base + "v6/") == "/es/home-networking/soho-switch/tl-sg105/"
    assert product_key(base + "v1%20(4-pack)/") == product_key(base)


def test_model_on_page():
    from tri.imports.search_links import _model_on_page
    assert _model_on_page("TL-SG1005D", "Switch TP-Link TL‑SG1005D 5 puertos")
    assert _model_on_page("Tapo C410", "Tapo C410(4-Pack) cámara")
    assert not _model_on_page("Tapo C410", "Tapo C420 cámara")
