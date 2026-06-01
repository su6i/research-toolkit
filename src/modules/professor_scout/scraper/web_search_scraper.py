"""
Web search scraper — fallback for professors not in DBLP/ArXiv.
Uses DuckDuckGo search + LLM extraction to build a publication list.
Covers: finance, economics, social sciences (SSRN, ResearchGate, personal pages).
"""
import asyncio
from typing import List, Dict
from datetime import datetime

CURRENT_YEAR = datetime.now().year


async def fetch_publications(
    professor_name: str,
    since_year: int = CURRENT_YEAR - 5,
    max_papers: int = 20,
    scholar_url: str = "",
    ai=None,
) -> List[Dict]:
    """
    Searches the web for a professor's publications and uses LLM to extract
    structured paper data. Returns list of {title, year, venue, url, abstract}.
    """
    from src.core.web_utils import WebUtils
    from src.core.ai_handler import AIHandler

    if ai is None:
        ai = AIHandler()

    print(f"   [WebSearch] Searching for papers by {professor_name}...")

    page_text = ""

    # Priority 1: fetch scholar_url directly if provided
    if scholar_url:
        print(f"   [WebSearch] Fetching provided URL: {scholar_url}")
        try:
            page_text = await asyncio.wait_for(
                WebUtils.fetch_page_text(scholar_url), timeout=45
            ) or ""
            print(f"   [WebSearch] Fetched page ({len(page_text)} chars)")
        except Exception as e:
            print(f"   [WebSearch] Page fetch failed: {e}")

    # Priority 2: try DuckDuckGo search for Scholar page
    if not page_text:
        try:
            scholar_results = WebUtils.search(
                f"{professor_name} google scholar publications", max_results=3
            )
            found_url = next(
                (r["href"] for r in scholar_results
                 if "scholar.google.com/citations" in r.get("href", "")),
                None,
            )
            if found_url:
                page_text = await asyncio.wait_for(
                    WebUtils.fetch_page_text(found_url), timeout=45
                ) or ""
        except Exception as e:
            print(f"   [WebSearch] Scholar search/fetch failed: {e}")

    # Priority 3: DuckDuckGo snippets as last resort
    all_snippets = []
    if not page_text:
        try:
            results = WebUtils.search(
                f'"{professor_name}" publications research papers', max_results=10
            )
            for r in results:
                snippet = f"Title: {r.get('title', '')}\nURL: {r.get('href', '')}\nSnippet: {r.get('body', '')[:300]}"
                all_snippets.append(snippet)
        except Exception as e:
            print(f"   [WebSearch] DuckDuckGo failed: {e}")

    if not page_text and not all_snippets:
        print("   [WebSearch] All sources exhausted — no data found")
        return []

    # Use LLM to extract structured papers
    combined = "\n\n".join(all_snippets)
    if page_text:
        combined += f"\n\n=== Google Scholar Page ===\n{page_text[:4000]}"

    prompt = f"""Extract publications by {professor_name} published since {since_year} from the text below.
For each paper, extract: title, year, venue (journal or conference name), url (if available).

Return ONLY a JSON array, no markdown:
[
  {{"title": "...", "year": 2024, "venue": "...", "venue_type": "journal|conference|preprint|book", "url": "..."}},
  ...
]

If year is unknown, estimate from context. Include only papers from {since_year} onwards.
Limit to {max_papers} most recent papers.

TEXT:
{combined[:5000]}"""

    try:
        response = await ai.generate_response(
            prompt,
            system_instruction="You are a data extraction assistant. Output ONLY valid JSON arrays. No markdown."
        )
        clean = response.strip()
        if "```json" in clean:
            clean = clean.split("```json")[1].split("```")[0]
        elif "```" in clean:
            clean = clean.split("```")[1].split("```")[0]

        import json
        papers = json.loads(clean.strip())

        # Add missing fields
        for p in papers:
            p.setdefault("authors", [professor_name])
            p.setdefault("abstract", "")
            if not isinstance(p.get("year"), int):
                p["year"] = since_year

        papers = [p for p in papers if p.get("year", 0) >= since_year]
        papers.sort(key=lambda p: p.get("year", 0), reverse=True)
        print(f"   [WebSearch] Extracted {len(papers)} papers via LLM")
        return papers

    except Exception as e:
        print(f"   [WebSearch] LLM extraction failed: {e}")
        return []
