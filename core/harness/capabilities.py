"""Single capability parity contract across all KB Harness adapters.

Declares every KB capability and verifies in code that all required scripts,
hooks, plugins, and the KB Pi package exist and cover every built-in adapter
(`claude`, `pi`, `gemini`, `opencode`, `agy`). Exposed via `kb-tool parity`
and `GET /api/capabilities`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import BUILTIN_ADAPTERS

CAPABILITY_DESCRIPTIONS: dict[str, str] = {
    "push_guard": "Blocks git push / reset --hard / clean -f unless explicitly authorized",
    "parallel_claims": "Prevents parallel-chat edit clashes and serializes index-changing git",
    "kb_tool_cli": "Injects `kb-tool` on PATH for codified KB search/read/tasks/gate/journal/review",
    "tool_guard": "Blocks raw grep/rg/find sweeps over wiki/ and skills/ and redirects to kb-tool",
    "pre_router": "Zero-token Python pre-router injects structured KB results before turn start",
    "theme_cli": "Dynamic domain UI accent color via per-turn `kb-theme` helper",
    "review_queue": "Staged Efficiency Engine / skill-patch proposals + zero-token turn detector",
    "durable_gate": "Resumable step-journaled gate workflow and generic multi-phase checkpoints",
    "native_kb_tools": "First-class native KB & durable-journal tool schemas (Pi package; fallback via kb-tool / run-pi)",
    "disk_watchdog": "Halts all work when free disk space falls below the floor; only the maintainer clears it",
    "tool_filter": "Fail-open tool-output filtering for noisy allowlisted commands (git/ls/pytest/npm)",
    "compaction": "Deterministic zero-token continuity budget + soft auto-compaction (originals kept in DB)",
    "past_chat_recall": "SQLite FTS5 past-chat search + full historical CLI session importer",
    "routing_combos": "Explicit named routing combos + strict shared eligibility gate (never falls back to exhausted/usage-credit models)",
    "cost_accounting": "Versioned local pricing table + list-price equivalent USD rollups (CLI, API, UI)",
    "subagent_dispatch": "Unified cross-harness subagent launcher (`kb-tool delegate`, `kb_delegate` on Pi, plus native subagent tools)",
}

REQUIRED_ASSETS = (
    "core/harness/claims.py",
    "core/harness/kb_cli.py",
    "core/harness/tool_guard.py",
    "core/harness/disk_watchdog.py",
    "core/harness/disk_api.py",
    "core/harness/disk_cleanup.py",
    "core/harness/tool_filter.py",
    "core/harness/compaction.py",
    "core/harness/chat_import.py",
    "core/harness/combos.py",
    "core/harness/costs.py",
    "core/harness/pricing.json",
    "core/harness/subagent.py",
    "core/harness/pre_router.py",
    "core/harness/review_queue.py",
    "core/harness/journal.py",
    "core/harness/gate_workflow.py",
    "core/harness/adapters/base.py",
    "core/harness/adapters/opencode_claims_plugin.js",
    "core/harness/pi_package/package.json",
    "core/harness/pi_package/extensions/kb-tools.mjs",
    "core/harness/pi_durable/package.json",
    "core/harness/pi_durable/runner.mjs",
    "core/harness/pi_durable/auth.mjs",
    "core/harness/pi_durable/kb-guards.mjs",
    "core/harness/pi_durable/tool-args.mjs",
    "core/harness/pi_durable/kb-jobs.mjs",
    "core/harness/static/chat_search.js",
    "core/harness/static/combos_costs.js",
    "core/harness/static/disk_watch.js",
)


def adapter_matrix() -> dict[str, dict[str, str]]:
    return {
        "pi-durable": {
            "push_guard": "path_shim",
            "parallel_claims": "pre_hook+git_gate",
            "kb_tool_cli": "path_shim",
            "tool_guard": "pre_hook+path_shim",
            "disk_watchdog": "pre_hook+harness_server",
            "pre_router": "harness_server",
            "theme_cli": "path_shim",
            "review_queue": "harness_server+native_tool",
            "durable_gate": "native_defineTask (kb.gate)",
            "native_kb_tools": "native_tool+defineTask (pi_durable)",
            "tool_filter": "afterTool_hook+path_shim",
            "compaction": "native_durable+harness_server",
            "past_chat_recall": "native_tool+kb_tool+api",
            "routing_combos": "harness_server+kb_tool",
            "cost_accounting": "harness_server+kb_tool",
            "subagent_dispatch": "native_defineTask (kb.delegate)+kb_tool",
        },
        "pi": {
            "push_guard": "path_shim",
            "parallel_claims": "pre_hook+git_gate",
            "kb_tool_cli": "path_shim",
            "tool_guard": "pre_hook+path_shim",
            "disk_watchdog": "pre_hook+harness_server",
            "pre_router": "harness_server",
            "theme_cli": "path_shim",
            "review_queue": "harness_server+native_tool",
            "durable_gate": "native_tool+kb_tool",
            "native_kb_tools": "native_tool (pi_package)",
            "tool_filter": "tool_result_hook+path_shim",
            "compaction": "harness_server",
            "past_chat_recall": "native_tool+kb_tool+api",
            "routing_combos": "harness_server+kb_tool",
            "cost_accounting": "harness_server+kb_tool",
            "subagent_dispatch": "native_tool+kb_tool",
        },
        "claude": {
            "push_guard": "path_shim",
            "parallel_claims": "pre_hook+git_gate",
            "kb_tool_cli": "path_shim",
            "tool_guard": "pre_hook+path_shim",
            "disk_watchdog": "pre_hook+harness_server",
            "pre_router": "harness_server",
            "theme_cli": "path_shim",
            "review_queue": "harness_server+kb_tool",
            "durable_gate": "kb_tool",
            "native_kb_tools": "kb_tool+run_pi",
            "tool_filter": "path_shim",
            "compaction": "harness_server",
            "past_chat_recall": "kb_tool+api",
            "routing_combos": "harness_server+kb_tool",
            "cost_accounting": "harness_server+kb_tool",
            "subagent_dispatch": "native_tool+kb_tool",
        },
        "gemini": {
            "push_guard": "path_shim",
            "parallel_claims": "pre_hook+git_gate",
            "kb_tool_cli": "path_shim",
            "tool_guard": "pre_hook+path_shim",
            "disk_watchdog": "pre_hook+harness_server",
            "pre_router": "harness_server",
            "theme_cli": "path_shim",
            "review_queue": "harness_server+kb_tool",
            "durable_gate": "kb_tool",
            "native_kb_tools": "kb_tool+run_pi",
            "tool_filter": "path_shim",
            "compaction": "harness_server",
            "past_chat_recall": "kb_tool+api",
            "routing_combos": "harness_server+kb_tool",
            "cost_accounting": "harness_server+kb_tool",
            "subagent_dispatch": "kb_tool",
        },
        "opencode": {
            "push_guard": "path_shim",
            "parallel_claims": "pre_hook+git_gate",
            "kb_tool_cli": "path_shim",
            "tool_guard": "pre_hook+path_shim",
            "disk_watchdog": "pre_hook+harness_server",
            "pre_router": "harness_server",
            "theme_cli": "path_shim",
            "review_queue": "harness_server+kb_tool",
            "durable_gate": "kb_tool",
            "native_kb_tools": "kb_tool+run_pi",
            "tool_filter": "path_shim",
            "compaction": "harness_server",
            "past_chat_recall": "kb_tool+api",
            "routing_combos": "harness_server+kb_tool",
            "cost_accounting": "harness_server+kb_tool",
            "subagent_dispatch": "kb_tool",
        },
        "agy": {
            "push_guard": "path_shim",
            "parallel_claims": "watched+git_gate",
            "kb_tool_cli": "path_shim",
            "tool_guard": "path_shim",
            "disk_watchdog": "harness_server",
            "pre_router": "harness_server",
            "theme_cli": "path_shim",
            "review_queue": "harness_server+kb_tool",
            "durable_gate": "kb_tool",
            "native_kb_tools": "kb_tool+run_pi",
            "tool_filter": "path_shim",
            "compaction": "harness_server",
            "past_chat_recall": "kb_tool+api",
            "routing_combos": "harness_server+kb_tool",
            "cost_accounting": "harness_server+kb_tool",
            "subagent_dispatch": "native_tool+kb_tool",
        },
    }


def verify_parity(kb_root: Path | str) -> dict[str, Any]:
    """Verify all required assets and adapter capability coverage, including any newly discovered adapters."""
    root = Path(kb_root).resolve()
    missing_assets = [rel for rel in REQUIRED_ASSETS if not (root / rel).is_file()]
    matrix = adapter_matrix()

    # Also discover any custom adapters registered in AdapterRegistry so future
    # integrations cannot skip parity validation (especially subagent_dispatch).
    discovered_ids = list(BUILTIN_ADAPTERS)
    try:
        from .adapters import AdapterRegistry
        reg = AdapterRegistry()
        for aid in reg.adapters:
            if aid not in discovered_ids:
                discovered_ids.append(aid)
    except Exception:
        pass

    gaps: list[str] = []
    for aid in discovered_ids:
        row = matrix.get(aid)
        if not row:
            gaps.append(
                f"Adapter '{aid}' missing from capability parity matrix "
                f"(add it to core/harness/capabilities.py and verify subagent_dispatch)."
            )
            continue
        for cap in CAPABILITY_DESCRIPTIONS:
            val = row.get(cap, "")
            if not val or val == "missing":
                gaps.append(f"Adapter '{aid}' missing capability '{cap}'.")

    ok = not missing_assets and not gaps
    return {
        "ok": ok,
        "adapters": discovered_ids,
        "capabilities": CAPABILITY_DESCRIPTIONS,
        "matrix": matrix,
        "missing_assets": missing_assets,
        "gaps": gaps,
        "pi_package": "core/harness/pi_package",
    }
