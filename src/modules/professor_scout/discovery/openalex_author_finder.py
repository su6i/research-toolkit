"""
OpenAlex Author Finder — searches works by keywords via the OpenAlex API.
Covers social science, economics, policy, and STEM — sources often missing from DBLP/ArXiv.
Free API, no key required. Polite pool (higher rate limit) via mailto header.
"""
import asyncio
from collections import defaultdict
from typing import Dict, List, Optional

from src.core.http_client import fetch_json
from src.core.contact import CONTACT_EMAIL as _CONTACT_EMAIL
from src.core.logger import get_logger

_log = get_logger("openalex_author_finder")

OPENALEX_WORKS_API = "https://api.openalex.org/works"
_HEADERS = {"User-Agent": f"research-toolkit/1.0 (mailto:{_CONTACT_EMAIL})"}

_SELECT_FIELDS = ",".join([
    "title",
    "publication_year",
    "doi",
    "primary_location",
    "authorships",
    "abstract_inverted_index",
])


def _reconstruct_abstract(inverted_index: Optional[dict]) -> str:
    if not inverted_index:
        return ""
    positions: dict = {}
    for word, pos_list in inverted_index.items():
        for pos in pos_list:
            positions[pos] = word
    return " ".join(positions[i] for i in sorted(positions))[:300]


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 200,
    lang_filter: Optional[List[str]] = None,
) -> List[Dict]:
    """
    Search OpenAlex works by keywords.
    Returns papers with: title, year, venue, url, abstract, authors (name + affiliation + country).
    lang_filter: e.g. ["en", "fr"] — filters at API level.
    """
    query = " ".join(keywords)
    oa_filter = f"publication_year:>{since_year - 1}"
    if lang_filter:
        oa_filter += ",language:" + "|".join(lang_filter)
    params = {
        "search": query,
        "filter": oa_filter,
        "per_page": min(max_results, 200),
        "select": _SELECT_FIELDS,
        "sort": "publication_year:desc",
    }

    data = await fetch_json(OPENALEX_WORKS_API, params=params, headers=_HEADERS)
    if not data:
        return []

    results = data.get("results", [])
    papers = []

    for item in results:
        year = item.get("publication_year") or 0
        if year < since_year or year > 2030:
            continue

        title = (item.get("title") or "").strip()
        if not title:
            continue

        doi = item.get("doi") or ""
        url = doi if doi.startswith("http") else (f"https://doi.org/{doi}" if doi else "")
        if not url:
            primary = item.get("primary_location") or {}
            url = primary.get("landing_page_url") or primary.get("pdf_url") or ""

        abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))

        venue = ""
        primary = item.get("primary_location") or {}
        source = primary.get("source") or {}
        venue = source.get("display_name", "")

        authors = []
        for authorship in item.get("authorships", []):
            author = authorship.get("author") or {}
            name = (author.get("display_name") or "").strip()
            if not name:
                continue
            institutions = authorship.get("institutions") or []
            affiliation = ""
            if institutions:
                inst = institutions[0]
                inst_name = inst.get("display_name", "")
                country = inst.get("country_code", "")
                affiliation = inst_name + (f", {country}" if country else "")
            authors.append({"name": name, "affiliation": affiliation})

        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "journal",
            "url": url,
            "abstract": abstract,
            "authors": authors,
        })

    _log.info("OpenAlex: %d papers for '%s' (since %d)", len(papers), query, since_year)
    return papers


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 200,
) -> List[Dict]:
    return asyncio.run(search_by_keywords_async(keywords, since_year, max_results))


def aggregate_authors(papers: List[Dict]) -> Dict[str, Dict]:
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "", "papers_count": 0, "affiliation": "",
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "openalex",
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
