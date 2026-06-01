"""
DBLP Author Finder — searches publications by topic keywords via DBLP JSON API.
Uses shared async http_client with rate limiting + retry.
"""
import asyncio
from collections import defaultdict
from typing import Dict, List

from src.core.http_client import fetch_json


DBLP_PUBL_API  = "https://dblp.org/search/publ/api"
DBLP_AUTHOR_API = "https://dblp.org/search/author/api"


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    params = {"q": " ".join(keywords), "format": "json", "h": max_results, "f": 0}
    data = await fetch_json(DBLP_PUBL_API, params=params)
    if not data:
        return []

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
        authors = [
            {"name": (a.get("text", "") if isinstance(a, dict) else a), "affiliation": ""}
            for a in authors_raw
        ]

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
            "abstract": "",
            "authors": authors,
        })

    return papers


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    return asyncio.run(search_by_keywords_async(keywords, since_year, max_results))


async def lookup_author_affiliation_async(author_name: str) -> str:
    params = {"q": author_name, "format": "json", "h": 3}
    data = await fetch_json(DBLP_AUTHOR_API, params=params)
    if not data:
        return ""
    hits = data.get("result", {}).get("hits", {}).get("hit", []) or []
    for hit in hits:
        info = hit.get("info", {})
        if author_name.lower() in info.get("author", "").lower():
            notes = info.get("notes", {}).get("note", [])
            if isinstance(notes, dict):
                notes = [notes]
            for note in notes:
                if note.get("@type") == "affiliation":
                    return note.get("text", "")
    return ""


def aggregate_authors(papers: List[Dict]) -> Dict[str, Dict]:
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "", "papers_count": 0, "affiliation": "",
        "paper_titles": [], "years": [], "source": "dblp",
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
