"""
ArXiv Author Finder — searches papers by topic keywords and extracts authors.
Uses the free ArXiv Atom API (no authentication required).
"""
import requests
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Dict, List, Optional

ARXIV_API = "http://export.arxiv.org/api/query"
ARXIV_NS = "http://www.w3.org/2005/Atom"
ARXIV_EXT_NS = "http://arxiv.org/schemas/atom"


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
    categories: Optional[List[str]] = None,
) -> List[Dict]:
    """
    Search ArXiv by topic keywords. Returns papers with per-author affiliation.

    Each item: {title, year, venue, url, abstract, authors: [{name, affiliation}]}
    """
    # Build "all:kw1 AND all:kw2 ..." — most reliable cross-field search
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

    headers = {"User-Agent": "research-toolkit/1.0 (academic; mailto:research@toolkit.local)"}
    for attempt in range(3):
        try:
            if attempt > 0:
                import time
                time.sleep(5 * attempt)
            resp = requests.get(ARXIV_API, params=params, timeout=20, headers=headers)
            if resp.status_code == 429:
                import time
                time.sleep(10)
                continue
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            break
        except Exception as e:
            if attempt == 2:
                print(f"[ArXiv:finder] Error after retries: {e}")
                return []
    else:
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


def aggregate_authors(papers: List[Dict]) -> Dict[str, Dict]:
    """
    Group papers by author. Returns {normalized_name → author_entry}.

    author_entry keys: name, papers_count, affiliation, paper_titles, years, source
    """
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "",
        "papers_count": 0,
        "affiliation": "",
        "paper_titles": [],
        "years": [],
        "source": "arxiv",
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
            if author.get("affiliation") and not entry["affiliation"]:
                entry["affiliation"] = author["affiliation"]
            entry["paper_titles"].append(paper["title"])
            entry["years"].append(paper["year"])

    return dict(author_map)


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())
