"""
Discover Pipeline — finds potential PhD supervisors by topic keywords.

Flow:
  1. Search ArXiv + DBLP for papers matching keywords
  2. Extract and aggregate authors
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
from src.modules.professor_scout.discovery.profile_builder import (
    merge_author_maps,
    filter_authors,
    rank_by_relevance,
)
from src.core.ai_handler import AIHandler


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
    ) -> Dict:
        """
        Full discover pipeline. Returns:
          {
            "keywords": [...],
            "papers_found": {"arxiv": N, "dblp": N},
            "authors_found": N,
            "ranked": [{name, affiliation, score, why, papers_count, paper_titles}]
          }
        """
        sources = sources or ["arxiv", "dblp"]
        arxiv_papers, dblp_papers, s2_papers, openalex_papers = [], [], [], []
        arxiv_authors, dblp_authors, s2_authors, openalex_authors = {}, {}, {}, {}

        if "arxiv" in sources:
            print(f"   [ArXiv] Searching: {' '.join(keywords)} (since {since_year})...")
            arxiv_papers = await arxiv_search(
                keywords, since_year=since_year, max_results=100, categories=categories,
            )
            arxiv_authors = arxiv_aggregate(arxiv_papers)
            print(f"   [ArXiv] {len(arxiv_papers)} papers → {len(arxiv_authors)} unique authors")

        if "dblp" in sources:
            print(f"   [DBLP]  Searching: {' '.join(keywords)} (since {since_year})...")
            dblp_papers = await dblp_search(keywords, since_year=since_year, max_results=100)
            dblp_authors = dblp_aggregate(dblp_papers)
            print(f"   [DBLP]  {len(dblp_papers)} papers → {len(dblp_authors)} unique authors")

        if "semantic_scholar" in sources:
            print(f"   [S2]    Searching: {' '.join(keywords)} (since {since_year})...")
            s2_papers = await s2_search(keywords, since_year=since_year, max_results=100)
            s2_authors = s2_aggregate(s2_papers)
            print(f"   [S2]    {len(s2_papers)} papers → {len(s2_authors)} unique authors")

        if "openalex" in sources:
            print(f"   [OA]    Searching: {' '.join(keywords)} (since {since_year})...")
            openalex_papers = await openalex_search(keywords, since_year=since_year, max_results=200)
            openalex_authors = openalex_aggregate(openalex_papers)
            print(f"   [OA]    {len(openalex_papers)} papers → {len(openalex_authors)} unique authors")

        merged = merge_author_maps(arxiv_authors, dblp_authors, s2_authors, openalex_authors)
        candidates = filter_authors(merged, min_papers=min_papers, top_n=30)

        print(f"\n   Merged: {len(merged)} unique authors total")
        print(f"   After min_papers={min_papers} filter: {len(candidates)} candidates")

        if not candidates:
            return {
                "keywords": keywords,
                "papers_found": {
                    "arxiv": len(arxiv_papers), "dblp": len(dblp_papers),
                    "semantic_scholar": len(s2_papers), "openalex": len(openalex_papers),
                },
                "authors_found": len(merged),
                "ranked": [],
                "note": "No candidates passed the min_papers filter. Try --min-papers 1.",
            }

        if candidate_profile:
            print(f"\n   Scoring top {min(len(candidates), 30)} candidates with LLM...")
            ranked = await rank_by_relevance(
                candidates, keywords, candidate_profile, ai=self.ai
            )
        else:
            print("\n   No candidate profile provided — sorting by paper count only.")
            ranked = [
                {**c, "score": 0.0, "why": "No profile provided for scoring"}
                for c in candidates
            ]

        return {
            "keywords": keywords,
            "papers_found": {
                "arxiv": len(arxiv_papers), "dblp": len(dblp_papers),
                "semantic_scholar": len(s2_papers), "openalex": len(openalex_papers),
            },
            "authors_found": len(merged),
            "ranked": ranked[:top_n],
        }
