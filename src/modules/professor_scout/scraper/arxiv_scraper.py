"""
ArXiv scraper — fetches preprints via the free ArXiv Atom API.
Uses shared async http_client with rate limiting.
"""
import asyncio
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Dict, List

from src.core.http_client import fetch_text


ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_NS = "http://www.w3.org/2005/Atom"
CURRENT_YEAR = datetime.now().year


def _last_name(full_name: str) -> str:
    parts = full_name.strip().split()
    if len(parts) >= 2:
        return f"{parts[-1]}_{parts[0][0]}"
    return parts[0]


async def fetch_publications_async(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_results: int = 40,
) -> List[Dict]:
    params = {
        "search_query": f"au:{_last_name(professor_name)}",
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    text = await fetch_text(ARXIV_API, params=params)
    if not text:
        return []
    return _parse_feed(text, since_year)


def fetch_publications(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_results: int = 40,
) -> List[Dict]:
    return asyncio.run(fetch_publications_async(professor_name, since_year, max_results))


def _parse_feed(text: str, since_year: int) -> List[Dict]:
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        print(f"[ArXiv] XML parse error: {e}")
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
    snippet = f" — {p['abstract'][:120]}…" if p.get("abstract") else ""
    return f"- {p['title']} — arXiv, {p['year']}{snippet}"
