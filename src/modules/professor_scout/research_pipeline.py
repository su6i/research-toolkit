"""
Professor Research Pipeline — implements the 6-step protocol from
docs/professor-research-protocol.md as runnable code.

Usage (CLI):
    uv run python main.py research --professor "Vianney Perchet" \
        --institution "CREST / ENSAE Paris" \
        --profile ~/path/to/search_profile.md \
        --lang fr

Programmatic usage:
    from src.modules.professor_scout.research_pipeline import ResearchPipeline
    result = asyncio.run(ResearchPipeline().run("Vianney Perchet", ...))
"""
import asyncio
import json
import os
from datetime import date
from typing import Dict, Optional

from src.modules.professor_scout.scraper.dblp_scraper import (
    fetch_publications as dblp_fetch,
    fetch_publications_async as dblp_fetch_async,
    format_paper as dblp_format,
)
from src.modules.professor_scout.scraper.arxiv_scraper import (
    fetch_publications as arxiv_fetch,
    fetch_publications_async as arxiv_fetch_async,
    format_paper as arxiv_format,
)
from src.modules.professor_scout.scraper.web_search_scraper import (
    fetch_publications as web_fetch,
)
from src.modules.professor_scout.scraper.openalex_scraper import (
    fetch_publications_async as openalex_fetch_async,
)
from src.core import paper_index
from src.modules.professor_scout.analyzer.overlap_analyzer import analyze as analyze_overlap
from src.modules.professor_scout.generator.email_writer import (
    generate_email,
    validate_email,
    build_subject,
)
from src.core.ai_handler import AIHandler


class ResearchPipeline:
    """
    End-to-end professor research: publications → overlap → email.
    """

    def __init__(self, ai: AIHandler = None):
        self.ai = ai or AIHandler()

    async def run(
        self,
        professor_name: str,
        institution: str = "",
        email: str = "",
        gender: str = "M",
        context: str = "",
        candidate_profile: str = "",
        candidate_story: str = "",
        lang: str = "fr",
        since_year: int = 2021,
        scholar_url: str = "",
        tracking_json_path: Optional[str] = None,
        position_id: Optional[str] = None,
        skip_email: bool = False,
    ) -> Dict:
        """
        Full pipeline. Returns a result dict with:
          - supervisor: ready-to-paste tracking.json block
          - email_body: generated cold email
          - validation: list of issues (empty = OK)
          - papers: all fetched papers
        """
        print(f"\n🔍 Step 1 — Collecting publications for {professor_name}...")

        # OpenAlex first: uses author disambiguation (name + institution) — most accurate
        oa_papers, dblp_papers, arxiv_papers = await asyncio.gather(
            openalex_fetch_async(professor_name, institution=institution, since_year=since_year),
            dblp_fetch_async(professor_name, since_year=since_year),
            arxiv_fetch_async(professor_name, since_year=since_year),
        )

        # Merge: OpenAlex results take priority (already disambiguated)
        # DBLP/ArXiv included only if OpenAlex found the author (avoids wrong-person results)
        seen = set()
        all_papers = []
        primary = oa_papers if oa_papers else (dblp_papers + arxiv_papers)
        secondary = (dblp_papers + arxiv_papers) if oa_papers else []

        for p in primary + secondary:
            key = (p.get("title") or "").lower()[:60]
            if key not in seen:
                seen.add(key)
                all_papers.append(p)
        all_papers.sort(key=lambda p: p.get("year", 0) or 0, reverse=True)

        print(f"   ✅ OpenAlex={len(oa_papers)} DBLP={len(dblp_papers)} ArXiv={len(arxiv_papers)} → {len(all_papers)} unique")

        if not all_papers:
            print("   ⚠️  No results — falling back to web search")
            web_papers = await web_fetch(professor_name, since_year=since_year,
                                         scholar_url=scholar_url, ai=self.ai)
            all_papers = web_papers
            if all_papers:
                print(f"   ✅ {len(all_papers)} papers found via web search fallback")

        if not all_papers:
            print("   ❌ No papers found via any source. Check name spelling.")
            return {"error": "No papers found", "papers": []}

        # Index fetched papers
        paper_index.index_papers(all_papers)

        print(f"\n🔗 Step 2 — Selecting papers to cite (BM25, no LLM)...")
        paper_ids, _ = paper_index.find_author_papers(professor_name, since_year=since_year)
        if paper_ids and candidate_profile:
            top_ids = paper_index.score_papers_for_profile(paper_ids, candidate_profile, top_k=4)
            papers_to_cite = paper_index.get_papers_by_ids(top_ids)
        else:
            # Fallback: most recent papers
            papers_to_cite = sorted(all_papers, key=lambda p: p.get("year", 0), reverse=True)[:4]

        overlap = {
            "papers_to_cite": papers_to_cite,
            "research_gap": "",
            "email_angle": "",
        }
        print(f"   ✅ {len(papers_to_cite)} papers selected via BM25")

        if skip_email:
            return {
                "papers": all_papers,
                "overlap": overlap,
                "salutation": _build_salutation(professor_name, gender, lang),
                "email_body": "",
                "email_subject": "",
                "validation": [],
            }

        print(f"\n✉️  Step 3 — Generating email ({lang.upper()})...")
        salutation = _build_salutation(professor_name, gender, lang)
        email_body = await generate_email(
            professor_name=professor_name,
            salutation=salutation,
            institution=institution,
            context=context,
            papers_to_cite=papers_to_cite,
            research_gap=overlap.get("research_gap", overlap.get("overlap_summary", "")),
            email_angle=overlap.get("email_angle", overlap.get("recommended_angle", "")),
            candidate_profile=candidate_profile,
            candidate_story=candidate_story,
            lang=lang,
            ai=self.ai,
        )

        print(f"\n✅ Step 4 — Validating email...")
        issues = validate_email(email_body, salutation)
        if issues:
            print("   Issues found:")
            for issue in issues:
                print(f"   {issue}")
        else:
            print("   ✅ All checks passed")

        # Build supervisor block for tracking.json
        supervisor = {
            "name": professor_name,
            "gender": gender,
            "title": "",
            "salutation": salutation,
            "email": email,
            "institution": institution,
            "research_areas": _extract_areas(all_papers),
            "key_papers": [
                f"{p['title']} ({p.get('venue', 'arXiv')}, {p.get('year', '?')})"
                for p in papers_to_cite
            ],
            "overlap_with_candidate": [p.get("why_relevant", "") for p in papers_to_cite],
            "overlap_summary": overlap.get("overlap_summary", ""),
            "connection_strength": overlap.get("connection_strength", ""),
            "recommended_angle": overlap.get("recommended_angle", ""),
            "researched_date": date.today().isoformat(),
        }

        result = {
            "supervisor": supervisor,
            "email_body": email_body,
            "email_subject": build_subject(professor_name, context, lang),
            "validation": issues,
            "papers": all_papers,
            "papers_cited": papers_to_cite,
        }

        # Optionally update tracking.json
        if tracking_json_path and position_id:
            _update_tracking_json(tracking_json_path, position_id, supervisor)
            print(f"\n💾 Step 5 — tracking.json updated: {position_id}")

        return result


