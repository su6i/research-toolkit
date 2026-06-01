"""
Discover Pipeline — finds potential PhD supervisors by topic keywords.

Sources (all run in parallel per keyword batch):
  arxiv, dblp, semantic_scholar, openalex, hal, crossref, pubmed
  + ieee / springer when API keys are configured

Flow:
  1. Search all selected sources in parallel (asyncio.gather)
  2. Aggregate + merge authors across sources
  3. Filter by min-paper threshold
  4. LLM batch-scores top candidates against candidate profile
  5. Returns ranked list of potential supervisors
"""
import asyncio
from typing import Dict, List, Optional

from src.modules.professor_scout.discovery.arxiv_author_finder import (
    search_by_keywords_async as arxiv_search,
    aggregate_authors as arxiv_aggregate,
)
from src.modules.professor_scout.discovery.dblp_author_finder import (
    search_by_keywords_async as dblp_search,
    aggregate_authors as dblp_aggregate,
)
from src.modules.professor_scout.discovery.semantic_scholar_author_finder import (
    search_by_keywords_async as s2_search,
    aggregate_authors as s2_aggregate,
)
from src.modules.professor_scout.discovery.openalex_author_finder import (
    search_by_keywords_async as openalex_search,
    aggregate_authors as openalex_aggregate,
)
from src.modules.professor_scout.discovery.hal_author_finder import (
    search_by_keywords_async as hal_search,
    aggregate_authors as hal_aggregate,
)
from src.modules.professor_scout.discovery.crossref_author_finder import (
    search_by_keywords_async as crossref_search,
    aggregate_authors as crossref_aggregate,
)
from src.modules.professor_scout.discovery.pubmed_author_finder import (
    search_by_keywords_async as pubmed_search,
    aggregate_authors as pubmed_aggregate,
)
from src.modules.professor_scout.discovery.ieee_author_finder import (
    search_by_keywords_async as ieee_search,
    aggregate_authors as ieee_aggregate,
    is_available as ieee_available,
)
from src.modules.professor_scout.discovery.springer_author_finder import (
    search_by_keywords_async as springer_search,
    aggregate_authors as springer_aggregate,
    is_available as springer_available,
)
from src.modules.professor_scout.discovery.profile_builder import (
    merge_author_maps,
    filter_authors,
    rank_by_relevance,
)
from src.core.ai_handler import AIHandler
from src.core import paper_index

ALL_SOURCES = ["arxiv", "dblp", "semantic_scholar", "openalex", "hal", "crossref", "pubmed"]


def _bm25_rank(candidates: List[Dict], profile: str, keywords: List[str]) -> List[Dict]:
    """
    Score candidates using BM25 from local paper index.
    Falls back to paper_count sort if profile is empty.
    """
    if not profile:
        for c in candidates:
            c.setdefault("score", 0.0)
            c.setdefault("why", "Sorted by paper count")
        return sorted(candidates, key=lambda x: x.get("papers_count", 0), reverse=True)

    scored = []
    for c in candidates:
        paper_ids, _ = paper_index.find_author_papers(c.get("name", ""))
        if paper_ids:
            top_ids = paper_index.score_papers_for_profile(paper_ids, profile, top_k=5)
            papers = paper_index.get_papers_by_ids(top_ids)
            # BM25 score = ratio of profile-matching papers vs total
            bm25_score = len(top_ids) / max(len(paper_ids), 1)
            # Boost by paper count (normalized)
            combined = round(bm25_score * 0.6 + min(c.get("papers_count", 1) / 10, 0.4), 3)
            why = f"{len(top_ids)} papers match profile out of {len(paper_ids)}"
        else:
            combined = 0.0
            why = "Not yet in local index"
        scored.append({**c, "score": combined, "why": why})

    return sorted(scored, key=lambda x: (x["score"], x.get("papers_count", 0)), reverse=True)


def _semantic_rank(candidates: List[Dict], profile: str) -> List[Dict]:
    """Re-rank candidates by semantic similarity of their papers to the profile."""
    from src.core.embedder import embed_one
    from src.core import paper_index as _pi

    query_vec = embed_one(profile)
    scored = []
    for c in candidates:
        ids, _ = _pi.find_author_papers(c.get("name", ""))
        if ids:
            top_ids = _pi.score_papers_semantic(ids, profile, top_k=5)
            papers = _pi.get_papers_by_ids(top_ids)
            # Average embedding similarity as score
            from src.core.embedder import from_bytes, cosine_similarity
            import sqlite3, os
            score = 0.0
            with _pi._conn() as con:
                ph = ",".join("?" * len(top_ids))
                rows = con.execute(
                    f"SELECT embedding FROM paper_embeddings WHERE paper_id IN ({ph})", top_ids
                ).fetchall()
                if rows:
                    score = sum(cosine_similarity(query_vec, from_bytes(r["embedding"])) for r in rows) / len(rows)
            why = f"Semantic similarity {score:.3f} across {len(top_ids)} papers"
        else:
            score = 0.0
            why = "Not in embedding index yet"
        scored.append({**c, "score": round(score, 4), "why": why})
    return sorted(scored, key=lambda x: x["score"], reverse=True)


