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

ALL_SOURCES = ["arxiv", "dblp", "semantic_scholar", "openalex", "hal", "crossref", "pubmed"]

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
    ) -> Dict:
        if sources is None or "all" in sources:
            sources = list(ALL_SOURCES)
            if ieee_available():
                sources.append("ieee")
            if springer_available():
                sources.append("springer")

        # Search each keyword independently — authors appearing in multiple keywords
        # get higher paper counts and naturally rank higher (true OR with intersection boost)
        _src_fns = {}
        if "arxiv"            in sources: _src_fns["arxiv"]            = lambda kw: arxiv_search([kw], since_year=since_year, max_results=100, categories=categories)
        if "dblp"             in sources: _src_fns["dblp"]             = lambda kw: dblp_search([kw], since_year=since_year, max_results=100)
        if "semantic_scholar" in sources: _src_fns["semantic_scholar"] = lambda kw: s2_search([kw], since_year=since_year, max_results=100)
        if "openalex"         in sources: _src_fns["openalex"]         = lambda kw: openalex_search([kw], since_year=since_year, max_results=200, lang_filter=lang_filter)
        if "hal"              in sources: _src_fns["hal"]              = lambda kw: hal_search([kw], since_year=since_year, max_results=200, lang_filter=lang_filter)
        if "crossref"         in sources: _src_fns["crossref"]         = lambda kw: crossref_search([kw], since_year=since_year, max_results=200)
        if "pubmed"           in sources: _src_fns["pubmed"]           = lambda kw: pubmed_search([kw], since_year=since_year, max_results=100)
        if "ieee"             in sources and ieee_available():     _src_fns["ieee"]     = lambda kw: ieee_search([kw], since_year=since_year, max_results=100)
        if "springer"         in sources and springer_available(): _src_fns["springer"] = lambda kw: springer_search([kw], since_year=since_year, max_results=100)

        # Build flat task list: (source, keyword) → coroutine
        task_keys = [(src, kw) for src in _src_fns for kw in keywords]
        task_coros = [_src_fns[src](kw) for src, kw in task_keys]

        print(f"   [Pipeline] {len(_src_fns)} sources × {len(keywords)} keywords = {len(task_keys)} parallel tasks")
        results = await asyncio.gather(*task_coros, return_exceptions=True)

        # Merge per-keyword results into per-source paper lists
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

        if candidate_profile:
            print(f"   Scoring top {min(len(candidates), 30)} candidates with LLM...")
            ranked = await rank_by_relevance(candidates, keywords, candidate_profile, ai=self.ai)
        else:
            print("   No profile — sorting by paper count only.")
            ranked = [{**c, "score": 0.0, "why": "No profile provided"} for c in candidates]

        return {
            "keywords": keywords,
            "papers_found": papers_found,
            "authors_found": len(merged),
            "ranked": ranked[:top_n],
        }
