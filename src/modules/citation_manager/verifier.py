"""
Citation Verifier — validates academic citations against CrossRef and Semantic Scholar.

Supports free-text citation strings (APA, MLA, numeric) and returns:
  - valid: bool
  - confidence: float 0–1
  - matched_title: str
  - doi: str
  - suggestion: str (corrected citation)
"""
import asyncio
import re
from typing import Dict, Optional

from src.core.http_client import fetch_json
from src.core.logger import get_logger

_log = get_logger("citation_verifier")

CROSSREF_API = "https://api.crossref.org/works"
SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper/search"


def _extract_title_candidate(citation: str) -> str:
    quoted = re.findall(r'["""](.+?)[""]', citation)
    if quoted:
        return quoted[0].strip().rstrip('.')
    text = re.sub(r'^[A-Z][a-z]+,?\s+[A-Z]\..*?\(\d{4}\)\.?\s*', '', citation).strip()
    text = re.sub(r'^\d+\.\s*', '', text)
    match = re.match(r'^([^\.]{10,100})[\.,]', text)
    return match.group(1).strip() if match else text[:120].strip()


async def verify_citation_async(citation: str) -> Dict:
    title_query = _extract_title_candidate(citation)
    if not title_query or len(title_query) < 8:
        return {"valid": False, "confidence": 0.0, "error": "Could not extract title"}

    _log.debug("CrossRef query: %s", title_query)
    crossref = await _query_crossref(title_query)
    if crossref and crossref["confidence"] >= 0.7:
        return crossref

    ss = await _query_semantic_scholar(title_query)
    if ss and ss["confidence"] >= 0.6:
        return ss

    return {
        "valid": False,
        "confidence": (crossref or {}).get("confidence", 0.0),
        "matched_title": (crossref or {}).get("matched_title", ""),
        "doi": "",
        "suggestion": "",
        "note": "No high-confidence match found",
    }


async def _query_crossref(title: str) -> Optional[Dict]:
    params = {"query.title": title, "rows": 1, "select": "title,DOI,author,published,score"}
    data = await fetch_json(CROSSREF_API, params=params)
    if not data:
        return None
    items = data.get("message", {}).get("items", [])
    if not items:
        return None

    item = items[0]
    matched_title = " ".join(item.get("title", [""])[:1])
    confidence = min(float(item.get("score", 0)) / 100.0, 1.0)
    doi = item.get("DOI", "")
    authors = item.get("author", [])
    author_str = "; ".join(f"{a.get('family','')}, {a.get('given','')[:1]}." for a in authors[:3])
    year = (item.get("published", {}).get("date-parts", [[""]])[0] or [""])[0]
    suggestion = f"{author_str} ({year}). {matched_title}. https://doi.org/{doi}" if doi else ""

    return {
        "valid": confidence >= 0.7,
        "confidence": round(confidence, 2),
        "matched_title": matched_title,
        "doi": doi,
        "suggestion": suggestion,
        "source": "crossref",
    }


async def _query_semantic_scholar(title: str) -> Optional[Dict]:
    params = {"query": title, "limit": 1, "fields": "title,externalIds,authors,year"}
    data = await fetch_json(SEMANTIC_SCHOLAR_API, params=params)
    if not data:
        return None
    papers = data.get("data", [])
    if not papers:
        return None

    paper = papers[0]
    matched_title = paper.get("title", "")
    doi = paper.get("externalIds", {}).get("DOI", "")
    year = paper.get("year", "")
    author_str = "; ".join(a.get("name", "") for a in paper.get("authors", [])[:3])
    similarity = _title_similarity(title, matched_title)
    suggestion = f"{author_str} ({year}). {matched_title}." + (f" DOI: {doi}" if doi else "")

    return {
        "valid": similarity >= 0.6,
        "confidence": round(similarity, 2),
        "matched_title": matched_title,
        "doi": doi,
        "suggestion": suggestion,
        "source": "semantic_scholar",
    }


def _title_similarity(a: str, b: str) -> float:
    wa = set(re.sub(r'[^a-z0-9 ]', '', a.lower()).split())
    wb = set(re.sub(r'[^a-z0-9 ]', '', b.lower()).split())
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def verify_citation(citation: str) -> Dict:
    return asyncio.run(verify_citation_async(citation))


# Legacy class interface (backward compat with existing code)
class CitationVerifier:
    async def verify_existence(self, title: str = None, doi: str = None) -> Dict:
        if doi:
            data = await fetch_json(f"{CROSSREF_API}/{doi}")
            if data:
                msg = data.get("message", {})
                return {"exists": True, "title": " ".join(msg.get("title", [""])), "doi": doi}
        if title:
            result = await _query_crossref(title)
            if result and result["valid"]:
                return {"exists": True, "title": result["matched_title"], "doi": result["doi"]}
        return {"exists": False, "status": "Not Found"}

    async def verify_citation_text(self, citation_text: str) -> Dict:
        return await verify_citation_async(citation_text)
