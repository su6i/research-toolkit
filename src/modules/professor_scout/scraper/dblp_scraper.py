"""
DBLP scraper — fetches publications via the free DBLP JSON API.
Uses shared async http_client with rate limiting.
"""
import asyncio
from datetime import datetime
from typing import Dict, List

from src.core.http_client import fetch_json


DBLP_API = "https://dblp.org/search/publ/api"
CURRENT_YEAR = datetime.now().year


async def fetch_publications_async(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_results: int = 80,
) -> List[Dict]:
    params = {"q": professor_name, "format": "json", "h": max_results, "f": 0}
    data = await fetch_json(DBLP_API, params=params)
    if not data:
        return []
    return _parse_hits(data, since_year)


def fetch_publications(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_results: int = 80,
) -> List[Dict]:
    return asyncio.run(fetch_publications_async(professor_name, since_year, max_results))


def _parse_hits(data: dict, since_year: int) -> List[Dict]:
    hits = data.get("result", {}).get("hits", {}).get("hit", []) or []
    papers = []

    for hit in hits:
        info = hit.get("info", {})
        year = int(info.get("year", 0) or 0)
        if year < since_year:
            continue

        authors_raw = info.get("authors", {}).get("author", []) or []
        if isinstance(authors_raw, dict):
            authors_raw = [authors_raw]
        authors = [a.get("text", "") if isinstance(a, dict) else a for a in authors_raw]

        venue_type = info.get("type", "")
        if "Conference" in venue_type:
            venue_type = "conference"
        elif "Journal" in venue_type:
            venue_type = "journal"
        elif "informal" in venue_type.lower():
            venue_type = "preprint"
        else:
            venue_type = "other"

        papers.append({
            "title": info.get("title", "").rstrip("."),
            "year": year,
            "venue": info.get("venue", ""),
            "venue_type": venue_type,
            "url": info.get("url", info.get("ee", "")),
            "authors": authors,
        })

    papers.sort(key=lambda p: p["year"], reverse=True)
    return papers


def filter_relevant(papers: List[Dict], keywords: List[str]) -> List[Dict]:
    kw_lower = [k.lower() for k in keywords]
    return [p for p in papers if any(k in p["title"].lower() for k in kw_lower)]


def format_paper(p: Dict) -> str:
    venue = f"{p['venue']} ({p['venue_type']})" if p["venue"] else p["venue_type"]
    return f"- {p['title']} — {venue}, {p['year']}"
