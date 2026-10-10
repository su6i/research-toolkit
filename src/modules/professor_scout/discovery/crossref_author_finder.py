"""
CrossRef Author Finder — searches 150M+ DOI-registered works across all publishers.
Covers Elsevier, Springer, Wiley, Taylor & Francis, and all major journal publishers.
No API key required. Polite pool via mailto param (faster rate limits).
Note: affiliation data is sparse — use alongside OpenAlex for enrichment.
"""
import asyncio
from collections import defaultdict
from typing import Dict, List

from src.core.http_client import fetch_json
from src.core.contact import CONTACT_EMAIL as _CONTACT_EMAIL
from src.core.logger import get_logger

_log = get_logger("crossref_author_finder")

CROSSREF_API = "https://api.crossref.org/works"
_SELECT = ",".join([
    "title", "author", "published", "DOI",
    "short-container-title", "abstract", "type",
])


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 200,
) -> List[Dict]:
    query = " ".join(keywords)
    params = {
        "query": query,
        "filter": f"from-pub-date:{since_year}",
        "rows": min(max_results, 200),
        "select": _SELECT,
        "mailto": _CONTACT_EMAIL,
        "sort": "relevance",
        "order": "desc",
    }

    data = await fetch_json(CROSSREF_API, params=params)
    if not data:
        return []

    items = (data.get("message") or {}).get("items") or []
    papers = []

    for item in items:
        titles = item.get("title") or []
        title = titles[0].strip() if titles else ""
        if not title:
            continue

        pub = item.get("published") or {}
        date_parts = pub.get("date-parts") or [[0]]
        year = date_parts[0][0] if date_parts and date_parts[0] else 0
        if year < since_year or year > 2030:
            continue

        doi = item.get("DOI", "")
        url = f"https://doi.org/{doi}" if doi else ""

        abstract = item.get("abstract", "") or ""
        # CrossRef abstract may contain JATS XML tags — strip them
        import re
        abstract = re.sub(r"<[^>]+>", "", abstract)[:300]

        venue_list = item.get("short-container-title") or []
        venue = venue_list[0] if venue_list else ""

        authors = []
        for a in item.get("author") or []:
            given = a.get("given", "")
            family = a.get("family", "")
            name = f"{given} {family}".strip() if given or family else ""
            if not name:
                continue
            affiliations = a.get("affiliation") or []
            affil = affiliations[0].get("name", "") if affiliations else ""
            authors.append({"name": name, "affiliation": affil})

        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "journal",
            "url": url,
            "abstract": abstract,
            "authors": authors,
        })

    _log.info("CrossRef: %d papers for '%s' (since %d)", len(papers), query, since_year)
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
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "crossref",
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
