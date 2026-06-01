"""
HAL (Hyper Article en Ligne) Author Finder — French national open archive.
Covers all French universities and CNRS publications. No API key required.
Best source for finding French academic supervisors in any discipline.
"""
import asyncio
from collections import defaultdict
from typing import Dict, List, Optional

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("hal_author_finder")

HAL_API = "https://api.hal.science/search/"
_FIELDS = ",".join([
    "title_s",
    "authFullName_s",
    "authOrganism_s",
    "structName_s",
    "producedDate_tdate",
    "halId_s",
    "abstract_s",
    "journalTitle_s",
])


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 200,
    lang_filter: Optional[List[str]] = None,
) -> List[Dict]:
    query = " ".join(f'"{kw}"' if " " in kw else kw for kw in keywords)
    fq = f"producedDate_tdate:[{since_year}-01-01T00:00:00Z TO *]"
    if lang_filter:
        lang_q = " OR ".join(lang_filter)
        fq += f" AND language_s:({lang_q})"
    params = {
        "q": query,
        "fq": fq,
        "fl": _FIELDS,
        "wt": "json",
        "rows": min(max_results, 200),
        "sort": "producedDate_tdate desc",
    }

    data = await fetch_json(HAL_API, params=params, verify_ssl=False)
    if not data:
        return []

    docs = (data.get("response") or {}).get("docs") or []
    papers = []

    for doc in docs:
        titles = doc.get("title_s") or []
        title = titles[0].strip() if titles else ""
        if not title:
            continue

        date = doc.get("producedDate_tdate", "")
        year = int(date[:4]) if date and len(date) >= 4 else 0
        if year < since_year:
            continue

        abstracts = doc.get("abstract_s") or []
        abstract = abstracts[0][:300] if abstracts else ""

        hal_id = doc.get("halId_s", "")
        url = f"https://hal.archives-ouvertes.fr/{hal_id}" if hal_id else ""

        venue = (doc.get("journalTitle_s") or "")

        author_names = doc.get("authFullName_s") or []
        organisms = doc.get("authOrganism_s") or doc.get("structName_s") or []

        authors = []
        for i, name in enumerate(author_names):
            name = name.strip()
            if not name:
                continue
            affil = organisms[i] if i < len(organisms) else ""
            authors.append({"name": name, "affiliation": affil.strip()})

        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "journal" if venue else "other",
            "url": url,
            "abstract": abstract,
            "authors": authors,
        })

    _log.info("HAL: %d papers for '%s' (since %d)", len(papers), " ".join(keywords), since_year)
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
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "hal",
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
