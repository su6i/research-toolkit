"""
SQLite FTS5 paper index — replaces LLM scoring with BM25.

Schema:
  papers          — normalized paper metadata
  papers_fts      — FTS5 virtual table (BM25 built-in)
  author_papers   — author → paper mapping for discover aggregation

Usage:
  index_papers(papers, source)          — store papers after API fetch
  query_authors(keywords, since_year)   — BM25 discover (no LLM)
  score_papers_for_profile(paper_ids, profile) — overlap analysis (no LLM)
  paper_count()                         — index stats
"""
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from typing import Dict, List, Optional, Tuple

_DB_PATH = os.path.expanduser(
    os.getenv("RESEARCH_TOOLKIT_CACHE_DIR", "~/.cache/research-toolkit") + "/papers.db"
)

_DDL = """
CREATE TABLE IF NOT EXISTS papers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title_hash  TEXT UNIQUE,
    title       TEXT NOT NULL,
    abstract    TEXT DEFAULT '',
    year        INTEGER DEFAULT 0,
    url         TEXT DEFAULT '',
    venue       TEXT DEFAULT '',
    source      TEXT DEFAULT '',
    indexed_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS paper_embeddings (
    paper_id  INTEGER PRIMARY KEY,
    embedding BLOB NOT NULL,
    model     TEXT NOT NULL,
    FOREIGN KEY(paper_id) REFERENCES papers(id)
);

CREATE TABLE IF NOT EXISTS author_papers (
    author_key  TEXT NOT NULL,
    author_name TEXT NOT NULL,
    affiliation TEXT DEFAULT '',
    paper_id    INTEGER NOT NULL,
    UNIQUE(author_key, paper_id),
    FOREIGN KEY(paper_id) REFERENCES papers(id)
);

CREATE INDEX IF NOT EXISTS idx_ap_author ON author_papers(author_key);
CREATE INDEX IF NOT EXISTS idx_papers_year ON papers(year);

CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
    title,
    abstract,
    content='papers',
    content_rowid='id',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS papers_ai AFTER INSERT ON papers BEGIN
    INSERT INTO papers_fts(rowid, title, abstract)
    VALUES (new.id, new.title, new.abstract);
END;
CREATE TRIGGER IF NOT EXISTS papers_ad AFTER DELETE ON papers BEGIN
    INSERT INTO papers_fts(papers_fts, rowid, title, abstract)
    VALUES ('delete', old.id, old.title, old.abstract);
END;
CREATE TRIGGER IF NOT EXISTS papers_au AFTER UPDATE ON papers BEGIN
    INSERT INTO papers_fts(papers_fts, rowid, title, abstract)
    VALUES ('delete', old.id, old.title, old.abstract);
    INSERT INTO papers_fts(rowid, title, abstract)
    VALUES (new.id, new.title, new.abstract);
END;
"""


def _db_path() -> str:
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    return _DB_PATH


@contextmanager
def _conn():
    con = sqlite3.connect(_db_path(), check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    try:
        con.executescript(_DDL)
        yield con
    finally:
        con.close()


def _title_hash(title: str) -> str:
    return hashlib.sha1(title.lower().strip().encode()).hexdigest()[:16]


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())


# ── Write ──────────────────────────────────────────────────────────────────────

def index_papers(papers: List[Dict], source: str = "") -> int:
    """
    Insert papers into the index. Returns count of newly inserted papers.
    Authors extracted from papers[].authors list.
    """
    if not papers:
        return 0

    inserted = 0
    now = time.time()

    with _conn() as con:
        for p in papers:
            title = (p.get("title") or "").strip()
            if not title:
                continue
            th = _title_hash(title)

            cur = con.execute(
                "INSERT OR IGNORE INTO papers "
                "(title_hash, title, abstract, year, url, venue, source, indexed_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    th, title,
                    (p.get("abstract") or "")[:1000],
                    int(p.get("year") or 0),
                    p.get("url") or "",
                    p.get("venue") or "",
                    source or p.get("source") or "",
                    now,
                ),
            )
            if cur.lastrowid and cur.rowcount:
                paper_id = cur.lastrowid
                inserted += 1
            else:
                row = con.execute(
                    "SELECT id FROM papers WHERE title_hash=?", (th,)
                ).fetchone()
                if not row:
                    continue
                paper_id = row["id"]

            for author in p.get("authors") or []:
                # Authors can be dicts {"name":..., "affiliation":...} or plain strings
                if isinstance(author, str):
                    name, affil = author.strip(), ""
                else:
                    name = (author.get("name") or "").strip()
                    affil = (author.get("affiliation") or "").strip()
                if not name:
                    continue
                key = _normalize_name(name)
                con.execute(
                    "INSERT OR IGNORE INTO author_papers (author_key, author_name, affiliation, paper_id) "
                    "VALUES (?,?,?,?)",
                    (key, name, affil, paper_id),
                )
        con.commit()

    return inserted


# ── Read: Discover ─────────────────────────────────────────────────────────────

