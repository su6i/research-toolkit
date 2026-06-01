"""
ArXiv Author Finder — searches papers by topic keywords and extracts authors.
Uses shared async http_client with rate limiting + retry.
"""
import asyncio
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Dict, List, Optional

from src.core.http_client import fetch_text


ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_NS = "http://www.w3.org/2005/Atom"
ARXIV_EXT_NS = "http://arxiv.org/schemas/atom"


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
    categories: Optional[List[str]] = None,
) -> List[Dict]:
    kw_parts = " AND ".join(
        f'all:"{kw}"' if " " in kw else f"all:{kw}" for kw in keywords
    )
    query = kw_parts
    if categories:
        cat_q = " OR ".join(f"cat:{c}" for c in categories)
        query = f"({query}) AND ({cat_q})"

    params = {
        "search_query": query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }

    text = await fetch_text(ARXIV_API, params=params)
    if not text:
        return []

    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        print(f"[ArXiv:finder] XML parse error: {e}")
        return []

    ns = {"atom": ARXIV_NS, "arxiv": ARXIV_EXT_NS}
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

        authors = []
        for author_el in entry.findall("atom:author", ns):
            name = author_el.findtext("atom:name", "", ns).strip()
            affil = author_el.findtext("arxiv:affiliation", "", ns).strip()
            if name:
                authors.append({"name": name, "affiliation": affil})

        papers.append({
            "title": title,
            "year": year,
            "venue": "arXiv",
            "venue_type": "preprint",
            "url": url,
            "abstract": abstract,
            "authors": authors,
        })

    return papers


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
    categories: Optional[List[str]] = None,
) -> List[Dict]:
    return asyncio.run(search_by_keywords_async(keywords, since_year, max_results, categories))


def aggregate_authors(papers: List[Dict]) -> Dict[str, Dict]:
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "", "papers_count": 0, "affiliation": "",
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "arxiv",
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
