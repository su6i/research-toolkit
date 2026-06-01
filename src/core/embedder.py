"""
Local semantic embedder — sentence-transformers, runs on CPU, no API key.
Model: all-MiniLM-L6-v2 (~80MB) — fast, good for academic text matching.

Usage:
  embed(texts)                    → np.ndarray shape (N, 384)
  cosine_similarity(a, b)        → float
  rank_by_similarity(query, candidates) → sorted indices
"""
import numpy as np
from functools import lru_cache
from typing import List, Optional

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_EMBEDDING_DIM = 384


@lru_cache(maxsize=1)
def _model():
    """Lazy-load model — only when semantic mode first used."""
    from sentence_transformers import SentenceTransformer
    print(f"   [Embedder] Loading {MODEL_NAME}...")
    m = SentenceTransformer(MODEL_NAME)
    print(f"   [Embedder] Model ready")
    return m


def embed(texts: List[str], batch_size: int = 64) -> np.ndarray:
    """Encode texts → float32 embeddings, shape (N, 384)."""
    if not texts:
        return np.zeros((0, _EMBEDDING_DIM), dtype=np.float32)
    cleaned = [t[:512] if t else "" for t in texts]
    vecs = _model().encode(cleaned, batch_size=batch_size, show_progress_bar=False)
    return vecs.astype(np.float32)


def embed_one(text: str) -> np.ndarray:
    """Encode a single text → float32 vector, shape (384,)."""
    return embed([text])[0]


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors."""
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def to_bytes(vec: np.ndarray) -> bytes:
    return vec.astype(np.float32).tobytes()


def from_bytes(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


def is_available() -> bool:
    try:
        import sentence_transformers  # noqa
        return True
    except ImportError:
        return False
