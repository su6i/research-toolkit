"""
PubMed Author Finder — searches NCBI PubMed via E-utilities.
Covers biomedical, life science, public health, and environmental research.
No API key required (polite usage). Two-step: esearch (IDs) → esummary (metadata).
"""
import asyncio
from collections import defaultdict
from typing import Dict, List

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("pubmed_author_finder")

ESEARCH_URL  = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


async def search_by_keywords_async(
    keywords: List[str],
    since_year: int = 2022,
    max_results: int = 100,
) -> List[Dict]:
    term = " AND ".join(f'"{kw}"[Title/Abstract]' if " " in kw else f'{kw}[Title/Abstract]' for kw in keywords)
    term += f' AND {since_year}:{2030}[pdat]'

    search_params = {
        "db": "pubmed",
        "term": term,
        "retmax": min(max_results, 200),
        "retmode": "json",
        "sort": "relevance",
    }
    search_data = await fetch_json(ESEARCH_URL, params=search_params)
    if not search_data:
        return []

    ids = (search_data.get("esearchresult") or {}).get("idlist") or []
    if not ids:
        _log.info("PubMed: 0 results for '%s'", " ".join(keywords))
        return []

    summary_params = {
        "db": "pubmed",
        "id": ",".join(ids[:200]),
        "retmode": "json",
    }
    summary_data = await fetch_json(ESUMMARY_URL, params=summary_params)
    if not summary_data:
        return []

    result_map = (summary_data.get("result") or {})
    papers = []

    for pmid in ids:
        doc = result_map.get(pmid)
        if not doc or not isinstance(doc, dict):
            continue

        title = (doc.get("title") or "").strip().rstrip(".")
        if not title:
            continue

        pub_date = doc.get("pubdate", "") or ""
        year = int(pub_date[:4]) if pub_date and pub_date[:4].isdigit() else 0
        if year < since_year or year > 2030:
            continue

        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        venue = (doc.get("fulljournalname") or doc.get("source") or "")

        authors = []
        for a in doc.get("authors") or []:
            name = (a.get("name") or "").strip()
            if name:
                authors.append({"name": name, "affiliation": ""})

        papers.append({
            "title": title,
            "year": year,
            "venue": venue,
            "venue_type": "journal",
            "url": url,
            "abstract": "",
            "authors": authors,
        })

    _log.info("PubMed: %d papers for '%s' (since %d)", len(papers), " ".join(keywords), since_year)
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
        "paper_titles": [], "paper_abstracts": [], "years": [], "source": "pubmed",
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
