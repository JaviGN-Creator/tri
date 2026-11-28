from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker

from tri.config import settings
from tri.db.models import Base

_engine = None
_Session = None


def get_engine(url: str | None = None):
    global _engine, _Session
    if _engine is None or url:
        url = url or settings.database_url
        if url.startswith("sqlite:///"):
            Path(url.replace("sqlite:///", "")).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(url, future=True)
        if url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _fk(dbapi_conn, _):
                dbapi_conn.execute("PRAGMA foreign_keys=ON")
        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


# Additive, non-destructive column migrations for databases created by earlier versions.
_ADDED_COLUMNS = {"products": {"canonical_product_id": "INTEGER REFERENCES products(id)"},
                  "retailer_listings": {"source_note": "TEXT"}}


def _migrate(eng) -> None:
    insp = inspect(eng)
    with eng.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            if not insp.has_table(table):
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def init_db(url: str | None = None):
    eng = get_engine(url)
    Base.metadata.create_all(eng)
    _migrate(eng)
    from tri.db.views import create_views
    create_views(eng)
    return eng


def get_session():
    get_engine()
    return _Session()
