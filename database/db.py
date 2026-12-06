"""Thin SQLite helper layer. One short-lived connection per operation (safe under Streamlit reruns)."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime

import config
from database.schema import SCHEMA


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_conn():
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(reset: bool = False) -> None:
    """Create tables. With reset=True every table is dropped first."""
    with get_conn() as conn:
        if reset:
            conn.execute("PRAGMA foreign_keys = OFF")
            tables = [r["name"] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for t in tables:
                conn.execute(f'DROP TABLE IF EXISTS "{t}"')
            conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)


def fetch_all(sql: str, params=()) -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def fetch_one(sql: str, params=()) -> dict | None:
    with get_conn() as conn:
        r = conn.execute(sql, params).fetchone()
        return dict(r) if r else None


def execute(sql: str, params=()) -> int:
    with get_conn() as conn:
        return conn.execute(sql, params).lastrowid


def is_seeded() -> bool:
    try:
        r = fetch_one("SELECT COUNT(*) AS n FROM quality_cases")
        return bool(r and r["n"] > 0)
    except sqlite3.OperationalError:
        return False


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def loads(s, default=None):
    if s in (None, ""):
        return default
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return default
