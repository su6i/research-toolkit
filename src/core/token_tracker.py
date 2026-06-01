"""
Session token tracker — counts LLM tokens consumed since server start.
Thread-safe global counter. Resets on server restart or manual reset.

Pricing (USD per 1M tokens, as of June 2026):
  DeepSeek V3:        $0.27 input  / $1.10 output
  Gemini 2.0 Flash:   $0.075 input / $0.30 output
  Gemini Flash Lite:  $0.038 input / $0.15 output
  Local (Gemma):      free
"""
import threading
import time
from typing import Dict

_PRICING: Dict[str, Dict[str, float]] = {
    "deepseek":         {"input": 0.27,   "output": 1.10},
    "gemini-flash":     {"input": 0.075,  "output": 0.30},
    "gemini-flash-lite":{"input": 0.0375, "output": 0.15},
    "gemma":            {"input": 0.0,    "output": 0.0},
}

_lock = threading.Lock()
_stats = {
    "prompt_tokens":     0,
    "completion_tokens": 0,
    "calls":             0,
    "cost_usd":          0.0,
    "by_model":          {},   # model → {prompt, completion, cost}
    "started_at":        time.time(),
    "last_call_at":      None,
}


def record(model: str, prompt_tokens: int, completion_tokens: int) -> None:
    pricing = _PRICING.get(model, {"input": 0.5, "output": 1.5})
    cost = (
        prompt_tokens     * pricing["input"] +
        completion_tokens * pricing["output"]
    ) / 1_000_000

    with _lock:
        _stats["prompt_tokens"]     += prompt_tokens
        _stats["completion_tokens"] += completion_tokens
        _stats["calls"]             += 1
        _stats["cost_usd"]          += cost
        _stats["last_call_at"]       = time.time()

        m = _stats["by_model"].setdefault(model, {"prompt": 0, "completion": 0, "cost": 0.0, "calls": 0})
        m["prompt"]     += prompt_tokens
        m["completion"] += completion_tokens
        m["cost"]       += cost
        m["calls"]      += 1


def get_stats() -> dict:
    with _lock:
        total = _stats["prompt_tokens"] + _stats["completion_tokens"]
        return {
            "prompt_tokens":     _stats["prompt_tokens"],
            "completion_tokens": _stats["completion_tokens"],
            "total_tokens":      total,
            "calls":             _stats["calls"],
            "cost_usd":          round(_stats["cost_usd"], 6),
            "cost_display":      f"${_stats['cost_usd']:.4f}",
            "by_model":          dict(_stats["by_model"]),
            "started_at":        _stats["started_at"],
            "last_call_at":      _stats["last_call_at"],
        }


def reset() -> None:
    with _lock:
        _stats["prompt_tokens"]     = 0
        _stats["completion_tokens"] = 0
        _stats["calls"]             = 0
        _stats["cost_usd"]          = 0.0
        _stats["by_model"]          = {}
        _stats["started_at"]        = time.time()
        _stats["last_call_at"]      = None
