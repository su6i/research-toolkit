"""
OpenAlex Author Scraper — finds a specific professor's papers via author disambiguation.
Unlike name-only search (DBLP/ArXiv), OpenAlex matches author + institution together,
avoiding false matches with other people of the same name.
"""
from typing import List, Dict, Optional
from src.core.http_client import fetch_json
from src.core.contact import CONTACT_EMAIL as _CONTACT_EMAIL
from src.core.logger import get_logger

_log = get_logger("openalex_scraper")

OA_AUTHORS_API = "https://api.openalex.org/authors"
OA_WORKS_API   = "https://api.openalex.org/works"
_HEADERS = {"User-Agent": f"research-toolkit/1.0 (mailto:{_CONTACT_EMAIL})"}


def _reconstruct_abstract(inv: Optional[dict]) -> str:
    if not inv:
        return ""
    pos = {}
    for word, positions in inv.items():
        for p in positions:
            pos[p] = word
    return " ".join(pos[i] for i in sorted(pos))[:400]


async def find_author_id(name: str, institution: str = "") -> Optional[str]:
    """
    Search OpenAlex for a specific author by name + institution.
    Returns the OpenAlex author ID or None if not found.
    Institution is matched locally (OpenAlex filter API is limited).
    """
    data = await fetch_json(OA_AUTHORS_API, params={"search": name, "per_page": 10}, headers=_HEADERS)
    results = (data or {}).get("results") or []
    if not results:
        return None

    name_lower = name.lower().strip()
    inst_lower = institution.lower().strip()

    # Score each candidate: +2 exact name, +1 name contains, +2 institution matches
    def _score(r: dict) -> int:
        s = 0
        dn = (r.get("display_name") or "").lower()
        if dn == name_lower:
            s += 2
        elif name_lower in dn or dn in name_lower:
            s += 1
        if inst_lower:
            # Check last_known_institutions and affiliations
            insts = [
                (i.get("display_name") or "").lower()
                for i in (r.get("last_known_institutions") or [])
            ]
            for affil in (r.get("affiliations") or []):
                inst_name = ((affil.get("institution") or {}).get("display_name") or "").lower()
                if inst_name:
                    insts.append(inst_name)
            if any(inst_lower in i or i in inst_lower for i in insts):
                s += 2
        return s

    if not results:
        return None

    scored = sorted(results, key=_score, reverse=True)
    best = scored[0]
    best_score = _score(best)

    if best_score == 0:
        _log.info("OpenAlex: no confident match for '%s' (best score=0)", name)
        return None

    _log.info("OpenAlex author: '%s' → '%s' (score=%d, works=%d)",
              name, best.get("display_name"), best_score, best.get("works_count", 0))
    return best.get("id")


async def fetch_publications_async(
    professor_name: str,
    institution: str = "",
    since_year: int = 2020,
    max_results: int = 50,
) -> List[Dict]:
    """
    Fetch a professor's actual papers from OpenAlex using author disambiguation.
    Returns papers with correct authorship (not just name matches).
    """
    author_id = await find_author_id(professor_name, institution)
    if not author_id:
        _log.info("OpenAlex: no author found for '%s'", professor_name)
        return []

    params = {
        "filter": f"author.id:{author_id},publication_year:>{since_year - 1}",
        "per_page": min(max_results, 50),
        "sort": "publication_year:desc",
        "select": "title,publication_year,doi,primary_location,abstract_inverted_index,authorships",
    }

    data = await fetch_json(OA_WORKS_API, params=params, headers=_HEADERS)
    if not data:
        return []

    papers = []
    for item in (data.get("results") or []):
        title = (item.get("title") or "").strip()
        if not title:
            continue

        year = item.get("publication_year") or 0
        doi = item.get("doi") or ""
        url = doi if doi.startswith("http") else (f"https://doi.org/{doi}" if doi else "")
        if not url:
            primary = item.get("primary_location") or {}
            url = primary.get("landing_page_url") or ""

        abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))
        venue = ((item.get("primary_location") or {}).get("source") or {}).get("display_name", "")

        papers.append({
            "title": title,
            "year": year,
            "url": url,
            "abstract": abstract,
            "venue": venue,
            "source": "openalex",
        })

    _log.info("OpenAlex: %d papers for '%s' (author_id=%s)", len(papers), professor_name, author_id)
    return papers
