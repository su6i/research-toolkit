"""
Search-level SQLite cache for DiscoverPipeline results.
Keyed by (keywords, sources, since_year) — papers don't change so TTL is long.

Tiers:
  < FRESH_DAYS   → return instantly, no refresh needed
  < STALE_DAYS   → return instantly + trigger background refresh
  >= STALE_DAYS  → force fresh fetch
"""
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Optional

_DB_PATH = os.path.expanduser(
    os.getenv("RESEARCH_TOOLKIT_CACHE_DIR", "~/.cache/research-toolkit") + "/search_cache.db"
)
FRESH_DAYS  = 7
STALE_DAYS  = 30

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS search_cache (
    query_hash  TEXT PRIMARY KEY,
    keywords    TEXT NOT NULL,
    sources     TEXT NOT NULL,
    since_year  INTEGER NOT NULL,
    result_json TEXT NOT NULL,
    hit_count   INTEGER DEFAULT 0,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
"""


def _db_path() -> str:
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    return _DB_PATH


@contextmanager
def _conn():
    con = sqlite3.connect(_db_path(), check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        con.execute(_CREATE_SQL)
        con.commit()
        yield con
    finally:
        con.close()


def _make_hash(keywords: list[str], sources: list[str], since_year: int) -> str:
    raw = json.dumps({
        "k": sorted(k.lower().strip() for k in keywords),
        "s": sorted(sources),
        "y": since_year,
    }, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def get(keywords: list[str], sources: list[str], since_year: int) -> Optional[dict]:
    """Return cached result dict {ranked, age_days, is_stale} or None if expired."""
    h = _make_hash(keywords, sources, since_year)
    with _conn() as con:
        row = con.execute(
            "SELECT result_json, updated_at FROM search_cache WHERE query_hash=?", (h,)
        ).fetchone()
    if not row:
        return None
    age_days = (time.time() - row["updated_at"]) / 86400
    if age_days >= STALE_DAYS:
        return None  # expired — force fresh
    ranked = json.loads(row["result_json"])
    with _conn() as con:
        con.execute("UPDATE search_cache SET hit_count=hit_count+1 WHERE query_hash=?", (h,))
        con.commit()
    return {"ranked": ranked, "age_days": round(age_days, 1), "is_stale": age_days >= FRESH_DAYS}


def set(
    keywords: list[str],
    sources: list[str],
    since_year: int,
    ranked: list[Any],
) -> None:
    """Store ranked candidates list in SQLite cache."""
    h = _make_hash(keywords, sources, since_year)
    now = time.time()
    with _conn() as con:
        con.execute(
            """INSERT INTO search_cache (query_hash, keywords, sources, since_year,
               result_json, hit_count, created_at, updated_at)
               VALUES (?,?,?,?,?,0,?,?)
               ON CONFLICT(query_hash) DO UPDATE SET
               result_json=excluded.result_json, updated_at=excluded.updated_at""",
            (
                h,
                ",".join(keywords),
                ",".join(sorted(sources)),
                since_year,
                json.dumps(ranked),
                now,
                now,
            ),
        )
        con.commit()


def stats() -> dict:
    """Return cache statistics."""
    with _conn() as con:
        row = con.execute(
            "SELECT COUNT(*) as n, SUM(hit_count) as hits FROM search_cache"
        ).fetchone()
    return {"entries": row["n"] or 0, "total_hits": row["hits"] or 0}
