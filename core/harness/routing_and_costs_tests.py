"""Unit & integration tests for routing combos, Neon->Fable fallback hardening,
cost-at-list-price accounting, unified subagent dispatch, and parity gates."""
from __future__ import annotations

import asyncio
import datetime as dt
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KB_ROOT = Path(__file__).resolve().parents[2]
if str(KB_ROOT) not in sys.path:
    sys.path.insert(0, str(KB_ROOT))

from core.harness.adapters import claude as claude_adapter
from core.harness.adapters.base import DELEGATION_PROMPT, PushGuardEnv, RunRequest
from core.harness.capabilities import verify_parity
from core.harness.combos import (
    DEFAULT_COMBOS,
    get_combos,
    normalize_entries,
    resolve_combo,
)
from core.harness.costs import estimate_cost, load_pricing, lookup_price, summarize_costs
from core.harness.config import HarnessConfig
from core.harness.quota import QuotaManager, is_option_eligible, parse_model, pick_fallback, rank_every_option, rank_options
from core.harness.store import SessionStore
from core.harness.subagent import dispatch_subagent

_spec = importlib.util.spec_from_file_location("kb_installer", KB_ROOT / "core" / "skills" / "setup" / "install.py")
installer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(installer)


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
                {"id": "sonnet", "label": "Claude Sonnet 5.6"},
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

    def test_a_used_up_model_says_when_it_resets(self):
        detected, quotas = _mock_detected_and_quotas()
        quotas["claude"]["model_quota"]["haiku"] = {"remaining": 0.0, "status": "exhausted", "reset_when": "today 10:20 PM"}
        combos = {"cheap": normalize_entries(["claude/haiku", "claude/sonnet"])}
        res = resolve_combo("cheap", combos, rank_every_option(detected, quotas))
        self.assertEqual(res["picked"]["model"], "sonnet")
        self.assertEqual(res["trace"][0]["reason"], "status is exhausted until today 10:20 PM")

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
            self.assertAlmostEqual(summary["windows"]["today"]["list_usd"], 0.4, places=4)  # $2 in, $10 out per 1M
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

    def test_delegate_routing_respects_saved_cooldowns(self):
        class _FakeAdapter:
            id = "fake"
            def detect(self, override_path=None):
                return {"id": "fake", "available": True, "models": [
                    {"id": "fake-a", "label": "Fake A"},
                    {"id": "fake-b", "label": "Fake B"},
                ]}
            def get_quota(self, override_path=None):
                return {"adapter": "fake", "auth_ready": True, "source": "live", "model_quota": {
                    "fake-a": {"remaining": 0.9, "status": "ok"},
                    "fake-b": {"remaining": 0.9, "status": "ok"},
                }}

        class _FakeRegistry:
            def __init__(self):
                self._a = _FakeAdapter()
            def detect_all(self, overrides=None):
                return [self._a.detect()]
            def get(self, aid):
                return self._a if aid == "fake" else None

        with tempfile.TemporaryDirectory() as td:
            tpath = Path(td)
            cfg = HarnessConfig(config_dir=tpath, kb_root=KB_ROOT)
            cfg.data.setdefault("combos", {})["test"] = normalize_entries(["fake/fake-a", "fake/fake-b"])
            cfg.save()
            reset = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).isoformat()
            QuotaManager(tpath).record_rate_limit("fake", "fake-a", "rate limit reached", reset_time=reset)
            res = asyncio.run(dispatch_subagent(
                "route", combo="test", config_dir=tpath, kb_root=KB_ROOT,
                registry=_FakeRegistry(), dry_run=True,
            ))
            self.assertTrue(res["ok"], res)
            self.assertEqual((res["adapter"], res["model"]), ("fake", "fake-b"))
            self.assertIn("exhausted", res["trace"][0]["reason"])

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


