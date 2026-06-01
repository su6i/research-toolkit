"""
Springer Nature Author Finder — CS, physics, engineering, life sciences.
Requires free API key from dev.springernature.com (free registration).
Set env var: SPRINGER_API_KEY=your_key_here
Without key: source is silently skipped.
"""
import asyncio
import os
from collections import defaultdict
from typing import Dict, List, Optional

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("springer_author_finder")

SPRINGER_API = "https://api.springer.com/meta/v2/json"
_API_KEY: Optional[str] = os.getenv("SPRINGER_API_KEY")


def is_available() -> bool:
    return bool(_API_KEY)


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    if not _API_KEY:
        _log.debug("SPRINGER_API_KEY not set — skipping Springer source")
        return []

    query_parts = [f'"{kw}"' if " " in kw else kw for kw in keywords]
    query = f'({" AND ".join(query_parts)}) AND year:{since_year}-{2030}'
    params = {
        "q": query,
        "s": 1,
        "p": min(max_results, 50),
        "api_key": _API_KEY,
    }

    data = await fetch_json(SPRINGER_API, params=params)
    if not data:
        return []

    records = data.get("records") or []
    papers = []

    for rec in records:
        title = (rec.get("title") or "").strip()
        if not title:
            continue

        pub_date = rec.get("publicationDate") or ""
        year = int(pub_date[:4]) if pub_date and pub_date[:4].isdigit() else 0
        if year < since_year or year > 2030:
            continue

        doi = rec.get("doi") or ""
        url = f"https://doi.org/{doi}" if doi else ""
        abstract = (rec.get("abstract") or "")[:300]
        venue = rec.get("publicationName") or ""

        authors = []
        for creator in rec.get("creators") or []:
            name = (creator.get("creator") or "").strip()
            if name:
                authors.append({"name": name, "affiliation": ""})

        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "journal",
            "url": url,
            "abstract": abstract,
            "authors": authors,
        })

    _log.info("Springer: %d papers for '%s' (since %d)", len(papers), " ".join(keywords), since_year)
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
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "springer",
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
            e["paper_abstracts"].append(paper.get("abstract", "")[:200])
            e["years"].append(paper["year"])
    return dict(author_map)


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())
