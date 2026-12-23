"""Token usage in one shape for every agent, approval of models that may train on prompts,
the unknown-model alarm, and the open-source port tool."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KB_ROOT = Path(__file__).resolve().parents[2]
if str(KB_ROOT) not in sys.path:
    sys.path.insert(0, str(KB_ROOT))

from core.harness.adapters import AdapterRegistry
from core.harness.adapters.base import RunRequest
from core.harness.adapters.claude import _turn_usage
from core.harness.model_audit import audit_models
from core.harness.quota import QuotaManager
from core.harness.subagent import dispatch_subagent
from core.harness.usage import UsageMeter, chat_usage, estimate_usage, normalize_usage


def counts(u):
    return u["fresh_tokens"], u["cached_tokens"], u["total_tokens"]


class UsageTests(unittest.TestCase):
    def test_every_agents_report_becomes_the_same_shape(self):
        reports = {
            "claude": {"input_tokens": 100, "cache_creation_input_tokens": 900, "cache_read_input_tokens": 5000, "output_tokens": 200},
            "agy": {"input_tokens": 1000, "output_tokens": 200, "thinking_tokens": 50, "cache_read_tokens": 5000, "total_tokens": 1200},
            "gemini": {"input_tokens": 6000, "input": 1000, "cached": 5000, "output_tokens": 200, "total_tokens": 6200},
            "pi": {"input_tokens": 1000, "output_tokens": 200, "cached_tokens": 5000, "total_tokens": 6200},
            "opencode, stored before the split": {"input_tokens": 1000, "output_tokens": 150, "reasoning_tokens": 50, "total_tokens": 6200},
        }
        for name, raw in reports.items():
            with self.subTest(name):
                u = normalize_usage(raw)
                self.assertEqual(u["cached_tokens"], 5000)
                self.assertEqual(u["input_tokens"], 1000)
                self.assertEqual(normalize_usage(u), u)

    def test_empty_reports_count_as_nothing_and_estimates_are_marked(self):
        self.assertEqual(normalize_usage({"input_tokens": 0, "output_tokens": 0, "requests": 1}), {})
        self.assertEqual(normalize_usage(None), {})
        self.assertTrue(estimate_usage(400, 40)["estimated"])

    def test_meter_adds_steps_and_replaces_repeats(self):
        m = UsageMeter()
        m.add("a", {"input_tokens": 10, "output_tokens": 1})
        m.add("a", {"input_tokens": 10, "output_tokens": 5})
        self.assertEqual(counts(m.add("b", {"input_tokens": 20, "output_tokens": 5, "cached_tokens": 7})), (40, 7, 47))

    def test_claude_turn_includes_subagents_when_the_session_baseline_is_known(self):
        def model(i, w, r, o):
            return {"m": {"inputTokens": i, "cacheCreationInputTokens": w, "cacheReadInputTokens": r, "outputTokens": o}}
        first = _turn_usage({"usage": {"input_tokens": 4, "cache_creation_input_tokens": 16, "cache_read_input_tokens": 30, "output_tokens": 10},
                             "modelUsage": model(6, 34, 30, 14)}, {})
        self.assertEqual(counts(first), (54, 30, 84))
        later = {"usage": {"input_tokens": 2, "output_tokens": 4, "cache_read_input_tokens": 25}, "modelUsage": model(8, 34, 55, 18)}
        self.assertEqual(counts(_turn_usage(later, first["session_usage"])), (6, 25, 31))
        self.assertEqual(counts(_turn_usage(later, None)), (6, 25, 31))

    def test_chat_total_says_how_many_replies_were_counted(self):
        msgs = [{"role": "user"}, {"role": "assistant", "meta": {"usage": {"input_tokens": 5, "output_tokens": 5}}}, {"role": "assistant", "meta": {}}]
        u = chat_usage(msgs)
        self.assertEqual((u["fresh_tokens"], u["replies"], u["replies_counted"]), (10, 2, 1))


class TrainingApprovalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.reg = AdapterRegistry()

    def _run(self, **kw):
        fake = str(KB_ROOT / "core" / "harness" / "ui_checks" / "fake_opencode.py")
        req = RunRequest(session_id="t", prompt="hi", workspace_path=self.tmp.name, kb_root="", mode="plan",
                         model="opencode/big-pickle", binary_override=fake, **kw)

        async def go():
            return [e async for e in self.reg.get("opencode").stream(req, asyncio.Event())]
        return asyncio.run(go())

    def test_adapter_refuses_without_approval_and_runs_with_it(self):
        refused = self._run()
        self.assertEqual([e.type for e in refused], ["error"])
        self.assertIn("may train", refused[0].text)
        self.assertTrue(any(e.type == "delta" for e in self._run(training_ok=True)))

    def test_which_models_ask(self):
        qm = QuotaManager(Path(self.tmp.name))
        self.assertTrue(qm.may_train(self.reg, "opencode", "opencode/big-pickle"))
        for model in ("opencode/deepseek-v4.1-flash-free", "github-copilot/claude-opus-5.6", ""):
            self.assertFalse(qm.may_train(self.reg, "opencode", model), model)
        self.assertFalse(qm.may_train(self.reg, "claude", "claude-opus-5-6-high"))
        # A free-tier Google key: its Google models ask, other providers on the same harness don't.
        quota = {"model_quota": {"google/gemini-4-carbon": {"status": "metered"}, "github-copilot/gpt-6.2-sol": {"status": "ok"}}}
        for tier, asks in (("free", True), ("paid", False)):
            qm.billing_prefs = {"pi": tier}
            with mock.patch.object(self.reg.get("pi"), "get_quota", return_value=quota):
                self.assertEqual(qm.may_train(self.reg, "pi", "google/gemini-4-carbon"), asks)
                self.assertFalse(qm.may_train(self.reg, "pi", "github-copilot/gpt-6.2-sol"))

    def test_subagents_cannot_use_one(self):
        res = asyncio.run(dispatch_subagent("hi", adapter_id="opencode", model_id="opencode/big-pickle",
                                            config_dir=Path(self.tmp.name), kb_root=KB_ROOT))
        self.assertFalse(res["ok"])
        self.assertIn("approval", res["error"])


class ModelAuditTests(unittest.TestCase):
    def test_reports_unscored_models_and_dead_chain_entries(self):
        detected = [{"id": "claude", "available": True, "models": [{"id": "claude-opus-5-6-high"}, {"id": "claude-opus-9-high"}]},
                    {"id": "opencode", "available": True, "models": [{"id": "opencode/mystery-free"}]}]
        quotas = {"opencode": {"model_quota": {"opencode/mystery-free": {"auto_eligible": False}}}}
        combos = {"code": [{"adapter": "claude", "model": "claude-opus-5-6-high"}, {"adapter": "claude", "model": "claude-gone-1"},
                           {"adapter": "agy", "model": "not-installed"}]}
        a = audit_models(detected, quotas, combos)
        self.assertEqual(a["unranked"], ["claude/claude-opus-9-high"])  # a manual-only model needs no score
        self.assertEqual(a["missing"], ["code: claude/claude-gone-1"])
        self.assertFalse(a["ok"])


class PortTests(unittest.TestCase):
    def test_plan_copies_merges_and_flags_conflicts(self):
        spec = importlib.util.spec_from_file_location("kb_port", KB_ROOT / "core" / "skills" / "share" / "port.py")
        port = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(port)
        body = [f"line {i}\n" for i in range(12)]

        def text(**edits):
            return "".join(edits.get(f"l{i}", ln) for i, ln in enumerate(body))
        trees = {
            "old": {"same": text(), "own": text(), "clash": text(), "gone": text()},
            "new": {"same": text(l1="new\n"), "own": text(l1="new\n"), "clash": text(l1="new\n"), "added": "x\n"},
            "pub": {"same": text(), "own": text(l10="theirs\n"), "clash": text(l1="theirs\n"), "gone": text(), "only_public": "y\n"},
        }
        with tempfile.TemporaryDirectory() as td:
            roots = {}
            for name, tree in trees.items():
                roots[name] = Path(td, name)
                roots[name].mkdir()
                for rel, content in tree.items():
                    (roots[name] / rel).write_text(content)
            todo = port.plan(roots["old"], roots["new"], roots["pub"], Path(td, "merged"))
            self.assertEqual({k: v[0] for k, v in todo.items()},
                             {"same": "copy", "own": "merge", "clash": "conflict", "gone": "delete", "added": "copy"})
            self.assertEqual(todo["own"][1].read_text(), text(l1="new\n", l10="theirs\n"))


if __name__ == "__main__":
    unittest.main()