def query_authors(
    keywords: List[str],
    since_year: int = 2020,
    min_papers: int = 2,
    top_n: int = 50,
    lang_filter: Optional[List[str]] = None,
) -> List[Dict]:
    """
    BM25 discover: find authors with papers matching keywords.
    Each keyword searched independently — authors in multiple keyword results rank higher.
    Returns [{name, affiliation, papers_count, bm25_score, paper_titles, sources}]
    """
    with _conn() as con:
        author_scores: Dict[str, Dict] = {}

        for kw in keywords:
            try:
                rows = con.execute(
                    """
                    SELECT p.id, p.title, p.year, p.source,
                           bm25(papers_fts) AS bm25
                    FROM papers_fts
                    JOIN papers p ON p.id = papers_fts.rowid
                    WHERE papers_fts MATCH ?
                      AND p.year >= ?
                    ORDER BY bm25
                    LIMIT 300
                    """,
                    (kw, since_year),
                ).fetchall()
            except sqlite3.OperationalError:
                continue

            for row in rows:
                paper_id = row["id"]
                bm25 = abs(float(row["bm25"]))

                authors = con.execute(
                    "SELECT author_key, author_name, affiliation FROM author_papers WHERE paper_id=?",
                    (paper_id,),
                ).fetchall()

                for a in authors:
                    key = a["author_key"]
                    if key not in author_scores:
                        author_scores[key] = {
                            "name": a["author_name"],
                            "affiliation": a["affiliation"] or "",
                            "papers_count": 0,
                            "bm25_total": 0.0,
                            "paper_titles": [],
                            "sources": set(),
                        }
                    e = author_scores[key]
                    e["papers_count"] += 1
                    e["bm25_total"] += bm25
                    e["paper_titles"].append(row["title"])
                    e["sources"].add(row["source"])
                    if a["affiliation"] and not e["affiliation"]:
                        e["affiliation"] = a["affiliation"]

    # Filter and sort
    candidates = [
        {**v, "sources": list(v["sources"]), "score": round(v["bm25_total"] / max(v["papers_count"], 1), 3)}
        for v in author_scores.values()
        if v["papers_count"] >= min_papers
    ]
    candidates.sort(key=lambda x: (x["papers_count"], x["bm25_total"]), reverse=True)
    return candidates[:top_n]


def _fts_query(text: str) -> str:
    """Convert free text to FTS5-safe OR query."""
    stop = {"the","a","an","of","in","for","and","or","is","to","with","on","at","by"}
    words = [w.strip('",()[]') for w in text.split() if len(w) > 2 and w.lower() not in stop]
    return " OR ".join(f'"{w}"' for w in words[:20]) if words else text


def score_papers_for_profile(
    paper_ids: List[int],
    profile: str,
    top_k: int = 5,
) -> List[int]:
    """
    Return top_k paper IDs most relevant to the profile (BM25).
    Replaces LLM overlap analysis.
    """
    if not paper_ids or not profile:
        return paper_ids[:top_k]

    query = _fts_query(profile)
    placeholders = ",".join("?" * len(paper_ids))

    with _conn() as con:
        try:
            rows = con.execute(
                f"""
                SELECT p.id, bm25(papers_fts) AS bm25
                FROM papers_fts
                JOIN papers p ON p.id = papers_fts.rowid
                WHERE papers_fts MATCH ?
                  AND p.id IN ({placeholders})
                ORDER BY bm25
                LIMIT ?
                """,
                [query] + paper_ids + [top_k],
            ).fetchall()
            if rows:
                return [row["id"] for row in rows]
        except sqlite3.OperationalError:
            pass
    return paper_ids[:top_k]


def get_papers_by_ids(paper_ids: List[int]) -> List[Dict]:
    """Fetch full paper records by ID."""
    if not paper_ids:
        return []
    with _conn() as con:
        placeholders = ",".join("?" * len(paper_ids))
        rows = con.execute(
            f"SELECT * FROM papers WHERE id IN ({placeholders})", paper_ids
        ).fetchall()
        return [dict(r) for r in rows]


def find_author_papers(author_name: str, since_year: int = 2020) -> Tuple[List[int], str]:
    """
    Return (paper_ids, affiliation) for a known author.
    Used in research pipeline to skip API calls if already indexed.
    """
    key = _normalize_name(author_name)
    with _conn() as con:
        rows = con.execute(
            """
            SELECT ap.paper_id, ap.affiliation, p.year
            FROM author_papers ap
            JOIN papers p ON p.id = ap.paper_id
            WHERE ap.author_key = ? AND p.year >= ?
            ORDER BY p.year DESC
            """,
            (key, since_year),
        ).fetchall()
        if not rows:
            return [], ""
        ids = [r["paper_id"] for r in rows]
        affil = next((r["affiliation"] for r in rows if r["affiliation"]), "")
        return ids, affil


