"""
ArXiv scraper — fetches preprints via the free ArXiv Atom API.
No authentication required.
"""
import requests
import xml.etree.ElementTree as ET
from typing import List, Dict
from datetime import datetime


ARXIV_API = "http://export.arxiv.org/api/query"
ARXIV_NS = "http://www.w3.org/2005/Atom"
CURRENT_YEAR = datetime.now().year


def _last_name(full_name: str) -> str:
    """Extract last name for ArXiv query (e.g. 'Vianney Perchet' → 'Perchet_V')."""
    parts = full_name.strip().split()
    if len(parts) >= 2:
        return f"{parts[-1]}_{parts[0][0]}"
    return parts[0]


def fetch_publications(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_results: int = 40,
) -> List[Dict]:
    """
    Returns list of ArXiv preprints by professor_name since since_year.
    Each item: {title, year, venue, venue_type, url, authors, abstract}
    """
    query = f"au:{_last_name(professor_name)}"
    params = {
        "search_query": query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    try:
        resp = requests.get(ARXIV_API, params=params, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception as e:
        print(f"[ArXiv] Error fetching '{professor_name}': {e}")
        return []

    ns = {"atom": ARXIV_NS}
    papers = []

    for entry in root.findall("atom:entry", ns):
        published = entry.findtext("atom:published", "", ns)
        year = int(published[:4]) if published else 0
        if year < since_year:
            continue

        title = entry.findtext("atom:title", "", ns).strip().replace("\n", " ")
        abstract = entry.findtext("atom:summary", "", ns).strip().replace("\n", " ")[:300]
        url = ""
        for link in entry.findall("atom:link", ns):
            if link.attrib.get("type") == "text/html":
                url = link.attrib.get("href", "")
                break
        if not url:
            url = entry.findtext("atom:id", "", ns)

        authors = [
            a.findtext("atom:name", "", ns)
            for a in entry.findall("atom:author", ns)
        ]

        papers.append({
            "title": title,
            "year": year,
            "venue": "arXiv",
            "venue_type": "preprint",
            "url": url,
            "authors": authors,
            "abstract": abstract,
        })

    papers.sort(key=lambda p: p["year"], reverse=True)
    return papers


def format_paper(p: Dict) -> str:
    abstract = p.get("abstract", "")
    snippet = f" — {abstract[:120]}…" if abstract else ""
    return f"- {p['title']} — arXiv, {p['year']}{snippet}"
