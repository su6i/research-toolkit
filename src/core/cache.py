"""
Simple disk-based HTTP response cache with TTL.
Stored in ~/.cache/research-toolkit/ as JSON files keyed by URL+params hash.
"""
import hashlib
import json
import os
import time
from typing import Any, Optional


_CACHE_DIR = os.path.expanduser(
    os.getenv("RESEARCH_TOOLKIT_CACHE_DIR", "~/.cache/research-toolkit")
)

_DEFAULT_TTL = {
    "export.arxiv.org": 6 * 3600,    # 6 hours
    "dblp.org":         24 * 3600,   # 24 hours
    "api.crossref.org": 72 * 3600,   # 72 hours
    "api.semanticscholar.org": 24 * 3600,
}


def _cache_key(url: str, params: Optional[dict]) -> str:
    raw = url + json.dumps(params or {}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _cache_path(key: str) -> str:
    os.makedirs(_CACHE_DIR, exist_ok=True)
    return os.path.join(_CACHE_DIR, f"{key}.json")


def _ttl_for(url: str) -> int:
    from urllib.parse import urlparse
    host = urlparse(url).netloc
    return _DEFAULT_TTL.get(host, 3600)


def get(url: str, params: Optional[dict] = None) -> Optional[Any]:
    """Return cached value if fresh, else None."""
    key = _cache_key(url, params)
    path = _cache_path(key)
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            entry = json.load(f)
        if time.time() - entry["ts"] < entry["ttl"]:
            return entry["data"]
    except Exception:
        pass
    return None


def set(url: str, params: Optional[dict], data: Any) -> None:
    """Store data in cache."""
    key = _cache_key(url, params)
    path = _cache_path(key)
    try:
        with open(path, "w") as f:
            json.dump({"ts": time.time(), "ttl": _ttl_for(url), "data": data}, f)
    except Exception:
        pass


def clear(url: str = "", params: Optional[dict] = None) -> int:
    """Clear cache entries. If url given, clears only that entry. Returns count deleted."""
    if url:
        path = _cache_path(_cache_key(url, params))
        if os.path.exists(path):
            os.remove(path)
            return 1
        return 0
    # Clear all
    count = 0
    if os.path.isdir(_CACHE_DIR):
        for f in os.listdir(_CACHE_DIR):
            if f.endswith(".json"):
                os.remove(os.path.join(_CACHE_DIR, f))
                count += 1
    return count
