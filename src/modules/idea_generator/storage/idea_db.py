import sqlite3
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from src.modules.idea_generator.connectors.base import SourceItem


class IdeaDatabase:
    """
    SQLite database for storing scraped items from all sources.
    Supports rich querying: filter by source, sort by views/likes/stars,
    search by keyword, filter by date range, etc.
    """

    def __init__(self, db_path: str = "data/ideas.sqlite"):
        self.db_path = db_path
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS source_items (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    source          TEXT NOT NULL,
                    source_id       TEXT NOT NULL,
                    title           TEXT,
                    description     TEXT,
                    url             TEXT,
                    author          TEXT,
                    tags            TEXT DEFAULT '[]',
                    thumbnail_url   TEXT DEFAULT '',

                    views           INTEGER DEFAULT 0,
                    likes           INTEGER DEFAULT 0,
                    comments        INTEGER DEFAULT 0,
                    stars           INTEGER DEFAULT 0,
                    forks           INTEGER DEFAULT 0,
                    citations       INTEGER DEFAULT 0,

                    full_text       TEXT DEFAULT '',
                    language        TEXT DEFAULT 'en',
                    search_query    TEXT DEFAULT '',

                    published_at    TEXT,
                    scraped_at      TEXT,

                    raw_data        TEXT DEFAULT '{}',

                    UNIQUE(source, source_id)
                );

                CREATE INDEX IF NOT EXISTS idx_source          ON source_items(source);
                CREATE INDEX IF NOT EXISTS idx_views           ON source_items(views DESC);
                CREATE INDEX IF NOT EXISTS idx_likes           ON source_items(likes DESC);
                CREATE INDEX IF NOT EXISTS idx_stars           ON source_items(stars DESC);
                CREATE INDEX IF NOT EXISTS idx_citations       ON source_items(citations DESC);
                CREATE INDEX IF NOT EXISTS idx_published       ON source_items(published_at DESC);
                CREATE INDEX IF NOT EXISTS idx_search_query    ON source_items(search_query);
            """)

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def upsert(self, item: SourceItem) -> int:
        """Insert or update a SourceItem. Returns the row id."""
        with self._conn() as conn:
            cur = conn.execute("""
                INSERT INTO source_items
                    (source, source_id, title, description, url, author, tags,
                     thumbnail_url, views, likes, comments, stars, forks,
                     citations, full_text, language, search_query,
                     published_at, scraped_at, raw_data)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source, source_id) DO UPDATE SET
                    title         = excluded.title,
                    description   = excluded.description,
                    views         = excluded.views,
                    likes         = excluded.likes,
                    comments      = excluded.comments,
                    stars         = excluded.stars,
                    forks         = excluded.forks,
                    citations     = excluded.citations,
                    full_text     = excluded.full_text,
                    tags          = excluded.tags,
                    scraped_at    = excluded.scraped_at,
                    raw_data      = excluded.raw_data
            """, (
                item.source,
                item.source_id,
                item.title,
                item.description,
                item.url,
                item.author,
                json.dumps(item.tags, ensure_ascii=False),
                item.thumbnail_url,
                item.views,
                item.likes,
                item.comments,
                item.stars,
                item.forks,
                item.citations,
                item.full_text,
                item.language,
                item.search_query,
                item.published_at.isoformat() if item.published_at else None,
                item.scraped_at.isoformat(),
                json.dumps(item.raw_data, ensure_ascii=False, default=str),
            ))
            return cur.lastrowid

    def upsert_many(self, items: List[SourceItem]) -> int:
        """Bulk upsert. Returns number of items saved."""
        for item in items:
            self.upsert(item)
        return len(items)

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["tags"] = json.loads(d.get("tags") or "[]")
        d["raw_data"] = json.loads(d.get("raw_data") or "{}")
        return d

    def query(
        self,
        source: Optional[str] = None,
        search: Optional[str] = None,
        search_query: Optional[str] = None,
        order_by: str = "views",          # views | likes | stars | citations | published_at | scraped_at
        limit: int = 20,
        offset: int = 0,
        after: Optional[str] = None,      # ISO date string, filters published_at
        before: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Flexible query interface.

        Examples:
            # Top 10 YouTube videos about AI sorted by views
            db.query(source="youtube", search="AI", order_by="views", limit=10)

            # Top GitHub repos about LLMs sorted by stars
            db.query(source="github", search="LLM", order_by="stars", limit=10)

            # All items about seawater farming sorted by likes
            db.query(search="seawater farming", order_by="likes")
        """
        allowed_orders = {"views", "likes", "stars", "citations", "comments",
                          "forks", "published_at", "scraped_at"}
        if order_by not in allowed_orders:
            order_by = "views"

        conditions = []
        params: List[Any] = []

        if source:
            conditions.append("source = ?")
            params.append(source)

        if search:
            conditions.append("(title LIKE ? OR description LIKE ? OR tags LIKE ? OR full_text LIKE ?)")
            term = f"%{search}%"
            params.extend([term, term, term, term])

        if search_query:
            conditions.append("search_query = ?")
            params.append(search_query)

        if after:
            conditions.append("published_at >= ?")
            params.append(after)

        if before:
            conditions.append("published_at <= ?")
            params.append(before)

        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        sql = f"""
            SELECT * FROM source_items
            {where}
            ORDER BY {order_by} DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def top(self, source: str, metric: str = "views", limit: int = 10) -> List[Dict[str, Any]]:
        """Shorthand: top N items from a source by a metric."""
        return self.query(source=source, order_by=metric, limit=limit)

    def stats(self) -> List[Dict[str, Any]]:
        """Per-source counts."""
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT source,
                       COUNT(*)            AS total,
                       MAX(scraped_at)     AS last_scraped
                FROM source_items
                GROUP BY source
                ORDER BY total DESC
            """).fetchall()
        return [dict(r) for r in rows]

    def count(self, source: Optional[str] = None) -> int:
        sql = "SELECT COUNT(*) FROM source_items"
        params = []
        if source:
            sql += " WHERE source = ?"
            params.append(source)
        with self._conn() as conn:
            return conn.execute(sql, params).fetchone()[0]