def _build_salutation(professor_name: str, gender: str, lang: str) -> str:
    last_name = professor_name.strip().split()[-1]
    if lang == "fr":
        title = "Monsieur" if gender == "M" else "Madame"
        return f"{title} {last_name}"
    else:
        return f"Dear Prof. {last_name}"


def _extract_areas(papers: list) -> list:
    """Heuristic: extract recurring keywords from titles as research areas."""
    keywords = [
        "reinforcement learning", "mean field", "game theory", "bandit",
        "auction", "matching", "online learning", "stochastic", "portfolio",
        "microstructure", "execution", "liquidity", "NLP", "LLM", "RAG",
        "multi-agent", "deep learning", "neural", "optimization",
    ]
    found = set()
    titles = " ".join(p["title"].lower() for p in papers)
    for kw in keywords:
        if kw in titles:
            found.add(kw)
    return sorted(found)


def _update_tracking_json(path: str, position_id: str, supervisor: Dict):
    """Append or update supervisor data in a tracking.json file."""
    try:
        with open(path) as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}

    if position_id not in data:
        data[position_id] = {}

    entry = data[position_id]
    supervisors = entry.get("supervisors", [])

    # Replace existing supervisor entry if same name, else append
    existing_idx = next(
        (i for i, s in enumerate(supervisors) if s.get("name") == supervisor["name"]),
        None,
    )
    if existing_idx is not None:
        supervisors[existing_idx] = supervisor
    else:
        supervisors.append(supervisor)

    entry["supervisors"] = supervisors
    data[position_id] = entry

    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_profile(profile_path: str) -> str:
    """Load candidate profile from a markdown file."""
    try:
        with open(os.path.expanduser(profile_path)) as f:
            return f.read()
    except FileNotFoundError:
        print(f"⚠️  Profile not found: {profile_path}")
        return ""


def print_result(result: Dict):
    """Pretty-print the pipeline result to stdout."""
    print("\n" + "=" * 60)
    print("GENERATED EMAIL")
    print("=" * 60)
    print(f"Subject: {result.get('email_subject', '')}")
    print("-" * 60)
    print(result.get("email_body", ""))
    print("=" * 60)

    issues = result.get("validation", [])
    if issues:
        print("\n⚠️  CHECKLIST ISSUES:")
        for i in issues:
            print(f"  {i}")
    else:
        print("\n✅ Pre-send checklist: all OK")

    print(f"\n📚 Papers found: {len(result.get('papers', []))}")
    print(f"📌 Papers cited: {len(result.get('papers_cited', []))}")