def embed_unindexed_papers(batch_size: int = 128) -> int:
    """
    Generate and store embeddings for papers that don't have one yet.
    Call after index_papers() to keep embeddings up to date.
    Returns count of newly embedded papers.
    """
    from src.core.embedder import embed, to_bytes, MODEL_NAME

    with _conn() as con:
        rows = con.execute(
            """SELECT p.id, p.title, p.abstract FROM papers p
               LEFT JOIN paper_embeddings pe ON pe.paper_id = p.id
               WHERE pe.paper_id IS NULL LIMIT 500"""
        ).fetchall()

    if not rows:
        return 0

    ids   = [r["id"] for r in rows]
    texts = [f"{r['title']}. {r['abstract']}" for r in rows]
    vecs  = embed(texts, batch_size=batch_size)

    with _conn() as con:
        for pid, vec in zip(ids, vecs):
            con.execute(
                "INSERT OR REPLACE INTO paper_embeddings (paper_id, embedding, model) VALUES (?,?,?)",
                (pid, to_bytes(vec), MODEL_NAME),
            )
        con.commit()

    return len(ids)


def query_authors_semantic(
    profile: str,
    keywords: List[str],
    since_year: int = 2020,
    min_papers: int = 2,
    top_n: int = 50,
) -> List[Dict]:
    """
    Semantic discover: find authors whose papers are most similar to profile.
    Each keyword's papers are retrieved via BM25 first, then re-ranked by
    cosine similarity to the profile embedding.
    """
    from src.core.embedder import embed_one, from_bytes, cosine_similarity

    query_text = f"{profile} {' '.join(keywords)}".strip() or " ".join(keywords)
    query_vec = embed_one(query_text)

    with _conn() as con:
        # Get candidate papers via BM25 (fast pre-filter)
        candidate_ids: List[int] = []
        for kw in keywords:
            try:
                rows = con.execute(
                    """SELECT p.id FROM papers_fts
                       JOIN papers p ON p.id = papers_fts.rowid
                       WHERE papers_fts MATCH ? AND p.year >= ?
                       LIMIT 500""",
                    (kw, since_year),
                ).fetchall()
                candidate_ids.extend(r["id"] for r in rows)
            except sqlite3.OperationalError:
                pass

        if not candidate_ids:
            return []

        # Fetch embeddings for candidates
        placeholders = ",".join("?" * len(candidate_ids))
        emb_rows = con.execute(
            f"""SELECT pe.paper_id, pe.embedding
                FROM paper_embeddings pe
                WHERE pe.paper_id IN ({placeholders})""",
            candidate_ids,
        ).fetchall()

        if not emb_rows:
            return []

        # Compute cosine similarity for each paper
        paper_scores: Dict[int, float] = {}
        for row in emb_rows:
            vec = from_bytes(row["embedding"])
            paper_scores[row["paper_id"]] = cosine_similarity(query_vec, vec)

        # Aggregate scores per author
        author_data: Dict[str, Dict] = {}
        for pid, sim in paper_scores.items():
            authors = con.execute(
                "SELECT author_key, author_name, affiliation FROM author_papers WHERE paper_id=?",
                (pid,),
            ).fetchall()
            title_row = con.execute("SELECT title, year, source FROM papers WHERE id=?", (pid,)).fetchone()
            for a in authors:
                key = a["author_key"]
                if key not in author_data:
                    author_data[key] = {
                        "name": a["author_name"],
                        "affiliation": a["affiliation"] or "",
                        "papers_count": 0,
                        "score_total": 0.0,
                        "paper_titles": [],
                        "sources": set(),
                    }
                e = author_data[key]
                e["papers_count"] += 1
                e["score_total"] += sim
                if title_row:
                    e["paper_titles"].append(title_row["title"])
                    e["sources"].add(title_row["source"] or "")
                if a["affiliation"] and not e["affiliation"]:
                    e["affiliation"] = a["affiliation"]

    candidates = [
        {
            **v,
            "sources": list(v["sources"]),
            "score": round(v["score_total"] / max(v["papers_count"], 1), 4),
            "why": f"Semantic similarity {v['score_total']/max(v['papers_count'],1):.2f}",
            "bm25_total": 0.0,
        }
        for v in author_data.values()
        if v["papers_count"] >= min_papers
    ]
    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:top_n]


def score_papers_semantic(paper_ids: List[int], profile: str, top_k: int = 5) -> List[int]:
    """
    Return top_k paper IDs most semantically similar to profile.
    Used in research pipeline as alternative to BM25 paper selection.
    """
    if not paper_ids or not profile:
        return paper_ids[:top_k]

    from src.core.embedder import embed_one, from_bytes, cosine_similarity
    query_vec = embed_one(profile)

    with _conn() as con:
        placeholders = ",".join("?" * len(paper_ids))
        rows = con.execute(
            f"SELECT paper_id, embedding FROM paper_embeddings WHERE paper_id IN ({placeholders})",
            paper_ids,
        ).fetchall()

    if not rows:
        return paper_ids[:top_k]

    scored = [(r["paper_id"], cosine_similarity(query_vec, from_bytes(r["embedding"]))) for r in rows]
    scored.sort(key=lambda x: x[1], reverse=True)
    return [pid for pid, _ in scored[:top_k]]


def paper_count() -> Dict:
    """Index statistics."""
    with _conn() as con:
        p = con.execute("SELECT COUNT(*) as n FROM papers").fetchone()["n"]
        a = con.execute("SELECT COUNT(DISTINCT author_key) as n FROM author_papers").fetchone()["n"]
    return {"papers": p, "authors": a}