class NewModelRoutingTests(unittest.TestCase):
    """2026-12-23: Claude 5.6 and Copilot's models were unknown to the ranking, so they scored as weak."""

    def test_new_models_are_known_and_ranked(self):
        def parsed(adapter, model):
            return parse_model(adapter, model, model)

        opus = parsed("claude", "claude-opus-5-6-high")
        self.assertEqual(opus["tier"], "flagship")
        # Copilot spells Claude ids with a dot; it is the same family.
        self.assertEqual(parsed("opencode", "github-copilot/claude-opus-5.6")["family"], opus["family"])
        scores = [parsed("claude", m)["base_score"] for m in (
            "claude-opus-5-6-high", "claude-sonnet-5-6-high", "claude-opus-5-5-high",
            "claude-sonnet-5-5-high", "claude-haiku-5-5-high")]
        self.assertEqual(scores, sorted(scores, reverse=True))
        # The bare aliases mean what the current Claude CLI resolves them to.
        self.assertEqual(parsed("claude", "opus")["family"], "claude-opus-5.6")
        self.assertEqual(parsed("claude", "sonnet")["family"], "claude-sonnet-5.6")

    def test_default_chains_come_from_models_json(self):
        path = KB_ROOT / "core" / "harness" / "models.json"
        bundled = json.loads(path.read_text(encoding="utf-8"))["default_combos"]
        self.assertEqual(set(DEFAULT_COMBOS), set(bundled))
        self.assertTrue({"knowledge", "code", "general", "cheap"} <= set(bundled))

    def test_claude_aliases_follow_the_catalog(self):
        catalog = [{"id": "claude-opus-5-6-high"}, {"id": "claude-opus-5-5-high"}, {"id": "claude-sonnet-5-6"},
                   {"id": "claude-fable-5-2", "billing": "usage_credits"}]
        with mock.patch.object(claude_adapter, "_catalog_models", return_value=catalog), \
                mock.patch.dict(os.environ, {"ANTHROPIC_DEFAULT_SONNET_MODEL": "mine"}):
            os.environ.pop("ANTHROPIC_DEFAULT_OPUS_MODEL", None)
            self.assertEqual(claude_adapter._alias_env(), {"ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5-6"})


class ClaudeUsageWindowTests(unittest.TestCase):
    def _windows(self, *lines):
        out = json.dumps({"result": "\n".join(lines)})
        done = subprocess.CompletedProcess([], 0, stdout=out, stderr="")
        with mock.patch.object(claude_adapter.subprocess, "run", return_value=done):
            got = claude_adapter._probe_claude_usage("claude")
        return {k: v["remaining"] for k, v in got.items()}

    def test_one_models_week_does_not_replace_the_week(self):
        session, week = "Current session: 5% used", "Current week (all models): 13% used"
        other = "Current week (Sonnet only): 60% used"
        for lines in ((session, week, other), (session, other, week)):
            self.assertEqual(self._windows(*lines), {"5h": 0.95, "weekly": 0.87})


class OpenCodeRulesTests(unittest.TestCase):
    """OpenCode takes its folder from $PWD and lists every nested skill, which buried AGENTS.md."""

    def test_child_pwd_is_the_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            req = RunRequest(session_id="t", prompt="hi", workspace_path=td, kb_root=str(KB_ROOT))
            with PushGuardEnv(req=req) as env:
                self.assertEqual(env["PWD"], td)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_plugin_hides_nested_skills_and_asks_before_risky_git(self):
        plugin = KB_ROOT / "core" / "harness" / "adapters" / "opencode_claims_plugin.js"
        js = (f"const m = await import({json.dumps(plugin.as_uri())}); const c = {{}};"
              "const h = await m.KbParallelClaims({directory: '/'}); await h.config(c);"
              "console.log(JSON.stringify(c));")
        base = {k: v for k, v in os.environ.items() if not k.startswith("KB_")}
        with tempfile.TemporaryDirectory() as home:
            def run(**extra):
                r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True,
                                   timeout=60, env={**base, "HOME": home, **extra})
                self.assertEqual(r.returncode, 0, r.stderr)
                return json.loads(r.stdout)
            terminal, chat = run(), run(KB_HARNESS_KB_ROOT=str(KB_ROOT))
        for cfg in (terminal, chat):
            self.assertEqual(cfg["permission"]["skill"].get("grill"), "deny")
            self.assertNotIn("engineering", cfg["permission"]["skill"])
        self.assertEqual(terminal["permission"]["bash"]["git push*"], "ask")
        self.assertEqual(terminal["instructions"], [str(KB_ROOT / "AGENTS.md")])
        self.assertNotIn("bash", chat["permission"])  # harness chats have the git shim
        self.assertNotIn("instructions", chat)

    def test_installer_writes_checks_and_removes_the_plugin(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "plugins" / "agent_knowledgebase.js"
            self.assertTrue(installer.sync_opencode_plugin(p, KB_ROOT, True))
            self.assertEqual(installer.sync_opencode_plugin(p, KB_ROOT, False), [])
            self.assertEqual(installer.sync_opencode_plugin(p, KB_ROOT, True), [])
            self.assertTrue(installer._remove_opencode_plugin(p, False))
            self.assertFalse(p.exists())
            p.write_text("// someone else's plugin", encoding="utf-8")
            self.assertTrue(installer.sync_opencode_plugin(p, KB_ROOT, False))
            self.assertIsNone(installer._remove_opencode_plugin(p, False))


if __name__ == "__main__":
    unittest.main()
