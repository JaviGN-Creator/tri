"""Explain, without revealing any secret, why TRI_DATABASE_URL cannot connect.

Output is meant for GitHub Actions in a PUBLIC repository: it never prints the password, and replaces the
user name and host with their shape ("Supabase session pooler", "direct connection", ...).
"""
from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.engine import make_url


def _sanitize(msg: str, secrets: list[str]) -> str:
    for s in sorted((s for s in secrets if s), key=len, reverse=True):
        msg = msg.replace(s, "***")
    msg = re.sub(r"://[^\s@]*@", "://***@", msg)
    return msg.strip().splitlines()[0][:300] if msg.strip() else ""


def check_database(raw_url: str) -> tuple[bool, list[str]]:
    """Returns (ok, lines in Spanish). Lines starting with 'ERROR:' are problems."""
    from tri.config import normalize_db_url
    from tri.db.session import get_engine

    lines: list[str] = []
    try:
        url = make_url(normalize_db_url(raw_url))
    except Exception:
        return False, ["ERROR: TRI_DATABASE_URL no tiene forma de cadena de conexión (postgresql://usuario:contraseña@host:puerto/postgres)."]
    pw, user, host, port = url.password or "", url.username or "", url.host or "", url.port
    secrets = [pw, raw_url, normalize_db_url(raw_url)]

    if not pw:
        lines.append("ERROR: la cadena no lleva contraseña.")
    if pw.startswith("[") and pw.endswith("]"):
        lines.append("ERROR: la contraseña está entre corchetes [ ]. Hay que quitar también los corchetes de [YOUR-PASSWORD].")
    if "pooler.supabase.com" in host:
        kind = "Supabase session pooler" if port == 5432 else f"Supabase pooler en el puerto {port}"
        if port == 6543:
            lines.append("AVISO: es el 'Transaction pooler' (puerto 6543). Usa el 'Session pooler' (puerto 5432).")
        if user == "postgres":
            lines.append("ERROR: con el pooler el usuario debe ser postgres.<id-del-proyecto>, no solo postgres. Copia la cadena tal cual de Connect → Session pooler.")
    elif host.startswith("db.") and host.endswith(".supabase.co"):
        kind = "conexión directa (db.….supabase.co)"
        lines.append("ERROR: es la conexión 'Direct', que solo funciona por IPv6 y GitHub Actions no la alcanza. Usa Connect → 'Session pooler'.")
    else:
        kind = "otro servidor PostgreSQL"
    lines.insert(0, f"Tipo de conexión: {kind}; base de datos: {url.database}; contraseña: {len(pw)} caracteres.")

    try:
        with get_engine(normalize_db_url(raw_url)).connect() as c:
            c.execute(text("SELECT 1"))
        lines.append("Conexión correcta.")
        return not any(l.startswith("ERROR") for l in lines), lines
    except Exception as exc:  # noqa: BLE001 - report any driver error, sanitized
        msg = _sanitize(str(getattr(exc, "orig", exc)), secrets)
        low = msg.lower()
        if "password authentication failed" in low or "wrong password" in low:
            hint = "La contraseña no es correcta. Puedes cambiarla en Supabase → Project Settings → Database → Reset database password, y actualizar el secreto."
        elif "tenant or user not found" in low:
            hint = "El usuario o el id del proyecto no coinciden. Copia de nuevo la cadena de Connect → Session pooler."
        elif "could not translate host name" in low or "name or service not known" in low:
            hint = "No se encuentra el servidor: revisa que la cadena esté completa, sin espacios ni saltos de línea."
        elif "network is unreachable" in low or "timeout" in low or "timed out" in low:
            hint = "No se llega al servidor. Si es la conexión 'Direct', cambia a 'Session pooler'."
        else:
            hint = "Revisa la cadena de conexión."
        lines.append(f"ERROR: no se pudo conectar ({type(getattr(exc, 'orig', exc)).__name__}: {msg}). {hint}")
        return False, lines
