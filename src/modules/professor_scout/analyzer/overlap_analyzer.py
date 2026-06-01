"""
Overlap analyzer — uses LLM to find research overlaps between a professor's
recent papers and the candidate's profile.

Key principle: extract the specific finding AND the open question / limitation
in each paper, so the email can open a genuine intellectual dialogue rather
than just listing "your work inspired me."

Output schema:
{
  "papers_to_cite": [
    {
      "title": "...",
      "venue": "...",
      "year": 2024,
      "url": "...",
      "key_finding": "what the paper actually showed (1 sentence)",
      "open_question": "what it did NOT solve / left open (1 sentence)",
      "why_relevant": "how the candidate's direction connects to this gap (1-2 sentences)"
    }
  ],
  "research_gap": "the specific gap that bridges professor's work and candidate's thesis (2-3 sentences)",
  "connection_strength": "direct|transverse|bibliographic",
  "email_angle": "concrete framing for the email opening — NOT generic, must reference the gap"
}
"""
import json
import asyncio
from typing import List, Dict

from src.core.ai_handler import AIHandler


SYSTEM_PROMPT = """You are a PhD application strategist. Your job is to find the specific
intellectual gap between what a professor's paper showed and what still needs to be solved —
and then articulate precisely how the candidate's research direction addresses that gap.

Be concrete and technical. Avoid phrases like "your work inspired me" or "I am passionate about."
Output ONLY valid JSON. No markdown."""

OVERLAP_PROMPT = """## Professor: {professor_name} ({institution})

## Professor's Recent Papers (last 5 years):
{papers_block}

## Candidate's Research Direction & Background:
{profile}

## Task:
Select 2 papers (max) that create the strongest intellectual bridge to the candidate's direction.

For each paper:
1. Extract the key finding (what it actually demonstrated)
2. Identify the open question or limitation it left (what's still unsolved)
3. Explain precisely how the candidate's direction addresses that gap

Then write a "research_gap" — a 2-3 sentence narrative that describes the SPECIFIC gap
between the professor's current results and the candidate's proposed PhD direction.
This should be the kind of thing a candidate would say after genuinely reading the paper.

Finally, write an "email_angle" — a concrete 1-sentence hook for the email opening that
names the gap, not the candidate's enthusiasm. Example style:
"FinSentGPT demonstrates strong classification accuracy across languages, but it has not
been validated as a reliable input signal for automated trading agents — which is precisely
the gap my proposed research addresses."

Output this JSON:
{{
  "papers_to_cite": [
    {{
      "title": "exact title",
      "venue": "venue",
      "year": 2024,
      "url": "url or empty string",
      "key_finding": "what the paper showed (1 sentence, technical)",
      "open_question": "what it left open or did not validate (1 sentence)",
      "why_relevant": "how candidate's direction fills this gap (1-2 sentences)"
    }}
  ],
  "research_gap": "2-3 sentence narrative of the gap",
  "connection_strength": "direct|transverse|bibliographic",
  "email_angle": "1-sentence hook naming the gap, not the enthusiasm"
}}"""


async def analyze(
    professor_name: str,
    institution: str,
    papers: List[Dict],
    candidate_profile: str,
    ai: AIHandler = None,
) -> Dict:
    if not papers:
        return {"error": "No papers provided for analysis"}

    if ai is None:
        ai = AIHandler()

    papers_block = "\n".join(
        f"[{p['year']}] {p['title']} — {p.get('venue', 'arXiv')} ({p.get('venue_type', '')})"
        + (f"\n  Abstract: {p.get('abstract', '')[:250]}" if p.get("abstract") else "")
        for p in papers[:25]
    )

    prompt = OVERLAP_PROMPT.format(
        professor_name=professor_name,
        institution=institution,
        papers_block=papers_block,
        profile=candidate_profile[:3000],
    )

    response = await ai.generate_response(prompt, system_instruction=SYSTEM_PROMPT)

    try:
        clean = response.strip()
        if "```json" in clean:
            clean = clean.split("```json")[1].split("```")[0]
        elif "```" in clean:
            clean = clean.split("```")[1].split("```")[0]
        return json.loads(clean.strip())
    except Exception as e:
        print(f"[OverlapAnalyzer] Parse error: {e}\nRaw: {response[:300]}")
        return {"error": str(e), "raw": response}
