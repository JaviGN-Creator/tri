from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from tri.config import normalize_db_url
from tri.db.copy import copy_database
from tri.db.models import Base, Brand, Product, ProductVariant
from tri.db.session import init_db


def _source(path):
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    with Session(eng) as db:
        tapo = Brand(name="Tapo")
        c200 = Product(source="t", product_key="/c200/", brand=tapo, model="Tapo C200", official_url="u")
        db.add_all([tapo, c200]); db.flush()
        tc70 = Product(source="t", product_key="/tc70/", model="TC70", official_url="u2")
        db.add(tc70); db.flush()
        tc70.canonical_product_id = c200.id
        db.add(ProductVariant(product=tc70, variant_key="default"))
        db.commit()
    return f"sqlite:///{path}"


def test_copy_is_additive_and_keeps_self_references(tmp_path):
    src = _source(tmp_path / "src.db")
    target = init_db(f"sqlite:///{tmp_path / 'dst.db'}")
    first = copy_database(src, target)
    assert first["products"] == {"source": 2, "inserted": 2, "already_there": 0}
    second = copy_database(src, target)
    assert sum(s["inserted"] for s in second.values()) == 0
    with Session(target) as db:
        tc70 = db.scalar(select(Product).where(Product.model == "TC70"))
        assert tc70.canonical_product_id is not None
        assert db.scalar(select(func.count()).select_from(ProductVariant)) == 1


def test_normalize_db_url_accepts_supabase_strings():
    assert normalize_db_url("postgresql://u:p@h:5432/postgres") == "postgresql+psycopg://u:p@h:5432/postgres"
    assert normalize_db_url(" postgres://u:p@h/db ") == "postgresql+psycopg://u:p@h/db"
    assert normalize_db_url("sqlite:///x.db") == "sqlite:///x.db"


def test_normalize_db_url_encodes_special_characters_in_password():
    from sqlalchemy.engine import make_url
    u = make_url(normalize_db_url("postgresql://postgres.ab:p@ss/w#rd@h.pooler.supabase.com:5432/postgres"))
    assert (u.password, u.host, u.port, u.database) == ("p@ss/w#rd", "h.pooler.supabase.com", 5432, "postgres")


def test_db_check_never_prints_the_password():
    from tri.db.check import check_database
    ok, lines = check_database("postgresql://postgres:S3cr3t!x@db.abc.supabase.co:5432/postgres")
    text = "\n".join(lines)
    assert not ok and "S3cr3t" not in text and "Direct" in text
    ok, lines = check_database("postgresql://postgres.abc:[S3cr3t]@127.0.0.1:1/postgres")
    assert not ok and "corchetes" in "\n".join(lines) and "S3cr3t" not in "\n".join(lines)
