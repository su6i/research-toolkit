"""
Semantic Scholar Author Finder — searches papers by topic keywords via S2 Graph API.
Covers finance, economics, and social science professors missing from DBLP/ArXiv.
Free API, no authentication required (rate-limited to 1 req/s unauthenticated).
"""
import asyncio
from collections import defaultdict
from typing import Dict, List

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("s2_author_finder")

S2_SEARCH_API = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = "title,year,venue,authors,externalIds"


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    """
    Search Semantic Scholar by topic keywords.
    Returns papers with author info: {title, year, venue, url, authors: [{name, affiliation, s2_id}]}
    """
    query = " ".join(keywords)
    limit = min(max_results, 100)
    papers = []
    offset = 0

    while len(papers) < max_results:
        batch = min(100, max_results - len(papers))
        params = {
            "query": query,
            "fields": S2_FIELDS,
            "limit": batch,
            "offset": offset,
        }
        data = await fetch_json(S2_SEARCH_API, params=params)
        if not data:
            break

        items = data.get("data", [])
        if not items:
            break

        for item in items:
            year = item.get("year") or 0
            if year < since_year:
                continue

            doi = (item.get("externalIds") or {}).get("DOI", "")
            arxiv_id = (item.get("externalIds") or {}).get("ArXiv", "")
            url = (
                f"https://doi.org/{doi}" if doi
                else f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id
                else ""
            )

            authors = []
            for a in item.get("authors", []):
                name = a.get("name", "").strip()
                if name:
                    authors.append({
                        "name": name,
                        "affiliation": "",
                        "s2_id": a.get("authorId", ""),
                    })

            papers.append({
                "title": item.get("title", ""),
                "year": year,
                "venue": item.get("venue", ""),
                "venue_type": "journal" if item.get("venue") else "other",
                "url": url,
                "abstract": "",
                "authors": authors,
            })

        offset += len(items)
        if len(items) < batch:
            break

    return papers


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    return asyncio.run(search_by_keywords_async(keywords, since_year, max_results))


def aggregate_authors(papers: List[Dict]) -> Dict[str, Dict]:
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "", "papers_count": 0, "affiliation": "",
        "paper_titles": [], "years": [], "source": "semantic_scholar",
    })
    for paper in papers:
        for author in paper.get("authors", []):
            name = author["name"].strip()
            if not name:
                continue
            key = _normalize_name(name)
            e = author_map[key]
            if not e["name"]:
                e["name"] = name
            e["papers_count"] += 1
            e["paper_titles"].append(paper["title"])
            e["years"].append(paper["year"])
    return dict(author_map)


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())
