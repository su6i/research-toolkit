"""
IdeaSynthesizer — public API for the idea_generator module
===========================================================
Wraps the full Multi-Agent RAG pipeline:

  collect() → fetch from connectors → save to SQLite + ChromaDB (hybrid index)
  run()     → OrchestratorAgent (plan → retrieve → reflect → retry → synthesize)

Usage:
    synth = IdeaSynthesizer()
    await synth.collect("seawater agriculture")
    ideas = await synth.run("seawater agriculture", idea_count=10)
"""
import asyncio
from typing import Dict, List, Optional, Any

from src.modules.idea_generator.connectors import REGISTRY, SourceItem
from src.modules.idea_generator.storage.idea_db import IdeaDatabase
from src.modules.idea_generator.storage.vector_store import VectorStore
from src.modules.idea_generator.agents.orchestrator import OrchestratorAgent
from src.core.ai_handler import AIHandler


class IdeaSynthesizer:
    def __init__(
        self,
        db_path: str = "data/ideas.sqlite",
        vector_dir: str = "data/vectors",
    ):
        self.db  = IdeaDatabase(db_path)
        self.vs  = VectorStore(vector_dir)
        self.ai  = AIHandler()

    # ── collect ───────────────────────────────────────────────────────────────

    async def collect(
        self,
        topic: str,
        sources: Optional[List[str]] = None,
        max_per_source: int = 15,
        mode: str = "search",
    ) -> Dict[str, int]:
        """
        Fetch items from connectors → save to SQLite + VectorStore.
        Returns {source: count_saved}.
        """
        active = sources or list(REGISTRY.keys())
        tasks  = {
            name: self._run_connector(name, topic, max_per_source, mode)
            for name in active if name in REGISTRY
        }
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)

        saved: Dict[str, int] = {}
        for name, result in zip(tasks.keys(), results):
            if isinstance(result, Exception):
                print(f"[{name}] ❌ {result}")
                saved[name] = 0
                continue

            items: List[SourceItem] = result
            n_sql = self.db.upsert_many(items)   # SQLite (metadata + filtering)
            n_vec = self.vs.upsert_many(items)   # VectorStore (semantic search)
            saved[name] = n_sql
            print(f"[{name}] ✅ {n_sql} items → SQLite  |  {n_vec} items → VectorStore")

        return saved

    async def _run_connector(
        self, name: str, topic: str, max_results: int, mode: str
    ) -> List[SourceItem]:
        connector = REGISTRY[name]()
        if mode == "trending":
            return await connector.get_trending(topic, max_results)
        return await connector.search(topic, max_results)

    # ── run (full pipeline) ───────────────────────────────────────────────────

    async def run(
        self,
        topic: str,
        idea_count: int = 10,
        sources: Optional[List[str]] = None,
        max_per_source: int = 15,
        mode: str = "search",
        skip_collect: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Full end-to-end Multi-Agent RAG pipeline.

        1. Collect fresh data from connectors (unless skip_collect=True)
        2. OrchestratorAgent:
             plan → retrieve (hybrid BM25+dense+rerank) → reflect → retry → synthesize
        """
        if not skip_collect:
            print(f"\n🔍 Collecting data for: '{topic}' …")
            saved = await self.collect(topic, sources, max_per_source, mode)
            total = sum(saved.values())
            print(f"📦 Total collected: {total}\n")
            if total == 0:
                print("⚠️  No data collected. Check API keys.")
                return []

        orchestrator = OrchestratorAgent(
            vector_store=self.vs,
            db=self.db,
            ai=self.ai,
            sources=sources,
            top_k=8,
            analyze_per_source=True,
            max_retries=2,
            coverage_threshold=5,
        )

        result = await orchestrator.run(topic, context={"count": idea_count})
        return result.get("ideas", [])

    # ── query helpers (direct DB/VS access) ───────────────────────────────────

    def query_top(
        self,
        topic: str,
        source: Optional[str] = None,
        metric: str = "views",
        limit: int = 10,
    ) -> List[Dict]:
        """SQL-based: top N items sorted by a metric."""
        return self.db.query(source=source, search=topic, order_by=metric, limit=limit)

    def semantic_search(
        self,
        query: str,
        source: Optional[str] = None,
        top_k: int = 10,
    ) -> List[Dict]:
        """Vector-based: semantic similarity search across the stored corpus."""
        return self.vs.search(query, source=source, top_k=top_k)

    def db_stats(self) -> List[Dict]:
        return self.db.stats()

    def vector_stats(self) -> Dict[str, int]:
        return self.vs.stats()
