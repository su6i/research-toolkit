"""
SynthesisAgent
==============
Takes merged context from all RetrieverAgents and generates creative,
cross-pollinated, real-world ideas via the AI handler.
"""
import json
from typing import Any, Dict, List, Optional

from .base_agent import BaseAgent
from src.core.ai_handler import AIHandler

_SYNTHESIS_PROMPT = """
You are a world-class innovation strategist and product thinker.
Topic / Query: "{query}"

== PER-SOURCE INSIGHTS (from specialist agents) ==
{per_source_analyses}

== TOP ITEMS ACROSS ALL SOURCES ==
{top_items_text}

Your task: generate {count} creative, practical, real-world IDEAS that:
1. Solve a genuine pain point felt by real people or communities
2. Are NOT obvious combinations already being built at scale
3. Are cross-source — draw on at least 2 different sources
4. Are actionable today (someone could start building in a week)
5. Make the world meaningfully better

For each idea output this JSON object (no extra text):
{{
  "title": "...",
  "problem": "The specific pain point being solved (1-2 sentences)",
  "solution": "How this idea addresses it (2-3 sentences)",
  "inspiration": ["source_name: specific finding that sparked this"],
  "who_benefits": "...",
  "effort": "low | medium | high",
  "category": "...",
  "why_unique": "What makes this different from existing solutions (1 sentence)"
}}

Return a JSON array of exactly {count} ideas. No prose, no markdown, pure JSON.
"""


class SynthesisAgent(BaseAgent):
    name = "synthesis"

    def __init__(self, ai: AIHandler, count: int = 10):
        self._ai    = ai
        self._count = count

    async def run(
        self, query: str, context: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        context must contain:
          - per_source: list of RetrieverAgent result dicts
        """
        if not context or not context.get("per_source"):
            return {"ideas": [], "error": "No context provided"}

        per_source: List[Dict] = context["per_source"]
        count = context.get("count", self._count)

        # Build per-source analysis section
        analyses_parts = []
        all_items: List[Dict] = []
        for result in per_source:
            src   = result.get("source", "?")
            ana   = result.get("analysis", "").strip()
            items = result.get("items", [])
            all_items.extend(items)
            if ana:
                analyses_parts.append(f"### {src.upper()}\n{ana}")

        per_source_analyses = "\n\n".join(analyses_parts) or "(no analysis)"

        # Top items across all sources (deduplicated by url, sorted by score)
        seen_urls: set = set()
        unique_items: List[Dict] = []
        for item in sorted(all_items, key=lambda x: x.get("score", 0), reverse=True):
            url = item.get("url", "")
            if url and url in seen_urls:
                continue
            seen_urls.add(url)
            unique_items.append(item)

        top_items_lines = []
        for item in unique_items[:20]:
            src   = item.get("source", "?")
            title = item.get("title", "")[:80]
            desc  = (item.get("description") or "")[:100]
            top_items_lines.append(f"[{src}] {title}\n  {desc}")
        top_items_text = "\n".join(top_items_lines) or "(no items)"

        prompt = _SYNTHESIS_PROMPT.format(
            query=query,
            per_source_analyses=per_source_analyses,
            top_items_text=top_items_text,
            count=count,
        )

        raw = await self._ai.generate_response(
            prompt,
            system_instruction=(
                "You are a world-class innovation strategist. "
                "Output ONLY a valid JSON array. No markdown, no extra text."
            ),
        )

        ideas = self._parse(raw)
        return {"ideas": ideas, "sources_used": len(analyses_parts)}

    @staticmethod
    def _parse(raw: str) -> List[Dict]:
        if not raw:
            return []
        text = raw.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        try:
            result = json.loads(text.strip())
            return result if isinstance(result, list) else [result]
        except json.JSONDecodeError:
            return [{"raw": raw, "error": "JSON parse failed"}]
