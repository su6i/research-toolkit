"""
Overlap analyzer — uses LLM to find research overlaps between a professor's
recent papers and the candidate's profile.

Output schema (mirrors tracking.json supervisor.overlap_with_amir):
{
  "papers_to_cite": [
    {
      "title": "...",
      "venue": "...",
      "year": 2024,
      "url": "...",
      "why_relevant": "1-2 sentence explanation of the connection"
    }
  ],
  "overlap_summary": "2-3 sentence narrative for the email paragraph",
  "connection_strength": "direct|transverse|bibliographic",
  "recommended_angle": "specific framing for the email"
}
"""
import json
import asyncio
from typing import List, Dict

from src.core.ai_handler import AIHandler


SYSTEM_PROMPT = """You are a PhD application strategist specializing in AI and machine learning.
Your task: analyze a professor's recent publications and identify specific papers that overlap
with the candidate's research profile. Output ONLY valid JSON. No markdown code blocks."""

OVERLAP_PROMPT = """## Professor: {professor_name} ({institution})

## Professor's Recent Papers (last 5 years):
{papers_block}

## Candidate Profile:
{profile}

## Task:
Identify 2-3 papers from the professor's list that have the strongest connection
to the candidate's profile. For each paper, explain precisely how it connects
to the candidate's work (1-2 sentences, technical, specific — not generic).

Then write a 2-3 sentence "overlap_summary" that could serve as the opening of
an email paragraph — explain the connection between the professor's work and the
candidate's proposed thesis, citing at least one paper by title + venue + year.

Output this JSON (no extra keys):
{{
  "papers_to_cite": [
    {{
      "title": "exact title from the list",
      "venue": "venue from the list",
      "year": 2024,
      "url": "url from the list or empty string",
      "why_relevant": "precise 1-2 sentence technical connection"
    }}
  ],
  "overlap_summary": "2-3 sentence narrative citing specific papers",
  "connection_strength": "direct|transverse|bibliographic",
  "recommended_angle": "how to frame the email — what aspect of professor's work to emphasize"
}}"""


async def analyze(
    professor_name: str,
    institution: str,
    papers: List[Dict],
    candidate_profile: str,
    ai: AIHandler = None,
) -> Dict:
    """
    Analyzes overlap between professor's papers and candidate profile.
    Returns structured dict with papers_to_cite and overlap narrative.
    """
    if not papers:
        return {"error": "No papers provided for analysis"}

    if ai is None:
        ai = AIHandler()

    # Format papers block for the prompt (most recent first, max 30)
    papers_block = "\n".join(
        f"- [{p['year']}] {p['title']} — {p.get('venue', 'arXiv')} ({p.get('venue_type', '')})"
        + (f"\n  URL: {p['url']}" if p.get("url") else "")
        + (f"\n  Abstract: {p.get('abstract', '')[:200]}" if p.get("abstract") else "")
        for p in papers[:30]
    )

    prompt = OVERLAP_PROMPT.format(
        professor_name=professor_name,
        institution=institution,
        papers_block=papers_block,
        profile=candidate_profile[:3000],
    )

    response = await ai.generate_response(prompt, system_instruction=SYSTEM_PROMPT)

    # Parse JSON
    try:
        clean = response.strip()
        if "```json" in clean:
            clean = clean.split("```json")[1].split("```")[0]
        elif "```" in clean:
            clean = clean.split("```")[1].split("```")[0]
        return json.loads(clean.strip())
    except Exception as e:
        print(f"[OverlapAnalyzer] JSON parse error: {e}\nRaw: {response[:300]}")
        return {"error": str(e), "raw": response}
