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


# Columns widened to TEXT (PostgreSQL enforces VARCHAR lengths; SQLite does not). Widening keeps all data.
_WIDENED_TO_TEXT = {"retailer_listings": ["retailer_product_id"]}


def _migrate(eng) -> None:
    with eng.begin() as conn:
        insp = inspect(conn)  # same connection as the ALTERs, so it never waits on their locks
        if eng.dialect.name == "postgresql":
            for table, cols in _WIDENED_TO_TEXT.items():
                if insp.has_table(table):
                    types = {c["name"]: str(c["type"]).upper() for c in insp.get_columns(table)}
                    for name in cols:
                        if types.get(name, "TEXT").startswith("VARCHAR"):
                            conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {name} TYPE TEXT"))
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
    _apply_supabase_access(eng)
    return eng


def _apply_supabase_access(eng) -> None:
    """On Supabase (PostgreSQL with the `authenticated` role), apply supabase/web_access.sql: read-only for
    signed-in users, nothing for the anonymous key. Runs on every init-db so new tables are never exposed."""
    if eng.dialect.name != "postgresql":
        return
    with eng.connect() as conn:
        if not conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'")).first():
            return
    from tri.config import ROOT
    from tri.db.copy import apply_sql_file
    apply_sql_file(eng, ROOT / "supabase" / "web_access.sql")


def get_session():
    get_engine()
    return _Session()
