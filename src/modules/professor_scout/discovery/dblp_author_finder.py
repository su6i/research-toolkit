"""
DBLP Author Finder — searches publications by topic keywords via DBLP JSON API.
No authentication required.
"""
import requests
from collections import defaultdict
from typing import Dict, List

DBLP_PUBL_API = "https://dblp.org/search/publ/api"
DBLP_AUTHOR_API = "https://dblp.org/search/author/api"


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    """
    Search DBLP publications by topic keywords (searched against titles).

    Each item: {title, year, venue, venue_type, url, authors: [{name, affiliation}]}
    """
    query = " ".join(keywords)
    params = {
        "q": query,
        "format": "json",
        "h": max_results,
        "f": 0,
    }

    try:
        resp = requests.get(DBLP_PUBL_API, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"[DBLP:finder] Error: {e}")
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
            if (a.get("text", "") if isinstance(a, dict) else a)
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


def lookup_author_affiliation(author_name: str) -> str:
    """
    Best-effort: query DBLP author search to find institution hint from author's DBLP page.
    Returns empty string if not found.
    """
    params = {"q": author_name, "format": "json", "h": 3}
    try:
        resp = requests.get(DBLP_AUTHOR_API, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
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
    except Exception:
        pass
    return ""


def aggregate_authors(papers: List[Dict], enrich_affiliations: bool = False) -> Dict[str, Dict]:
    """
    Group papers by author. Returns {normalized_name → author_entry}.

    If enrich_affiliations=True, does extra DBLP lookups (slower).
    """
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "",
        "papers_count": 0,
        "affiliation": "",
        "paper_titles": [],
        "years": [],
        "source": "dblp",
    })

    for paper in papers:
        for author in paper.get("authors", []):
            name = author["name"].strip()
            if not name:
                continue
            key = _normalize_name(name)
            entry = author_map[key]
            if not entry["name"]:
                entry["name"] = name
            entry["papers_count"] += 1
            entry["paper_titles"].append(paper["title"])
            entry["years"].append(paper["year"])

    if enrich_affiliations:
        for key, entry in author_map.items():
            if not entry["affiliation"]:
                entry["affiliation"] = lookup_author_affiliation(entry["name"])

    return dict(author_map)


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())
