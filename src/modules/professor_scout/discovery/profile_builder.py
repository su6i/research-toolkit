"""
Profile Builder — merges authors from multiple sources, filters, and ranks them
by LLM relevance against the candidate's research profile.

Input:  author maps from arxiv_author_finder + dblp_author_finder
Output: ranked list of candidate supervisors with relevance scores
"""
import json
from typing import Dict, List, Optional

from src.core.ai_handler import AIHandler


SYSTEM_PROMPT = (
    "You are a PhD supervisor matching expert. "
    "Given a candidate's research profile and a list of researchers with their topic-relevant papers, "
    "rank the researchers by their potential as PhD supervisors for this candidate. "
    "Be concrete. Output ONLY valid JSON. No markdown."
)

RANK_PROMPT = """\
## Candidate Research Profile:
{profile}

## Candidate's Target Keywords:
{keywords}

## Researchers Found (each has N papers matching the search keywords):

{authors_block}

## Task:
For each researcher, assign a relevance score 0.0–1.0 as a potential PhD supervisor, considering:
- Direct research overlap with candidate's direction
- Recency and quality of topic-relevant papers (conference > preprint)
- Institutional credibility (infer from affiliation if available)

Return a JSON array sorted by score descending:
[
  {{
    "name": "exact name as provided",
    "affiliation": "as provided or empty",
    "score": 0.0,
    "why": "1 sentence — what makes them relevant or not"
  }}
]
Only include researchers with score >= 0.3."""


def merge_author_maps(
    *maps: Dict[str, Dict],
) -> Dict[str, Dict]:
    """
    Merge multiple author maps (from different sources). Combines paper_titles,
    keeps best affiliation, sums paper counts.
    """
    merged: Dict[str, Dict] = {}

    for author_map in maps:
        for key, entry in author_map.items():
            if key not in merged:
                merged[key] = {
                    "name": entry["name"],
                    "papers_count": 0,
                    "affiliation": "",
                    "paper_titles": [],
                    "years": [],
                    "sources": set(),
                }
            m = merged[key]
            m["papers_count"] += entry["papers_count"]
            if entry.get("affiliation") and not m["affiliation"]:
                m["affiliation"] = entry["affiliation"]
            m["paper_titles"].extend(entry.get("paper_titles", []))
            m["years"].extend(entry.get("years", []))
            m["sources"].add(entry.get("source", "unknown"))

    # Deduplicate paper titles per author and convert set to list
    for m in merged.values():
        seen = set()
        deduped = []
        for t in m["paper_titles"]:
            key_t = t.lower()[:60]
            if key_t not in seen:
                seen.add(key_t)
                deduped.append(t)
        m["paper_titles"] = deduped
        m["papers_count"] = len(deduped)
        m["sources"] = list(m["sources"])

    return merged


def filter_authors(
    author_map: Dict[str, Dict],
    min_papers: int = 2,
    top_n: int = 30,
) -> List[Dict]:
    """
    Filter to min_papers threshold, sort by paper count, return top_n entries.
    """
    candidates = [
        v for v in author_map.values() if v["papers_count"] >= min_papers
    ]
    candidates.sort(key=lambda x: x["papers_count"], reverse=True)
    return candidates[:top_n]


async def rank_by_relevance(
    candidates: List[Dict],
    keywords: List[str],
    candidate_profile: str,
    ai: Optional[AIHandler] = None,
) -> List[Dict]:
    """
    Ask LLM to score and rank candidates against the candidate's profile.

    Returns list of {name, affiliation, score, why, paper_titles, sources}.
    """
    if not candidates:
        return []

    if ai is None:
        ai = AIHandler()

    authors_block = "\n\n".join(
        f"Name: {c['name']}\n"
        f"Affiliation: {c['affiliation'] or 'unknown'}\n"
        f"Papers found ({c['papers_count']}): "
        + "; ".join(c["paper_titles"][:6])
        for c in candidates
    )

    prompt = RANK_PROMPT.format(
        profile=candidate_profile[:2500],
        keywords=", ".join(keywords),
        authors_block=authors_block,
    )

    response = await ai.generate_response(prompt, system_instruction=SYSTEM_PROMPT)

    try:
        clean = response.strip()
        if "```json" in clean:
            clean = clean.split("```json")[1].split("```")[0]
        elif "```" in clean:
            clean = clean.split("```")[1].split("```")[0]
        ranked = json.loads(clean.strip())
    except Exception as e:
        print(f"[ProfileBuilder] LLM parse error: {e}\nRaw: {response[:300]}")
        # Fallback: return sorted by paper count, score = 0
        return [
            {**c, "score": 0.0, "why": "LLM scoring unavailable"}
            for c in candidates
        ]

    # Enrich with paper_titles + sources from original map
    name_map = {c["name"].lower(): c for c in candidates}
    enriched = []
    for item in ranked:
        original = name_map.get(item["name"].lower(), {})
        enriched.append({
            "name": item["name"],
            "affiliation": item.get("affiliation") or original.get("affiliation", ""),
            "score": round(float(item.get("score", 0)), 2),
            "why": item.get("why", ""),
            "papers_count": original.get("papers_count", 0),
            "paper_titles": original.get("paper_titles", []),
            "years": original.get("years", []),
            "sources": original.get("sources", []),
        })

    enriched.sort(key=lambda x: x["score"], reverse=True)
    return enriched
