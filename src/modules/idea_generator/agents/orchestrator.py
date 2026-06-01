"""
OrchestratorAgent
=================
Implements the full Agentic RAG loop:

  1. PLAN   — expand the query into source-specific search terms
  2. RETRIEVE — run all RetrieverAgents in parallel
  3. REFLECT — does the context look sufficient? score coverage
  4. RETRY   — if coverage is poor, expand query and retrieve again (max 2 rounds)
  5. SYNTHESIZE — call SynthesisAgent to generate ideas
"""
import asyncio
from typing import Any, Dict, List, Optional

from .base_agent import BaseAgent
from .retriever_agent import RetrieverAgent
from .synthesis_agent import SynthesisAgent
from src.modules.idea_generator.connectors import REGISTRY
from src.modules.idea_generator.storage.vector_store import VectorStore
from src.modules.idea_generator.storage.idea_db import IdeaDatabase
from src.core.ai_handler import AIHandler

_PLAN_PROMPT = """
The user wants to discover ideas on: "{query}"

Generate a JSON object with search terms optimized per platform.
Use both English and relevant terms in other languages where helpful.

{{
  "github":       "...",   // code / project keywords
  "youtube":      "...",   // video / tutorial keywords
  "arxiv":        "...",   // academic / research keywords
  "reddit":       "...",   // community / pain-point keywords
  "producthunt":  "...",   // product / startup keywords
  "indiehackers": "..."    // indie hacker / maker keywords
}}

Output ONLY the JSON object. No prose.
"""

_REFLECT_PROMPT = """
We retrieved search results for the topic "{query}".
Here is a summary of what was found per source:

{summary}

Rate the coverage on a scale 1-10:
- 10 = rich, diverse, cross-source context; ready to synthesize
- 1  = almost no relevant results

Reply with a single integer (1-10) and nothing else.
"""

_EXPAND_PROMPT = """
The initial search for "{query}" returned weak results (coverage score: {score}/10).
Current terms used: {current_terms}

Suggest alternative, broader, or more creative search terms for each platform.
Output the same JSON structure as before. ONLY JSON.
"""


class OrchestratorAgent(BaseAgent):
    name = "orchestrator"

    def __init__(
        self,
        vector_store: VectorStore,
        db: IdeaDatabase,
        ai: AIHandler,
        sources: Optional[List[str]] = None,
        top_k: int = 8,
        analyze_per_source: bool = True,
        max_retries: int = 2,
        coverage_threshold: int = 5,
    ):
        self._vs        = vector_store
        self._db        = db
        self._ai        = ai
        self._sources   = sources or list(REGISTRY.keys())
        self._top_k     = top_k
        self._analyze   = analyze_per_source
        self._max_retry = max_retries
        self._threshold = coverage_threshold

        self._retrievers: Dict[str, RetrieverAgent] = {
            src: RetrieverAgent(src, vector_store, ai, top_k, analyze_per_source)
            for src in self._sources
        }
        self._synthesizer = SynthesisAgent(ai)

    # ── public ────────────────────────────────────────────────────────────────

    async def run(
        self, query: str, context: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Full pipeline. Returns:
          {ideas, rounds, sources_used, coverage_score}
        """
        count = (context or {}).get("count", 10)

        # Step 1: Plan — build per-source search terms
        search_terms = await self._plan(query)

        # Steps 2-4: Retrieve → Reflect → Retry loop
        per_source: List[Dict] = []
        coverage   = 0
        for round_num in range(1, self._max_retry + 1):
            print(f"\n🔄 Retrieval round {round_num}/{self._max_retry}")
            per_source = await self._retrieve_all(search_terms)
            coverage   = await self._reflect(query, per_source)
            print(f"📊 Coverage score: {coverage}/10")

            if coverage >= self._threshold or round_num == self._max_retry:
                break

            print(f"🔁 Coverage too low ({coverage}/10). Expanding query …")
            search_terms = await self._expand(query, coverage, search_terms)

        # Step 5: Synthesize
        print("\n🧠 Synthesizing ideas …")
        result = await self._synthesizer.run(
            query,
            context={"per_source": per_source, "count": count},
        )

        return {
            "ideas":          result.get("ideas", []),
            "rounds":         round_num,
            "sources_used":   result.get("sources_used", 0),
            "coverage_score": coverage,
        }

    # ── private steps ────────────────────────────────────────────────────────

    async def _plan(self, query: str) -> Dict[str, str]:
        """Ask AI to generate per-source search terms."""
        import json
        prompt = _PLAN_PROMPT.format(query=query)
        try:
            raw = await self._ai.generate_response(
                prompt,
                system_instruction="Output ONLY valid JSON. No prose.",
            )
            text = raw.strip()
            if "```" in text:
                text = text.split("```json")[-1].split("```")[0] if "```json" in text \
                       else text.split("```")[1].split("```")[0]
            terms = json.loads(text.strip())
            print(f"📝 Planned search terms: {terms}")
            return terms
        except Exception as e:
            print(f"[Orchestrator] Plan failed ({e}), using original query for all sources")
            return {src: query for src in self._sources}

    async def _retrieve_all(self, terms: Dict[str, str]) -> List[Dict]:
        """Run all retrievers in parallel with their planned search terms."""
        tasks = {
            src: retriever.run(terms.get(src, list(terms.values())[0]))
            for src, retriever in self._retrievers.items()
        }
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)

        per_source = []
        for src, result in zip(tasks.keys(), results):
            if isinstance(result, Exception):
                print(f"[{src}] ❌ {result}")
            else:
                count = result.get("count", 0)
                print(f"[{src}] ✅ {count} items retrieved")
                per_source.append(result)
        return per_source

    async def _reflect(self, query: str, per_source: List[Dict]) -> int:
        """Ask AI to score the coverage quality (1-10)."""
        lines = []
        for r in per_source:
            lines.append(f"- {r['source']}: {r['count']} items found")
        summary = "\n".join(lines) or "No results found."

        prompt = _REFLECT_PROMPT.format(query=query, summary=summary)
        try:
            raw = await self._ai.generate_response(
                prompt,
                system_instruction="Reply with a single integer 1-10. Nothing else.",
            )
            score = int("".join(filter(str.isdigit, raw.strip())) or "5")
            return min(max(score, 1), 10)
        except Exception:
            return 5

    async def _expand(
        self, query: str, score: int, current_terms: Dict[str, str]
    ) -> Dict[str, str]:
        """Ask AI to suggest better search terms after poor coverage."""
        import json
        prompt = _EXPAND_PROMPT.format(
            query=query,
            score=score,
            current_terms=json.dumps(current_terms, ensure_ascii=False),
        )
        try:
            raw  = await self._ai.generate_response(prompt)
            text = raw.strip()
            if "```" in text:
                text = text.split("```json")[-1].split("```")[0] if "```json" in text \
                       else text.split("```")[1].split("```")[0]
            return json.loads(text.strip())
        except Exception as e:
            print(f"[Orchestrator] Expand failed ({e}), keeping current terms")
            return current_terms
