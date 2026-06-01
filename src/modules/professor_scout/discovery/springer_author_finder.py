"""
Springer Nature Author Finder — CS, physics, engineering, life sciences.
Uses two APIs in parallel:
  - Meta API (SPRINGER_META_API_KEY): metadata for all Springer papers
  - Open Access API (SPRINGER_OA_API_KEY): full abstract for OA papers

Both keys free from dev.springernature.com. At least one key required.
"""
import asyncio
import os
from collections import defaultdict
from typing import Dict, List, Optional

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("springer_author_finder")

SPRINGER_META_API = "https://api.springernature.com/meta/v2/json"
SPRINGER_OA_API   = "https://api.springernature.com/openaccess/json"

def _meta_key() -> Optional[str]:
    return os.getenv("SPRINGER_META_API_KEY") or os.getenv("SPRINGER_API_KEY")

def _oa_key() -> Optional[str]:
    return os.getenv("SPRINGER_OA_API_KEY")

def is_available() -> bool:
    return bool(_meta_key() or _oa_key())


def _parse_records(records: list, since_year: int, source_label: str) -> List[Dict]:
    papers = []
    for rec in records:
        title = (rec.get("title") or "").strip()
        if not title:
            continue
        pub_date = rec.get("publicationDate") or ""
        year = int(pub_date[:4]) if pub_date and pub_date[:4].isdigit() else 0
        if year < since_year or year > 2030:
            continue
        doi = rec.get("doi") or ""
        url = f"https://doi.org/{doi}" if doi else ""
        abstract = (rec.get("abstract") or "")[:300]
        venue = rec.get("publicationName") or ""
        authors = []
        for creator in rec.get("creators") or []:
            name = (creator.get("creator") or "").strip()
            if name:
                authors.append({"name": name, "affiliation": ""})
        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "journal",
            "url": url,
            "abstract": abstract,
            "authors": authors,
            "_source": source_label,
        })
    return papers


async def _fetch_meta(keywords: List[str], since_year: int, max_results: int) -> List[Dict]:
    key = _meta_key()
    if not key:
        return []
    query_parts = [f'"{kw}"' if " " in kw else kw for kw in keywords]
    query = f'({" AND ".join(query_parts)}) AND year:{since_year}-2030'
    data = await fetch_json(SPRINGER_META_API,
        params={"q": query, "s": 1, "p": min(max_results, 50)},
        headers={"X-Api-Key": key},
    )
    records = (data or {}).get("records") or []
    return _parse_records(records, since_year, "springer-meta")


async def _fetch_oa(keywords: List[str], since_year: int, max_results: int) -> List[Dict]:
    key = _oa_key()
    if not key:
        return []
    query_parts = [f'"{kw}"' if " " in kw else kw for kw in keywords]
    query = f'({" AND ".join(query_parts)}) AND year:{since_year}-2030'
    data = await fetch_json(SPRINGER_OA_API,
        params={"q": query, "s": 1, "p": min(max_results, 50)},
        headers={"X-Api-Key": key},
    )
    records = (data or {}).get("records") or []
    return _parse_records(records, since_year, "springer-oa")


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    meta_papers, oa_papers = await asyncio.gather(
        _fetch_meta(keywords, since_year, max_results),
        _fetch_oa(keywords, since_year, max_results),
    )

    # Merge: OA papers have richer abstracts — prefer OA version when duplicate
    seen: Dict[str, Dict] = {}
    for p in meta_papers:
        key = p["title"].lower()[:60]
        seen[key] = p
    for p in oa_papers:
        key = p["title"].lower()[:60]
        if key in seen:
            # OA has full abstract — override
            if p["abstract"]:
                seen[key]["abstract"] = p["abstract"]
        else:
            seen[key] = p

    papers = list(seen.values())
    _log.info(
        "Springer: %d papers (meta=%d, oa=%d) for '%s' (since %d)",
        len(papers), len(meta_papers), len(oa_papers), " ".join(keywords), since_year,
    )
    return papers


def search_by_keywords(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    return asyncio.run(search_by_keywords_async(keywords, since_year, max_results))


def aggregate_authors(papers: List[Dict]) -> Dict[str, Dict]:
    author_map: Dict[str, Dict] = defaultdict(lambda: {
        "name": "", "papers_count": 0, "affiliation": "",
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "springer",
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
            e["paper_abstracts"].append(paper.get("abstract", "")[:200])
            e["years"].append(paper["year"])
    return dict(author_map)


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().strip().split())
