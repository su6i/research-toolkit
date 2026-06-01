"""
DatabaseManager — SQLite persistence with thread-local connection pooling.
Uses check_same_thread=False + threading.local() to avoid "database is locked"
under concurrent async workloads.
"""
import os
import sqlite3
import threading

from src.core.logger import get_logger

_log = get_logger("db_manager")
_local = threading.local()

SCHEMA_VERSION = 2


class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = os.path.expanduser(db_path)
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._init_db()

    # ── Connection pool (one connection per thread) ────────────────────────────

    def _conn(self) -> sqlite3.Connection:
        if not getattr(_local, "conn", None) or _local.db_path != self.db_path:
            _local.conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                isolation_level=None,   # autocommit off; we manage transactions
            )
            _local.conn.row_factory = sqlite3.Row
            _local.db_path = self.db_path
        return _local.conn

    def _execute(self, sql: str, params: tuple = ()):
        conn = self._conn()
        with conn:   # context manager: commit on success, rollback on exception
            return conn.execute(sql, params)

    def _fetchall(self, sql: str, params: tuple = ()):
        return self._execute(sql, params).fetchall()

    def _fetchone(self, sql: str, params: tuple = ()):
        return self._execute(sql, params).fetchone()

    # ── Schema init + migration ────────────────────────────────────────────────

    def _init_db(self):
        conn = self._conn()
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS papers (
                    id           INTEGER PRIMARY KEY,
                    professor    TEXT NOT NULL,
                    title        TEXT NOT NULL,
                    download_link TEXT,
                    summary_en   TEXT,
                    summary_fa   TEXT,
                    summary_fr   TEXT,
                    interests    TEXT,
                    UNIQUE(professor, title)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS professors (
                    id                INTEGER PRIMARY KEY,
                    name              TEXT UNIQUE NOT NULL,
                    interests_summary TEXT,
                    tags              TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            self._migrate(conn)

    def _migrate(self, conn: sqlite3.Connection):
        row = conn.execute("SELECT value FROM schema_meta WHERE key='version'").fetchone()
        current = int(row["value"]) if row else 0

        if current < 1:
            # v1: ensure summary columns exist (legacy compat)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(papers)").fetchall()}
            for col in ("summary_fa", "summary_fr"):
                if col not in cols:
                    conn.execute(f"ALTER TABLE papers ADD COLUMN {col} TEXT")

        if current < SCHEMA_VERSION:
            conn.execute(
                "INSERT OR REPLACE INTO schema_meta VALUES ('version', ?)",
                (str(SCHEMA_VERSION),),
            )
            _log.debug("DB schema migrated to v%d", SCHEMA_VERSION)

    # ── Public API ─────────────────────────────────────────────────────────────

    def add_paper(self, professor: str, title: str, link: str,
                  summary: str = "", language: str = "English"):
        lang_col = {"persian": "summary_fa", "french": "summary_fr"}.get(
            language.lower(), "summary_en"
        )
        self._execute(
            f"""INSERT INTO papers (professor, title, download_link, {lang_col})
                VALUES (?, ?, ?, ?)
                ON CONFLICT(professor, title) DO UPDATE
                SET {lang_col} = excluded.{lang_col},
                    download_link = excluded.download_link""",
            (professor, title, link, summary),
        )

    def get_professor_summary(self):
        return self._fetchall("""
            SELECT professor, COUNT(*), COUNT(summary_en), COUNT(summary_fa), COUNT(summary_fr)
            FROM papers GROUP BY professor
        """)

    def get_papers_by_professor(self, professor_name: str):
        return self._fetchall(
            "SELECT title, download_link FROM papers WHERE professor = ?",
            (professor_name,),
        )

    def paper_exists(self, professor: str, title: str) -> bool:
        return self._fetchone(
            "SELECT 1 FROM papers WHERE professor = ? AND title = ?",
            (professor, title),
        ) is not None
