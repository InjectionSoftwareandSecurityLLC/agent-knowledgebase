"""Per-turn cheap/main model routing inside the LiveKit pipeline."""
import time

from livekit.agents import llm
from livekit.plugins import google

from .config import Config
from . import usage
from .routing import route_model

# A spoken answer that hasn't started in 3.5 s is handed to the next free-tier Gemini model.
ATTEMPT_TIMEOUT_S = 3.5
# When a model times out or errors during a turn, skip it for 90 s so multi-step tool calls
# (search -> summarize) don't waste another timeout hitting the same hanging model.
FAIL_COOLDOWN_S = 90.0


def _last_user_text(chat_ctx) -> str:
    for item in reversed(chat_ctx.items):
        if getattr(item, "role", None) == "user":
            return getattr(item, "text_content", "") or ""
    return ""


def _has_tool_calls(chat_ctx) -> bool:
    """True when chat_ctx is mid-tool-loop (contains function_call / function_call_output items)."""
    for item in reversed(chat_ctx.items):
        itype = getattr(item, "type", "")
        if itype in ("function_call", "function_call_output"):
            return True
        if getattr(item, "role", None) == "user":
            # Stop at the start of the current user turn.
            return False
    return False


class RoutedLLM(llm.LLM):
    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self._cfg = cfg
        self._models: dict[str, google.LLM] = {}
        self._chains: dict[tuple[str, ...], llm.FallbackAdapter] = {}
        self._cool_until: dict[str, float] = {}
        self._last_ok_model: str = ""

    def _model(self, name: str) -> google.LLM:
        if name not in self._models:
            inst = google.LLM(model=name, api_key=self._cfg.google_api_key)
            usage.attach(inst, name)  # General's Gemini requests, counted per day
            inst.on("metrics_collected", lambda _m, n=name: setattr(self, "_last_ok_model", n))
            self._models[name] = inst
        return self._models[name]

    def _ordered_candidates(self, first: str) -> list[str]:
        """Build the ordered fallback chain starting from `first`, skipping models already
        marked used_up for the day and pushing cooling-down models to the back."""
        pool = self._cfg.gemini_pool()
        base = list(dict.fromkeys([first] + [m for m in pool if m != first]))
        # Exclude models exhausted for today unless EVERY model in the pool is exhausted.
        live = [m for m in base if not usage.used_up(m)]
        if not live:
            return base
        ready = [m for m in live if self._healthy(m)]
        cooling = [m for m in live if not self._healthy(m)]
        return ready + cooling

    def _chain(self, first: str, ordered: list[str] | None = None) -> llm.FallbackAdapter:
        """FallbackAdapter over the active free-tier Gemini models. Each model has its own
        free-tier quota bucket, so a 429 (daily or RPM), 503 overload, or timeout immediately
        falls through to the next healthy Gemini model without retrying a dead one."""
        names = tuple(ordered if ordered is not None else self._ordered_candidates(first))
        if names not in self._chains:
            chain = llm.FallbackAdapter(
                [self._model(n) for n in names],
                attempt_timeout=ATTEMPT_TIMEOUT_S,
                first_token_timeout=ATTEMPT_TIMEOUT_S,
                max_retry_per_llm=0,
                sticky=True,
            )

            @chain.on("llm_availability_changed")
            def _avail(ev):
                m = getattr(ev.llm, "model", "")
                if not m:
                    return
                if ev.available:
                    self._cool_until.pop(m, None)
                    return
                remaining = usage.cooldown_remaining(m)
                if remaining <= 0.0:
                    usage.record(m, False, "timeout")
                    remaining = usage.cooldown_remaining(m)
                    if remaining <= 0.0:
                        remaining = FAIL_COOLDOWN_S
                self._cool_until[m] = time.monotonic() + remaining

            self._chains[names] = chain
        return self._chains[names]

    def _healthy(self, name: str) -> bool:
        if usage.used_up(name):
            return False
        if time.monotonic() < self._cool_until.get(name, 0.0):
            return False
        if usage.cooldown_remaining(name) > 0.0:
            return False
        return True

    def chat(self, *, chat_ctx, **kwargs):
        # Mid-tool-loop: stick with the model that emitted the function_call so Gemini 3.x
        # thinking models never reject a non-thinking model's call with HTTP 400 thought_signature.
        if _has_tool_calls(chat_ctx) and self._last_ok_model and self._healthy(self._last_ok_model):
            preferred = self._last_ok_model
        else:
            preferred = route_model(_last_user_text(chat_ctx), self._cfg)
        ordered = self._ordered_candidates(preferred)
        return self._chain(ordered[0], ordered=ordered).chat(chat_ctx=chat_ctx, **kwargs)


class BridgeLLM(llm.LLM):
    """Placeholder LLM for sessions whose replies all come from the harness bridge.

    AgentSession skips replying when it has no LLM at all, so the local engine (and the cloud
    engine without a Gemini key) carry this one. HermesAgent.llm_node never calls it.
    """

    @property
    def model(self) -> str:
        return "kb-harness-bridge"

    @property
    def provider(self) -> str:
        return "kb-harness"

    def chat(self, *, chat_ctx, **kwargs):
        raise RuntimeError("General questions need the cloud engine with a Gemini key.")
