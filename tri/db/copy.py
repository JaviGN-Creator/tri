"""Copy the TRI database from one engine to another (e.g. the SQLite snapshot data/tri.db -> Supabase).

Additive and resumable: a row is inserted only when its primary key is not yet in the target, so running it
again (or after the scheduled jobs have already written to the target) never overwrites or deletes data.
Tables are copied parent-first so foreign keys hold. On PostgreSQL the id sequences are moved past the
copied ids, so later inserts by the scrapers do not collide.
"""
from __future__ import annotations

import logging

from sqlalchemy import bindparam, create_engine, inspect, select, text

from tri.config import normalize_db_url
from tri.db.models import Base

log = logging.getLogger(__name__)

BATCH = 500


def copy_database(source_url: str, target_engine) -> dict[str, dict[str, int]]:
    src = create_engine(normalize_db_url(source_url), future=True)
    src_tables = set(inspect(src).get_table_names())
    pg = target_engine.dialect.name == "postgresql"
    stats: dict[str, dict[str, int]] = {}
    for table in Base.metadata.sorted_tables:
        if table.name not in src_tables:
            stats[table.name] = {"source": 0, "inserted": 0, "already_there": 0}
            continue
        src_cols = {c["name"] for c in inspect(src).get_columns(table.name)}
        cols = [c for c in table.columns if c.name in src_cols]
        pk = [c.name for c in table.primary_key.columns]
        with src.connect() as sconn:
            rows = [dict(r._mapping) for r in sconn.execute(select(*cols))]
        with target_engine.begin() as tconn:
            existing = {tuple(r) for r in tconn.execute(select(*[table.c[k] for k in pk]))}
            new = [r for r in rows if tuple(r[k] for k in pk) not in existing]
            # Columns pointing at the same table (e.g. products.canonical_product_id): insert as NULL first,
            # then set them once every row exists.
            self_refs = [fk.parent.name for fk in table.foreign_keys
                         if fk.column.table is table and fk.parent.name in src_cols]
            for i in range(0, len(new), BATCH):
                tconn.execute(table.insert(), [{**r, **{c: None for c in self_refs}} for r in new[i:i + BATCH]])
            for col in self_refs:
                upd = [r for r in new if r[col] is not None]
                if upd:
                    stmt = table.update().where(table.c[pk[0]] == bindparam("_pk")).values({col: bindparam("_v")})
                    tconn.execute(stmt, [{"_pk": r[pk[0]], "_v": r[col]} for r in upd])
            if pg and len(pk) == 1 and table.c[pk[0]].autoincrement in (True, "auto") \
                    and str(table.c[pk[0]].type).upper().startswith(("INTEGER", "BIGINT")):
                tconn.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('{table.name}', '{pk[0]}'), "
                    f"GREATEST(COALESCE((SELECT MAX({pk[0]}) FROM {table.name}), 0), 1))"))
        stats[table.name] = {"source": len(rows), "inserted": len(new), "already_there": len(rows) - len(new)}
        log.info("copy %s: %s", table.name, stats[table.name])
    return stats


def apply_sql_file(engine, path) -> None:
    """Run a plain SQL script (no parameters), e.g. supabase/web_access.sql."""
    sql = open(path, encoding="utf-8").read()
    raw = engine.raw_connection()  # driver-level: no placeholder parsing, so format('%I') stays as written
    try:
        cur = raw.cursor()
        if engine.dialect.name == "sqlite":
            cur.executescript(sql)
        else:
            cur.execute(sql)
        raw.commit()
    finally:
        raw.close()
