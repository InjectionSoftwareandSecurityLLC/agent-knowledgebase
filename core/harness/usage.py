"""One token-usage format for every agent, whatever its CLI reports.

Each CLI names and counts tokens its own way: some totals include cached tokens and some don't,
some report the whole turn and some one request at a time. Adapters send whatever they get;
`normalize_usage` turns it into this shape, which the chat UI, stored messages, usage counts and
cost estimates all read:

  input_tokens     new input, cache writes included, cached reads excluded
  output_tokens    everything the model wrote, reasoning included
  fresh_tokens     input_tokens + output_tokens (the headline number)
  cached_tokens    input re-read from the provider's cache
  total_tokens     fresh_tokens + cached_tokens
  requests         model requests, when known
  estimated        true when the agent reported nothing and the count is ~4 characters a token
"""
from __future__ import annotations

from typing import Any

KEYS = ("input_tokens", "output_tokens", "cached_tokens", "requests")


def _num(raw: dict, *names: str) -> int | None:
    for name in names:
        try:
            if raw.get(name) is not None:
                return max(0, int(float(raw[name])))
        except (TypeError, ValueError):
            continue
    return None


def _shape(inp: int, out: int, cached: int, requests: int = 0, **extra: Any) -> dict:
    return {
        "input_tokens": inp, "output_tokens": out, "cached_tokens": cached,
        "fresh_tokens": inp + out, "total_tokens": inp + out + cached, "requests": requests, **extra,
    }


def normalize_usage(raw: dict | None) -> dict:
    """Any agent's usage report -> the shared shape. {} when it holds no tokens."""
    if not isinstance(raw, dict):
        return {}
    if "fresh_tokens" in raw:
        return dict(raw)
    cached = _num(raw, "cached_tokens", "cache_read_input_tokens", "cache_read_tokens", "cacheRead", "cached")
    if "input" in raw and "input_tokens" in raw:
        inp = _num(raw, "input") or 0  # Gemini CLI: input_tokens counts cached ones too, `input` doesn't
    else:
        inp = _num(raw, "input_tokens", "input", "prompt_tokens", "inputTokens") or 0
    inp += _num(raw, "cache_creation_input_tokens", "cache_write_tokens", "cacheWrite") or 0
    out = _num(raw, "output_tokens", "output", "completion_tokens", "outputTokens") or 0
    total = _num(raw, "total_tokens", "total", "totalTokens") or 0
    if cached is None:
        # OpenCode replies stored before 2026-12-23: the total holds cached tokens nobody split out.
        cached = max(0, total - inp - out - (_num(raw, "reasoning_tokens") or 0)) if inp or out else 0
    if not inp and not out and not cached:
        if not total:
            return {}
        inp = total
    return _shape(inp, out, cached, _num(raw, "requests") or 0)


def add_usage(items: list[dict]) -> dict:
    """Sum usage reports; estimated if any part is."""
    parts = [n for n in (normalize_usage(i) for i in items) if n]
    if not parts:
        return {}
    out = _shape(*(sum(int(p.get(k) or 0) for p in parts) for k in KEYS))
    if any(p.get("estimated") for p in parts):
        out["estimated"] = True
    return out


def estimate_usage(prompt_chars: int, reply_chars: int) -> dict:
    """For an agent that reports no tokens: ~4 characters a token, marked as an estimate."""
    return _shape(max(0, prompt_chars) // 4, max(0, reply_chars) // 4, 0, 1, estimated=True)


class UsageMeter:
    """Running turn total for a CLI that reports each request (or step) separately.

    `add` replaces an earlier report with the same key, because CLIs repeat them as they stream.
    """

    def __init__(self) -> None:
        self.parts: dict[Any, dict] = {}

    def add(self, key: Any, raw: dict | None) -> dict:
        part = normalize_usage(raw)
        if part:
            part["requests"] = part.get("requests") or 1
            self.parts[key] = part
        return add_usage(list(self.parts.values()))


def chat_usage(messages: list[dict]) -> dict:
    """A whole chat's tokens, with how many of its replies had a count."""
    replies = [m for m in messages if m.get("role") == "assistant" and not (m.get("meta") or {}).get("compacted_summary")]
    counted = [u for u in ((m.get("meta") or {}).get("usage") for m in replies) if normalize_usage(u)]
    return {**add_usage(counted), "replies": len(replies), "replies_counted": len(counted)}
