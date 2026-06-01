"""
RetrieverAgent
==============
One instance per source. Responsibilities:
  1. Hybrid search (BM25 + ChromaDB → RRF → reranker) in the VectorStore
     scoped to its own source.
  2. AI mini-analysis: what are the key patterns / pain-points in the results?
     This analysis feeds the OrchestratorAgent's reflection step.
"""
from typing import Any, Dict, List, Optional

from .base_agent import BaseAgent
from src.modules.idea_generator.storage.vector_store import VectorStore
from src.core.ai_handler import AIHandler

_ANALYZE_PROMPT = """
You are a {source} specialist. Below are the top search results for the query "{query}".

{items_text}

In exactly 4 bullet points identify:
• Key trends or signals you see
• Unsolved problems or gaps in current solutions
• The 1-2 most impactful results and why
• One unexpected or surprising finding

Be concise. Each bullet: one sentence max.
"""


class RetrieverAgent(BaseAgent):
    def __init__(
        self,
        source: str,
        vector_store: VectorStore,
        ai: AIHandler,
        top_k: int = 8,
        analyze: bool = True,
    ):
        self.name         = f"{source}_retriever"
        self.source       = source
        self._vs          = vector_store
        self._ai          = ai
        self._top_k       = top_k
        self._do_analyze  = analyze

    async def run(
        self, query: str, context: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Returns:
          source, items (list of dicts), analysis (str), count (int)
        """
        items = self._vs.search(query, source=self.source, top_k=self._top_k)

        analysis = ""
        if self._do_analyze and items:
            analysis = await self._analyze(query, items)

        return {
            "source":   self.source,
            "items":    items,
            "analysis": analysis,
            "count":    len(items),
        }

    async def _analyze(self, query: str, items: List[Dict]) -> str:
        lines = []
        for item in items[:6]:
            title  = item.get("title", "")[:80]
            desc   = (item.get("description") or "")[:120]
            engage = self._engagement(item)
            lines.append(f"• {title} ({engage})\n  {desc}")

        items_text = "\n".join(lines)
        prompt = _ANALYZE_PROMPT.format(
            source=self.source.upper(),
            query=query,
            items_text=items_text,
        )
        try:
            return await self._ai.generate_response(
                prompt,
                system_instruction=(
                    f"You are a {self.source} domain expert. "
                    "Respond with exactly 4 concise bullet points."
                ),
            )
        except Exception as e:
            return f"[analysis error: {e}]"

    @staticmethod
    def _engagement(item: Dict) -> str:
        parts = []
        if item.get("views"):    parts.append(f"{item['views']:,}v")
        if item.get("likes"):    parts.append(f"{item['likes']:,}♥")
        if item.get("stars"):    parts.append(f"⭐{item['stars']:,}")
        if item.get("citations"):parts.append(f"📚{item['citations']:,}")
        return " ".join(parts) or "—"
