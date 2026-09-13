"""
VectorStore — Hybrid Search (Dense + BM25 + RRF + Reranker)
============================================================

Pipeline per query:
  1. Dense search  : ChromaDB cosine similarity (semantic)
  2. Sparse search : BM25 keyword matching (exact terms)
  3. RRF fusion    : Reciprocal Rank Fusion merges both ranked lists
  4. Reranker      : cross-encoder re-scores fused top-N

Multilingual: paraphrase-multilingual-MiniLM-L12-v2 maps
  queries in any language to the same vector neighborhood,
  e.g. a Farsi query finds English papers and vice versa.
"""
import json
import logging
import os
import pickle
from typing import List, Optional, Dict, Any, Tuple

# Suppress noisy HuggingFace / sentence-transformers startup messages
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
logging.getLogger("sentence_transformers").setLevel(logging.ERROR)
# chromadb 0.6.3 ships a posthog telemetry call whose positional-arg signature
# no longer matches the installed posthog SDK (posthog>=3 changed capture() to
# keyword-only args past `event`), so every run logs a caught TypeError as
# "Failed to send telemetry event ...". Settings(anonymized_telemetry=False)
# (set below, on PersistentClient) only opts out of data collection — it does
# not stop the broken call from firing — so silence the specific logger too.
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TQDM_DISABLE", "1")

from src.modules.idea_generator.connectors.base import SourceItem


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _rrf(ranked_lists: List[List[Tuple[str, float]]], k: int = 60) -> List[Tuple[str, float]]:
    """
    Reciprocal Rank Fusion.
    ranked_lists: each list is [(doc_id, score), ...] sorted best-first.
    Returns merged list sorted best-first.
    """
    scores: Dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, (doc_id, _) in enumerate(ranked):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


# ─────────────────────────────────────────────────────────────────────────────
# VectorStore
# ─────────────────────────────────────────────────────────────────────────────

