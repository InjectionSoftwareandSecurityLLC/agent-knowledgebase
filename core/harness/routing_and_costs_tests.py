"""Unit & integration tests for routing combos, Neon->Fable fallback hardening,
cost-at-list-price accounting, unified subagent dispatch, and parity gates."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[2]
if str(KB_ROOT) not in sys.path:
    sys.path.insert(0, str(KB_ROOT))

from core.harness.adapters.base import DELEGATION_PROMPT
from core.harness.capabilities import verify_parity
from core.harness.combos import (
    DEFAULT_COMBOS,
    get_combos,
    normalize_entries,
    resolve_combo,
)
from core.harness.costs import estimate_cost, load_pricing, lookup_price, summarize_costs
from core.harness.quota import is_option_eligible, pick_fallback, rank_options
from core.harness.store import SessionStore
from core.harness.subagent import dispatch_subagent


def _mock_detected_and_quotas():
    detected = [
        {
            "id": "agy",
            "display_name": "Antigravity",
            "available": True,
            "models": [
                {"id": "gemini-4-neon-medium", "label": "Gemini 4 Neon (Medium)"},
                {"id": "gemini-4-carbon-medium", "label": "Gemini 4 Carbon (Medium)"},
            ],
        },
        {
            "id": "claude",
            "display_name": "Claude Code",
            "available": True,
            "models": [
                {"id": "claude-fable-5-2", "label": "Claude Fable 5.2", "billing": "usage_credits"},
                {"id": "sonnet", "label": "Claude Sonnet 5.5"},
                {"id": "haiku", "label": "Claude Haiku 5.5"},
            ],
        },
        {
            "id": "opencode",
            "display_name": "OpenCode",
            "available": True,
            "models": [
                {"id": "opencode/big-pickle", "label": "Big Pickle"},
            ],
        },
    ]
    quotas = {
        "agy": {
            "auth_ready": True,
            "source": "live",
            "model_quota": {
                "gemini-4-neon-medium": {"remaining": 0.0, "status": "exhausted", "reset_eta": "in 25m"},
                "gemini-4-carbon-medium": {"remaining": 0.85, "status": "ok"},
            },
        },
        "claude": {
            "auth_ready": True,
            "source": "live",
            "model_quota": {
                # Fable reports no window ("unknown"/"ok") even when usage credits are depleted!
                "claude-fable-5-2": {"billing": "usage_credits", "status": "ok"},
                "sonnet": {"remaining": 0.72, "status": "ok"},
                "haiku": {"remaining": 0.90, "status": "ok"},
            },
        },
        "opencode": {
            "auth_ready": True,
            "source": "free",
            "default_status": "free",
            "model_quota": {
                "opencode/big-pickle": {"status": "free"},
            },
        },
    }
    return detected, quotas


class Phase5Tests(unittest.TestCase):
    def test_neon_never_falls_back_to_fable(self):
        detected, quotas = _mock_detected_and_quotas()
        eligible, _, _ = rank_options(detected, quotas, None, "best", include_skipped=True)
        # Fable IS present in include_skipped=True with the highest score (98),
        # which is what caused the original bug.
        self.assertTrue(any(o["model"] == "claude-fable-5-2" for o in eligible))

        # 1) Direct pick_fallback MUST NOT pick Fable.
        fb = pick_fallback(eligible, "knowledge", {("agy", "gemini-4-neon-medium"), ("agy", "*")})
        self.assertIsNotNone(fb)
        self.assertNotEqual(fb["model"], "claude-fable-5-2")
        self.assertEqual((fb["adapter"], fb["model"]), ("claude", "sonnet"))

        # 2) Even if someone puts Fable in a combo without explicit allow_usage_credits,
        # it is skipped with a clear reason.
        combos = {"custom": normalize_entries(["claude/claude-fable-5-2", "agy/gemini-4-carbon-medium"])}
        res = resolve_combo("custom", combos, eligible)
        self.assertEqual(res["source"], "combo")
        self.assertEqual(res["picked"]["model"], "gemini-4-carbon-medium")
        self.assertEqual(res["trace"][0]["status"], "skipped")
        self.assertIn("usage credits", res["trace"][0]["reason"])

    def test_eligibility_gate_blocks_all_bad_states(self):
        base = {"adapter": "claude", "model": "sonnet", "status": "ok", "remaining": 0.5, "tier": "strong", "auto_eligible": True}
        ok, _ = is_option_eligible(base)
        self.assertTrue(ok)

        for bad_status in ("exhausted", "busy", "unauthenticated", "free-tier", "key-unknown"):
            ok, reason = is_option_eligible({**base, "status": bad_status})
            self.assertFalse(ok)
            self.assertIn(bad_status, reason)

        ok, reason = is_option_eligible({**base, "remaining": 0.0})
        self.assertFalse(ok)
        self.assertIn("0%", reason)

        ok, reason = is_option_eligible({**base, "adapter_veto": True})
        self.assertFalse(ok)
        self.assertIn("veto", reason)

        ok, reason = is_option_eligible(base, cooled=lambda a, m: True)
        self.assertFalse(ok)
        self.assertIn("cooldown", reason)

    def test_combo_walk_and_rank_fallback(self):
        detected, quotas = _mock_detected_and_quotas()
        eligible, _, _ = rank_options(detected, quotas, None, "best", include_skipped=True)
        combos = get_combos({"combos": {"code": ["agy/gemini-4-neon-medium", "claude/sonnet"]}})
        # Neon is exhausted -> walks to claude/sonnet
        res = resolve_combo("code", combos, eligible)
        self.assertEqual(res["source"], "combo")
        self.assertEqual((res["picked"]["adapter"], res["picked"]["model"]), ("claude", "sonnet"))
        self.assertEqual(res["trace"][0]["status"], "skipped")
        self.assertEqual(res["trace"][1]["status"], "picked")

        # If claude is also excluded, falls back to rank_options -> agy/gemini-4-carbon-medium
        res2 = resolve_combo("code", combos, eligible, exclude={("claude", "*")})
        self.assertEqual(res2["source"], "rank_fallback")
        self.assertEqual((res2["picked"]["adapter"], res2["picked"]["model"]), ("agy", "gemini-4-carbon-medium"))

    def test_pricing_and_cost_rollups(self):
        pricing = load_pricing()
        self.assertGreater(len(pricing.get("families") or {}), 10)

        # Free model -> $0
        free_est = estimate_cost("opencode", "opencode/big-pickle", input_tokens=500_000, output_tokens=100_000)
        self.assertEqual(free_est["list_usd"], 0.0)
        self.assertEqual(free_est["billing_class"], "free")

        # Claude Sonnet 4.6: $3/1M in + $15/1M out + $0.30/1M cached
        sonnet_est = estimate_cost(
            "claude", "claude-sonnet-4-6",
            input_tokens=1_000_000, output_tokens=100_000, cached_tokens=1_000_000,
        )
        self.assertAlmostEqual(sonnet_est["list_usd"], 3.0 + 1.5 + 0.3, places=4)
        self.assertEqual(sonnet_est["metered_usd"], 0.0)
        self.assertFalse(sonnet_est["estimated"])

        # Fallback estimate when only total_tokens is reported
        tot_est = estimate_cost("agy", "gemini-4-neon-medium", total_tokens=100_000)
        self.assertTrue(tot_est["estimated"])
        self.assertGreater(tot_est["list_usd"], 0.0)

        # Full summarize_costs over temp config_dir + DB
        with tempfile.TemporaryDirectory() as td:
            tpath = Path(td)
            today = dt.date.today().isoformat()
            usage = {
                today: {
                    "claude:sonnet": {"turns": 3, "requests": 3, "input": 100_000, "output": 20_000, "tokens": 120_000},
                    "opencode:opencode/big-pickle": {"turns": 5, "requests": 5, "input": 50_000, "output": 10_000, "tokens": 60_000},
                }
            }
            (tpath / "model_usage.json").write_text(json.dumps(usage), encoding="utf-8")
            db_path = tpath / "harness.db"
            st = SessionStore(db_path)
            sess = st.create_session("Cost test chat", "kb", "claude", "sonnet")
            st.add_message(sess["id"], "assistant", "Done.", meta={"usage": {"input_tokens": 50_000, "output_tokens": 10_000}})

            summary = summarize_costs(tpath, db_path=db_path, days=30)
            self.assertAlmostEqual(summary["windows"]["today"]["list_usd"], 0.6, places=4)
            self.assertEqual(summary["windows"]["today"]["metered_usd"], 0.0)
            self.assertEqual(len(summary["by_model"]), 2)
            self.assertEqual(len(summary["by_session"]), 1)
            self.assertEqual(summary["by_session"][0]["title"], "Cost test chat")

    def test_parity_contract_and_subagent_dispatch(self):
        parity = verify_parity(KB_ROOT)
        self.assertTrue(parity["ok"], f"Parity failed: missing={parity['missing_assets']}, gaps={parity['gaps']}")
        self.assertIn("subagent_dispatch", parity["capabilities"])
        self.assertIn("routing_combos", parity["capabilities"])
        self.assertIn("cost_accounting", parity["capabilities"])
        self.assertIn("kb-tool delegate", DELEGATION_PROMPT)
        self.assertIn("kb_delegate", DELEGATION_PROMPT)

        # Depth guard prevents infinite subagent recursion
        old = os.environ.get("KB_SUBAGENT_DEPTH")
        try:
            os.environ["KB_SUBAGENT_DEPTH"] = "2"
            res = asyncio.run(dispatch_subagent("ping", dry_run=False))
            self.assertFalse(res["ok"])
            self.assertIn("nesting limit", res["error"])
        finally:
            if old is None:
                os.environ.pop("KB_SUBAGENT_DEPTH", None)
            else:
                os.environ["KB_SUBAGENT_DEPTH"] = old

        # Real RunRequest construction & streaming with a mock adapter
        from core.harness.adapters.base import StreamEvent

        class _FakeAdapter:
            id = "fake"
            def detect(self, override_path=None):
                return {"id": "fake", "available": True, "models": [{"id": "fake-fast", "label": "Fake Fast"}]}
            def get_quota(self, override_path=None):
                return {"adapter": "fake", "auth_ready": True, "source": "free", "default_status": "free", "model_quota": {}}
            async def stream(self, req, cancel_event):
                assert req.session_id.startswith("subagent-")
                assert req.allow_push is False
                assert req.kb_root
                yield StreamEvent(type="delta", text="OK")
                yield StreamEvent(type="done", text="", data={"usage": {"input_tokens": 100, "output_tokens": 5}})

        class _FakeRegistry:
            def __init__(self):
                self._a = _FakeAdapter()
            def detect_all(self, overrides=None):
                return [self._a.detect()]
            def get(self, aid):
                return self._a if aid == "fake" else None

        with tempfile.TemporaryDirectory() as td:
            res_ok = asyncio.run(dispatch_subagent(
                "Reply OK",
                adapter_id="fake",
                model_id="fake-fast",
                config_dir=Path(td),
                kb_root=KB_ROOT,
                registry=_FakeRegistry(),
            ))
            self.assertTrue(res_ok["ok"], res_ok)
            self.assertEqual(res_ok["output"], "OK")
            self.assertEqual(res_ok["usage"]["input_tokens"], 100)

    def test_cli_smoke(self):
        for subcmd in (
            ["combos", "list", "--json"],
            ["cost", "--json"],
            ["parity", "--json"],
        ):
            proc = subprocess.run(
                [sys.executable, "-m", "core.harness.kb_cli", *subcmd],
                cwd=str(KB_ROOT),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, f"{subcmd} failed: {proc.stderr}")
            data = json.loads(proc.stdout)
            self.assertTrue(data.get("ok"), f"{subcmd} returned ok=False: {data}")


if __name__ == "__main__":
    unittest.main()
