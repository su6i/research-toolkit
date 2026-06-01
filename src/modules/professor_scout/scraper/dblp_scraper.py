"""
DBLP scraper — fetches publications via the free DBLP JSON API.
No authentication required. Filters to a given year range.
"""
import requests
from typing import List, Dict
from datetime import datetime


DBLP_API = "https://dblp.org/search/publ/api"
CURRENT_YEAR = datetime.now().year


def fetch_publications(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_results: int = 80,
) -> List[Dict]:
    """
    Returns list of papers published by professor_name since since_year.
    Each item: {title, year, venue, venue_type, url, authors}
    """
    params = {
        "q": professor_name,
        "format": "json",
        "h": max_results,
        "f": 0,
    }
    try:
        resp = requests.get(DBLP_API, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"[DBLP] Error fetching '{professor_name}': {e}")
        return []

    hits = data.get("result", {}).get("hits", {}).get("hit", [])
    papers = []

    for hit in hits:
        info = hit.get("info", {})
        year = int(info.get("year", 0))
        if year < since_year:
            continue

        # Extract authors
        authors_raw = info.get("authors", {}).get("author", [])
        if isinstance(authors_raw, dict):
            authors_raw = [authors_raw]
        authors = [a.get("text", "") if isinstance(a, dict) else a for a in authors_raw]

        # Venue type (Conference / Journal / informal)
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

    # Sort by year descending
    papers.sort(key=lambda p: p["year"], reverse=True)
    return papers


def filter_relevant(papers: List[Dict], keywords: List[str]) -> List[Dict]:
    """
    Keeps papers whose title contains at least one keyword (case-insensitive).
    Useful for pre-filtering before sending to LLM.
    """
    kw_lower = [k.lower() for k in keywords]
    result = []
    for p in papers:
        title = p["title"].lower()
        if any(k in title for k in kw_lower):
            result.append(p)
    return result


def format_paper(p: Dict) -> str:
    """Single-line representation for prompts."""
    venue = f"{p['venue']} ({p['venue_type']})" if p["venue"] else p["venue_type"]
    return f"- {p['title']} — {venue}, {p['year']}"