class VectorStore:
    COLLECTION = "ideas"

    def __init__(self, persist_dir: str = "data/vectors"):
        import chromadb
        from chromadb.config import Settings
        from sentence_transformers import SentenceTransformer, CrossEncoder

        os.makedirs(persist_dir, exist_ok=True)
        self._persist_dir = persist_dir
        self._bm25_path   = os.path.join(persist_dir, "bm25_corpus.pkl")

        # ChromaDB — dense/semantic search
        self._client = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(anonymized_telemetry=False),
        )
        try:
            self._col = self._client.get_or_create_collection(
                name=self.COLLECTION,
                metadata={"hnsw:space": "cosine"},
            )
        except (KeyError, ValueError) as error:
            self._col = self._repair_pre_06_collection_config(persist_dir, error)

        # Bi-encoder: multilingual (Persian + English in the same vector space)
        self._encoder = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")

        # Cross-encoder reranker (mono-language but effective after fusion)
        self._reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=512)

        # BM25 corpus: {doc_id: tokenized_text}  — persisted as pickle
        self._corpus: Dict[str, List[str]] = self._load_corpus()

    # ── pre-0.6 config self-repair ──────────────────────────────────────────────

    def _repair_pre_06_collection_config(self, persist_dir: str, original_error: Exception):
        """
        chromadb <0.6 wrote collections.config_json_str = '{}'. chromadb 0.6's
        migration path reads json_map['_type'] with no fallback, raising a bare
        KeyError (or ValueError depending on version) out of get_or_create_collection.

        Repair in place: back up the sqlite file, rewrite the offending row with a
        valid CollectionConfigurationInternal built from the collection's REAL HNSW
        space (read from collection_metadata — never hardcoded to cosine), then
        retry once. Never deletes or recreates the store. If the retry still fails,
        raises with the backup path named so the vectors can be restored by hand.
        """
        import shutil
        import sqlite3
        from datetime import datetime as _dt
        from chromadb.api.configuration import (
            CollectionConfigurationInternal,
            ConfigurationParameter,
            HNSWConfigurationInternal,
        )

        db_path = os.path.join(persist_dir, "chroma.sqlite3")
        if not os.path.exists(db_path):
            raise original_error

        backup_path = f"{db_path}.bak-{_dt.now():%Y%m%d%H%M%S}"
        shutil.copy2(db_path, backup_path)

        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT id FROM collections WHERE name = ?", (self.COLLECTION,))
            row = cur.fetchone()
            if row is None:
                raise original_error
            collection_id = row[0]

            cur.execute(
                "SELECT str_value FROM collection_metadata WHERE collection_id = ? AND key = ?",
                (collection_id, "hnsw:space"),
            )
            meta_row = cur.fetchone()
            space = meta_row[0] if meta_row and meta_row[0] else "l2"

            hnsw_config = HNSWConfigurationInternal(
                parameters=[ConfigurationParameter(name="space", value=space)]
            )
            new_config = CollectionConfigurationInternal(
                parameters=[ConfigurationParameter(name="hnsw_configuration", value=hnsw_config)]
            )
            cur.execute(
                "UPDATE collections SET config_json_str = ? WHERE id = ?",
                (new_config.to_json_str(), collection_id),
            )
            conn.commit()
        finally:
            conn.close()

        logging.getLogger(__name__).warning(
            "VectorStore: migrated pre-0.6 chromadb collection config for %r "
            "(hnsw space=%s); backup saved to %s",
            self.COLLECTION, space, backup_path,
        )

        try:
            return self._client.get_or_create_collection(
                name=self.COLLECTION,
                metadata={"hnsw:space": space},
            )
        except (KeyError, ValueError) as retry_error:
            raise RuntimeError(
                f"VectorStore: self-repair of chromadb collection config failed on "
                f"retry ({retry_error!r}); a pre-repair backup is at {backup_path}. "
                f"Original error: {original_error!r}"
            ) from retry_error

    # ── persistence ───────────────────────────────────────────────────────────

    def _load_corpus(self) -> Dict[str, List[str]]:
        if os.path.exists(self._bm25_path):
            with open(self._bm25_path, "rb") as f:
                return pickle.load(f)
        return {}

    def _save_corpus(self):
        with open(self._bm25_path, "wb") as f:
            pickle.dump(self._corpus, f)

    def _build_bm25(self):
        from rank_bm25 import BM25Okapi
        if not self._corpus:
            return None, []
        ids    = list(self._corpus.keys())
        tokens = [self._corpus[i] for i in ids]
        return BM25Okapi(tokens), ids

    # ── item helpers ──────────────────────────────────────────────────────────

    def _item_text(self, item: SourceItem) -> str:
        parts = [item.title, item.description]
        if item.tags:
            parts.append(" ".join(item.tags))
        if item.full_text:
            parts.append(item.full_text[:400])
        return " ".join(p for p in parts if p).strip()

    def _item_metadata(self, item: SourceItem) -> Dict[str, Any]:
        return {
            "source":       item.source,
            "source_id":    item.source_id,
            "title":        item.title[:500],
            "url":          item.url,
            "author":       item.author[:200],
            "views":        item.views,
            "likes":        item.likes,
            "stars":        item.stars,
            "forks":        item.forks,
            "citations":    item.citations,
            "comments":     item.comments,
            "tags":         json.dumps(item.tags, ensure_ascii=False),
            "search_query": item.search_query,
            "published_at": item.published_at.isoformat() if item.published_at else "",
        }

    # ── write ─────────────────────────────────────────────────────────────────

    def upsert_many(self, items: List[SourceItem]) -> int:
        if not items:
            return 0

        ids, texts, metas, tokens_list = [], [], [], []
        for item in items:
            text = self._item_text(item)
            if not text:
                continue
            doc_id = f"{item.source}::{item.source_id}"
            ids.append(doc_id)
            texts.append(text)
            metas.append(self._item_metadata(item))
            tokens_list.append(text.lower().split())

        if not ids:
            return 0

        # Dense upsert
        embeddings = self._encoder.encode(texts, show_progress_bar=False).tolist()
        self._col.upsert(ids=ids, embeddings=embeddings, documents=texts, metadatas=metas)

        # BM25 corpus update
        for doc_id, tokens in zip(ids, tokens_list):
            self._corpus[doc_id] = tokens
        self._save_corpus()

        return len(ids)

    # ── hybrid search ─────────────────────────────────────────────────────────

    def search(
        self,
        query: str,
        source: Optional[str] = None,
        top_k: int = 10,
        rrf_k: int = 60,
        rerank: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Hybrid search: Dense + BM25 → RRF → cross-encoder rerank.
        Returns list of dicts sorted by relevance (best first).
        """
        total = self._col.count()
        if total == 0:
            return []

        fetch_n = min(top_k * 3, total)
        where   = {"source": source} if source else None

        # 1. Dense search (ChromaDB)
        q_emb     = self._encoder.encode(query, show_progress_bar=False).tolist()
        try:
            dense_res = self._col.query(
                query_embeddings=[q_emb],
                n_results=fetch_n,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as e:
            print(f"[VectorStore] dense search error: {e}")
            dense_res = {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

        dense_ids  = dense_res["ids"][0]
        dense_docs = {did: (doc, meta) for did, doc, meta in zip(
            dense_ids, dense_res["documents"][0], dense_res["metadatas"][0]
        )}
        dense_rank = [(did, 1 - dist)
                      for did, dist in zip(dense_ids, dense_res["distances"][0])]

        # 2. BM25 search
        bm25_rank: List[Tuple[str, float]] = []
        bm25, corpus_ids = self._build_bm25()
        if bm25 and corpus_ids:
            q_tokens = query.lower().split()
            scores   = bm25.get_scores(q_tokens)
            bm25_hits = sorted(zip(corpus_ids, scores.tolist()), key=lambda x: x[1], reverse=True)
            # Filter by source if needed
            if source:
                bm25_hits = [(did, s) for did, s in bm25_hits if did.startswith(f"{source}::")]
            bm25_rank = bm25_hits[:fetch_n]

        # 3. RRF fusion
        fused = _rrf([dense_rank, bm25_rank], k=rrf_k)[:top_k * 2]

        # Collect unique doc metadata
        all_meta: Dict[str, Dict] = {}
        for did, doc, meta in zip(
            dense_ids, dense_res["documents"][0], dense_res["metadatas"][0]
        ):
            all_meta[did] = {"document": doc, **meta}

        # For BM25-only hits fetch from ChromaDB
        bm25_only = [did for did, _ in fused if did not in all_meta]
        if bm25_only:
            try:
                fetched = self._col.get(ids=bm25_only, include=["documents", "metadatas"])
                for did, doc, meta in zip(
                    fetched["ids"], fetched["documents"], fetched["metadatas"]
                ):
                    all_meta[did] = {"document": doc, **meta}
            except Exception:
                pass

        candidates = [(did, score) for did, score in fused if did in all_meta][:top_k * 2]

        # 4. Cross-encoder rerank
        if rerank and len(candidates) > 1:
            pairs  = [(query, all_meta[did]["document"]) for did, _ in candidates]
            scores = self._reranker.predict(pairs, show_progress_bar=False).tolist()
            candidates = sorted(
                zip([did for did, _ in candidates], scores),
                key=lambda x: x[1], reverse=True,
            )

        # 5. Build output
        results = []
        for did, score in candidates[:top_k]:
            meta = all_meta.get(did, {})
            entry = {
                "id":    did,
                "score": round(float(score), 4),
                **{k: v for k, v in meta.items() if k != "document"},
            }
            entry["tags"] = json.loads(entry.get("tags", "[]"))
            results.append(entry)

        return results

    # ── stats ─────────────────────────────────────────────────────────────────

    def count(self, source: Optional[str] = None) -> int:
        if not source:
            return self._col.count()
        try:
            r = self._col.get(where={"source": source}, include=[])
            return len(r["ids"])
        except Exception:
            return 0

    def stats(self) -> Dict[str, int]:
        from src.modules.idea_generator.connectors import REGISTRY
        return {src: self.count(src) for src in REGISTRY}