async def _refresh_index(keywords, sources, since_year, lang_filter):
    """Background task: fetch fresh papers and add to index (silent)."""
    try:
        pipeline = DiscoverPipeline()
        # Force API calls by passing empty index check — call internal fetch
        await pipeline._fetch_and_index(keywords, sources, since_year, lang_filter)
    except Exception:
        pass

# ISO 639-1 codes → human label (for display)
LANG_LABELS = {"en": "English", "fr": "French", "de": "German", "es": "Spanish"}


def _is_latin_title(title: str) -> bool:
    """Return True if the title is predominantly Latin-script (en/fr/de/es/...)."""
    alpha = [c for c in title if c.isalpha()]
    if not alpha:
        return True
    latin = sum(1 for c in alpha if ord(c) < 0x500)
    return latin / len(alpha) >= 0.8


def _filter_papers_by_lang(papers: list, lang_codes: Optional[List[str]]) -> list:
    """Post-filter paper list by Latin script when specific languages requested."""
    if not lang_codes:
        return papers
    return [p for p in papers if _is_latin_title(p.get("title", ""))]


class DiscoverPipeline:
    def __init__(self, ai: AIHandler = None):
        self.ai = ai or AIHandler()

    async def _fetch_and_index(self, keywords, sources, since_year, lang_filter):
        """Fetch from all APIs and index results — used for cold start and refresh."""
        _src_fns = self._build_source_fns(sources, since_year, lang_filter)
        task_keys = [(src, kw) for src in _src_fns for kw in keywords]
        task_coros = [_src_fns[src](kw) for src, kw in task_keys]
        results = await asyncio.gather(*task_coros, return_exceptions=True)

        papers_by_source: Dict[str, list] = {src: [] for src in _src_fns}
        for (src, kw), result in zip(task_keys, results):
            if not isinstance(result, Exception):
                raw = result or []
                if lang_filter and src not in ("openalex", "hal"):
                    raw = _filter_papers_by_lang(raw, lang_filter)
                papers_by_source[src].extend(raw)

        for src, papers in papers_by_source.items():
            if papers:
                paper_index.index_papers(papers, source=src)

        return papers_by_source

    def _build_source_fns(self, sources, since_year, lang_filter):
        fns = {}
        if "arxiv"            in sources: fns["arxiv"]            = lambda kw: arxiv_search([kw], since_year=since_year, max_results=100)
        if "dblp"             in sources: fns["dblp"]             = lambda kw: dblp_search([kw], since_year=since_year, max_results=100)
        if "semantic_scholar" in sources: fns["semantic_scholar"] = lambda kw: s2_search([kw], since_year=since_year, max_results=100)
        if "openalex"         in sources: fns["openalex"]         = lambda kw: openalex_search([kw], since_year=since_year, max_results=200, lang_filter=lang_filter)
        if "hal"              in sources: fns["hal"]              = lambda kw: hal_search([kw], since_year=since_year, max_results=200, lang_filter=lang_filter)
        if "crossref"         in sources: fns["crossref"]         = lambda kw: crossref_search([kw], since_year=since_year, max_results=200)
        if "pubmed"           in sources: fns["pubmed"]           = lambda kw: pubmed_search([kw], since_year=since_year, max_results=100)
        if "ieee"             in sources and ieee_available():     fns["ieee"]     = lambda kw: ieee_search([kw], since_year=since_year, max_results=100)
        if "springer"         in sources and springer_available(): fns["springer"] = lambda kw: springer_search([kw], since_year=since_year, max_results=100)
        return fns

    async def run(
        self,
        keywords: List[str],
        sources: List[str] = None,
        since_year: int = 2022,
        min_papers: int = 2,
        top_n: int = 10,
        candidate_profile: str = "",
        categories: Optional[List[str]] = None,
        lang_filter: Optional[List[str]] = None,
        ranking_mode: str = "bm25",   # "bm25" | "semantic" | "llm"
    ) -> Dict:
        if sources is None or "all" in sources:
            sources = list(ALL_SOURCES)
            if ieee_available():
                sources.append("ieee")
            if springer_available():
                sources.append("springer")

        # ── Step 0: Query local index first (zero API, zero LLM) ────────────────
        index_stats = paper_index.paper_count()
        print(f"   [Index] {index_stats['papers']} papers / {index_stats['authors']} authors — mode={ranking_mode}")

        if index_stats["papers"] > 0:
            if ranking_mode == "semantic" and paper_index.embed_unindexed_papers() >= 0:
                indexed_candidates = paper_index.query_authors_semantic(
                    candidate_profile, keywords, since_year=since_year,
                    min_papers=min_papers, top_n=top_n * 3,
                )
                rank_label = "semantic"
            else:
                indexed_candidates = paper_index.query_authors(
                    keywords, since_year=since_year, min_papers=min_papers,
                    top_n=top_n * 3, lang_filter=lang_filter,
                )
                rank_label = "bm25"

            if indexed_candidates:
                print(f"   [Index] {len(indexed_candidates)} candidates ({rank_label}) — skipping API calls")
                if ranking_mode == "llm" and candidate_profile:
                    print(f"   [LLM] Scoring with LLM...")
                    ranked = await rank_by_relevance(indexed_candidates, keywords, candidate_profile, ai=self.ai)
                elif ranking_mode == "semantic":
                    ranked = indexed_candidates  # already scored by cosine
                else:
                    ranked = _bm25_rank(indexed_candidates, candidate_profile, keywords)
                asyncio.ensure_future(_refresh_index(keywords, sources, since_year, lang_filter))
                return {
                    "keywords": keywords,
                    "papers_found": {"index": index_stats["papers"]},
                    "authors_found": len(indexed_candidates),
                    "ranked": ranked[:top_n],
                    "from_index": True,
                    "ranking_mode": ranking_mode,
                }

        # ── Step 1: API calls (index empty or cold start) ────────────────────────
        _src_fns = self._build_source_fns(sources, since_year, lang_filter)
        task_keys = [(src, kw) for src in _src_fns for kw in keywords]
        task_coros = [_src_fns[src](kw) for src, kw in task_keys]

        print(f"   [Pipeline] {len(_src_fns)} sources × {len(keywords)} keywords = {len(task_keys)} parallel tasks")
        results = await asyncio.gather(*task_coros, return_exceptions=True)

        papers_by_source: Dict[str, list] = {src: [] for src in _src_fns}
        for (src, kw), result in zip(task_keys, results):
            if isinstance(result, Exception):
                print(f"   [{src.upper()} / {kw}] ERROR: {result}")
            else:
                raw = result or []
                if lang_filter and src not in ("openalex", "hal"):
                    raw = _filter_papers_by_lang(raw, lang_filter)
                papers_by_source[src].extend(raw)

        for src, papers in papers_by_source.items():
            print(f"   [{src.upper():18}] {len(papers)} papers")

        # ── Index all fetched papers for future queries ──────────────────────────
        for src, papers in papers_by_source.items():
            if papers:
                n = paper_index.index_papers(papers, source=src)
                if n:
                    print(f"   [Index] +{n} new papers from {src}")

        # Aggregate each source's papers into author maps
        aggregators = {
            "arxiv":            arxiv_aggregate,
            "dblp":             dblp_aggregate,
            "semantic_scholar": s2_aggregate,
            "openalex":         openalex_aggregate,
            "hal":              hal_aggregate,
            "crossref":         crossref_aggregate,
            "pubmed":           pubmed_aggregate,
            "ieee":             ieee_aggregate,
            "springer":         springer_aggregate,
        }
        author_maps = []
        for src, papers in papers_by_source.items():
            if papers:
                author_maps.append(aggregators[src](papers))

        merged = merge_author_maps(*author_maps) if author_maps else {}
        candidates = filter_authors(merged, min_papers=min_papers, top_n=30)

        print(f"\n   Merged: {len(merged)} unique authors — {len(candidates)} pass min_papers={min_papers}")

        papers_found = {src: len(p) for src, p in papers_by_source.items()}

        if not candidates:
            return {
                "keywords": keywords,
                "papers_found": papers_found,
                "authors_found": len(merged),
                "ranked": [],
                "note": "No candidates passed the min_papers filter. Try --min-papers 1.",
            }

        # Embed newly indexed papers in background
        asyncio.ensure_future(asyncio.get_event_loop().run_in_executor(
            None, paper_index.embed_unindexed_papers
        ))

        if ranking_mode == "llm" and candidate_profile:
            print(f"   [LLM] Scoring with LLM...")
            ranked = await rank_by_relevance(candidates, keywords, candidate_profile, ai=self.ai)
        elif ranking_mode == "semantic" and candidate_profile:
            print(f"   [Semantic] Re-ranking with embeddings...")
            ranked = _semantic_rank(candidates, candidate_profile)
        else:
            print(f"   [BM25] Ranking by paper count + BM25...")
            ranked = _bm25_rank(candidates, candidate_profile, keywords)

        return {
            "keywords": keywords,
            "papers_found": papers_found,
            "authors_found": len(merged),
            "ranked": ranked[:top_n],
            "from_index": False,
            "ranking_mode": ranking_mode,
        }
