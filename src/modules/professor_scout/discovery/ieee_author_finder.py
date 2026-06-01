"""
IEEE Xplore Author Finder — CS, electrical engineering, signal processing, energy systems.
Requires free API key from developer.ieee.org.
Set env var: IEEE_API_KEY=your_key_here
Without key: source is silently skipped.
"""
import asyncio
import os
from collections import defaultdict
from typing import Dict, List, Optional

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("ieee_author_finder")

IEEE_API = "https://ieeexploreapi.ieee.org/api/v1/search/articles"
def _api_key() -> Optional[str]:
    return os.getenv("IEEE_API_KEY")

def is_available() -> bool:
    return bool(_api_key())


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    key = _api_key()
    if not key:
        _log.debug("IEEE_API_KEY not set — skipping IEEE source")
        return []

    query = " AND ".join(f'"{kw}"' if " " in kw else kw for kw in keywords)
    params = {
        "querytext": query,
        "start_year": since_year,
        "max_records": min(max_results, 200),
        "sort_field": "publication_year",
        "sort_order": "desc",
        "apikey": key,
    }

    data = await fetch_json(IEEE_API, params=params)
    if not data:
        return []

    articles = data.get("articles") or []
    papers = []

    for a in articles:
        title = (a.get("title") or "").strip()
        if not title:
            continue

        year = int(a.get("publication_year") or 0)
        if year < since_year or year > 2030:
            continue

        doi = a.get("doi", "") or ""
        url = f"https://doi.org/{doi}" if doi else (a.get("html_url") or "")
        abstract = (a.get("abstract") or "")[:300]
        venue = a.get("publication_title") or ""

        authors = []
        for author in (a.get("authors") or {}).get("authors") or []:
            name = (author.get("full_name") or "").strip()
            affil = (author.get("affiliation") or "").strip()
            if name:
                authors.append({"name": name, "affiliation": affil})

        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "conference" if "conference" in venue.lower() else "journal",
            "url": url,
            "abstract": abstract,
            "authors": authors,
        })

    _log.info("IEEE: %d papers for '%s' (since %d)", len(papers), query, since_year)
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
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "ieee",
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
            if author.get("affiliation") and not e["affiliation"]:
                e["affiliation"] = author["affiliation"]
            e["paper_titles"].append(paper["title"])
            e["paper_abstracts"].append(paper.get("abstract", "")[:200])
            e["years"].append(paper["year"])
    return dict(author_map)


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())
