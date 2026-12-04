import json

from sqlalchemy import create_engine, text

from tri.db.models import Base, Brand, Product, ProductVariant, Retailer, RetailerListing
from tri.db.views import WEB_VIEWS, create_views
from sqlalchemy.orm import Session


def test_web_views_expose_active_rows_and_merge_retail_models(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 't.db'}")
    Base.metadata.create_all(eng)
    create_views(eng)
    create_views(eng)  # idempotent
    with Session(eng) as db:
        tapo = Brand(name="Tapo")
        amazon = Retailer(name="Amazon", domain="amazon.es")
        c200 = Product(source="t", product_key="/c200/", brand=tapo, model="Tapo C200", official_url="u", status="active")
        db.add_all([tapo, amazon, c200]); db.flush()
        tc70 = Product(source="t", product_key="/tc70/", model="TC70", official_url="u2", status="active",
                       canonical_product_id=c200.id)
        eol = Product(source="t", product_key="/old/", brand=tapo, model="Old", official_url="u3", status="eol")
        db.add_all([tc70, eol]); db.flush()
        v1 = ProductVariant(product=c200, variant_key="default")
        v2 = ProductVariant(product=tc70, variant_key="default")
        v3 = ProductVariant(product=eol, variant_key="default")
        db.add_all([v1, v2, v3]); db.flush()
        db.add_all([
            RetailerListing(variant_id=v2.id, retailer_id=amazon.id, original_url="a", link_type="product", found_on="search"),
            RetailerListing(variant_id=v1.id, retailer_id=amazon.id, original_url="b", link_type="product", found_on="both", active=False),
            RetailerListing(variant_id=v3.id, retailer_id=amazon.id, original_url="c", link_type="product", found_on="both"),
        ])
        db.commit()
    with eng.connect() as c:
        variants = c.execute(text("SELECT * FROM web_variants ORDER BY variant_id")).mappings().all()
        listings = c.execute(text("SELECT * FROM web_listings")).mappings().all()
    assert [v["web_model"] for v in variants] == ["Tapo C200", "TC70"]           # EOL excluded
    tc = variants[1]
    assert tc["model"] == "Tapo C200" and tc["retail_equivalent_of"] == "Tapo C200"
    assert tc["canonical_product_id"] == variants[0]["product_id"] and tc["brand"] == "Tapo"
    assert [l["original_url"] for l in listings] == ["a"]                         # inactive and EOL excluded
    assert set(WEB_VIEWS) == {"web_variants", "web_listings", "web_runs", "web_observations"}


def test_web_observations_keep_last_data_after_a_blocked_visit(tmp_path):
    from datetime import datetime, timezone
    from tri.db.models import ListingObservation
    eng = create_engine(f"sqlite:///{tmp_path / 'o.db'}")
    Base.metadata.create_all(eng)
    create_views(eng)
    t = lambda h: datetime(2026, 11, 30, h, tzinfo=timezone.utc)
    with Session(eng) as db:
        r = Retailer(name="Alcampo", domain="alcampo.es")
        p = Product(source="t", product_key="/re450/", model="RE450", official_url="u", status="active")
        db.add_all([r, p]); db.flush()
        v = ProductVariant(product=p, variant_key="default"); db.add(v); db.flush()
        l1 = RetailerListing(variant_id=v.id, retailer_id=r.id, original_url="a", link_type="product", found_on="both")
        l2 = RetailerListing(variant_id=v.id, retailer_id=r.id, original_url="b", link_type="product", found_on="both")
        db.add_all([l1, l2]); db.flush()
        db.add_all([
            ListingObservation(listing_id=l1.id, observed_at=t(8), status="ok", price=59.89, review_count=0, title="RE450"),
            ListingObservation(listing_id=l1.id, observed_at=t(9), status="blocked", status_detail="HTTP 202"),
            ListingObservation(listing_id=l2.id, observed_at=t(9), status="no_source", status_detail="sin fuente"),
        ])
        id1, id2 = l1.id, l2.id
        db.commit()
    with eng.connect() as c:
        rows = {r["listing_id"]: r for r in c.execute(text("SELECT * FROM web_observations")).mappings().all()}
    assert rows[id1]["last_status"] == "blocked" and rows[id1]["last_status_detail"] == "HTTP 202"
    assert float(rows[id1]["price"]) == 59.89 and rows[id1]["data_status"] == "ok"   # last data kept
    assert rows[id2]["last_status"] == "no_source" and rows[id2]["price"] is None
