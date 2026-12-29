"""Tests for the Pi Durable (`pi-durable`) adapter, real Node durable tasks/signals, guards, and OSS export boundary."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KB_ROOT = Path(__file__).resolve().parents[2]
PI_DURABLE_DIR = KB_ROOT / "core" / "harness" / "pi_durable"
RUNNER = PI_DURABLE_DIR / "runner.mjs"
FACTORY_EXT = KB_ROOT / "core" / "harness" / "factory_durable_ext.mjs"
NODE_BIN = shutil.which("node")
RUNTIME_READY = bool(NODE_BIN) and (PI_DURABLE_DIR / "node_modules" / "@earendil-works" / "pi-durable").is_dir()


def test_pi_durable_adapter_discovery_and_parity() -> None:
    from core.harness.adapters import AdapterRegistry
    from core.harness.capabilities import verify_parity

    reg = AdapterRegistry()
    assert "pi-durable" in reg.ids()
    adp = reg.get("pi-durable")
    assert adp is not None and adp.id == "pi-durable"

    parity = verify_parity(KB_ROOT)
    assert parity["ok"], f"Parity gaps: {parity['gaps']} missing: {parity['missing_assets']}"
    assert "pi-durable" in parity["matrix"]
    assert "kb.gate" in parity["matrix"]["pi-durable"]["durable_gate"]


def test_anthropic_oauth_resolution_precedence(monkeypatch, tmp_path: Path) -> None:
    from core.harness.adapters import pi_durable as pd

    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_OAUTH_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(pd, "_lookup_keystore_claude_token", lambda: "dummy-keychain-oauth-token")

    # Falls back to keystore when neither env nor auth.json has anthropic.
    assert pd._auth_env_overrides() == {"ANTHROPIC_OAUTH_TOKEN": "dummy-keychain-oauth-token"}

    # auth.json anthropic entry suppresses keystore lookup.
    (tmp_path / "auth.json").write_text(json.dumps({"anthropic": {"type": "oauth", "access": "a", "refresh": "r", "expires": 9999999999999}}))
    assert pd._auth_env_overrides() == {}

    # Explicit env var suppresses keystore lookup even without auth.json.
    (tmp_path / "auth.json").unlink()
    monkeypatch.setenv("ANTHROPIC_OAUTH_TOKEN", "dummy-env-oauth-token")
    assert pd._auth_env_overrides() == {}


def test_models_json_prefers_pi_durable_for_claude() -> None:
    data = json.loads((KB_ROOT / "core" / "harness" / "models.json").read_text(encoding="utf-8"))
    combos = data["default_combos"]
    for name in ("knowledge", "code", "general", "cheap"):
        first = combos[name][0]
        assert first["adapter"] == "pi-durable", f"Combo {name} should default to pi-durable first, got {first}"
        assert first["model"].startswith("anthropic/claude-")


def test_oss_export_includes_pi_durable_and_excludes_factory_extension(tmp_path: Path) -> None:
    share_py = KB_ROOT / "core" / "skills" / "share" / "share.py"
    out_dir = tmp_path / "oss-dry"
    r = subprocess.run(
        [sys.executable, "-I", str(share_py), "--oss", "--worktree", "--dry-run", "--out", str(out_dir)],
        cwd=str(KB_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, r.stderr or r.stdout
    out = r.stdout
    assert "core/harness/adapters/pi_durable.py" in out
    assert "core/harness/pi_durable/runner.mjs" in out
    assert "core/harness/pi_durable/kb-jobs.mjs" in out
    assert "core/harness/pi_durable/install_runtime.py" in out
    assert "core/harness/factory_durable_ext.mjs" not in out
    assert "core/harness/pi_durable/node_modules" not in out


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_node_durable_workflow_signal_survives_sqlite_restart(tmp_path: Path) -> None:
    """Verify real @earendil-works/pi-durable task parks on KbWorkflowSignal, survives DB reopen, and wakes on signal delivery."""
    db_path = tmp_path / "durable.sqlite"
    has_factory = FACTORY_EXT.is_file()
    factory_import = f'import {{ createExtension as createFactoryExt }} from "{FACTORY_EXT.as_uri()}";' if has_factory else ""
    factory_install = "registry.install(createFactoryExt({ sdk }));" if has_factory else ""
    script = f"""
import {{ BACKGROUND_CONTEXT }} from "@earendil-works/chord/context";
import {{ createRegistry, defineExtension, defineSignal, defineTask, defineTool, Harness, hook, ToolTask }} from "@earendil-works/pi-durable";
import {{ openNodeSqliteStorage }} from "@earendil-works/pi-durable/storage/sqlite/node";
import * as piSchema from "@earendil-works/pi-schema";
import {{ buildModels }} from "{(PI_DURABLE_DIR / 'auth.mjs').as_uri()}";
import {{ createKbDurableJobsExtension, KbWorkflowSignal, KbWorkflowTask }} from "{(PI_DURABLE_DIR / 'kb-jobs.mjs').as_uri()}";
{factory_import}

const ctx = BACKGROUND_CONTEXT;
const dbPath = {json.dumps(str(db_path))};
const sdk = {{ defineExtension, defineSignal, defineTask, defineTool, hook, ToolTask, schema: piSchema }};

async function openH() {{
  const storage = await openNodeSqliteStorage(dbPath, {{ prefix: "pi_" }});
  const registry = createRegistry();
  registry.install(createKbDurableJobsExtension());
  {factory_install}
  const harness = await Harness.open(storage, {{ models: buildModels(), registry }}, ctx);
  harness.resume();
  return {{ harness, registry }};
}}

// Session 1: start workflow waiting on signal "approve-plan", verify it sleeps, then close process storage.
const {{ harness: h1, registry: r1 }} = await openH();
const registered = r1.snapshot().tasks().map(t => t.definition.name);
const root1 = await h1.root(ctx);
const taskId = await root1.commit(
  (tx) => tx.createTask(KbWorkflowTask, {{ workflow: "test-wf", waitSignal: "approve-plan", prompt: "ok?" }}, {{ conversationId: root1.id, ownership: {{ kind: "conversation" }} }}),
  ctx,
);
// Give scheduler a tick to enter sleeping phase
await new Promise(r => setTimeout(r, 150));
const beforeClose = await h1.getTask(taskId, ctx);
await h1.close(ctx);

// Session 2: reopen same SQLite DB after "crash/restart", deliver signal, wait for completion.
const {{ harness: h2 }} = await openH();
await h2.commit((tx) => tx.signal(taskId, KbWorkflowSignal, "approve-plan", {{ value: "approved", by: "tester" }}), ctx);
const done = await h2.waitForTask(taskId, ctx);
await h2.close(ctx);

console.log(JSON.stringify({{
  registered,
  beforeStatus: beforeClose?.state?.status,
  afterStatus: done?.state?.outcome?.status,
  result: done?.state?.outcome?.result,
}}));
"""
    r = subprocess.run([NODE_BIN, "--input-type=module", "-e", script], cwd=str(PI_DURABLE_DIR), capture_output=True, text=True, timeout=30, check=False)
    assert r.returncode == 0, f"stderr: {r.stderr}\nstdout: {r.stdout}"
    data = json.loads(r.stdout.strip().splitlines()[-1])
    expected_tasks = ["kb.gate", "kb.workflow", "kb.delegate", "kb.colab"]
    if has_factory:
        expected_tasks.extend(["factory.plan", "factory.build", "factory.gate"])
    for expected_task in expected_tasks:
        assert expected_task in data["registered"]
    assert data["beforeStatus"] == "sleeping"
    assert data["afterStatus"] == "completed"
    assert data["result"] == {"ok": True, "signal": "approve-plan", "value": "approved", "by": "tester"}


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_node_runner_list_models_respects_anthropic_oauth_env(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["PI_CODING_AGENT_DIR"] = str(tmp_path)
    env["ANTHROPIC_OAUTH_TOKEN"] = "dummy-test-oauth-token"
    env.pop("ANTHROPIC_API_KEY", None)
    r = subprocess.run([NODE_BIN, str(RUNNER), "--list-models"], capture_output=True, text=True, timeout=20, env=env, check=False)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["authStatus"]["anthropic"]["ready"] is True
    assert any(m["id"] == "anthropic/claude-opus-5-6" for m in data["models"])
    assert any(m["id"] == "anthropic/claude-sonnet-5-6" for m in data["models"])
    assert any(m["id"] == "anthropic/claude-haiku-5-5" for m in data["models"])


def test_config_auto_enables_pi_durable_once_when_detected(tmp_path: Path) -> None:
    from core.harness.config import HarnessConfig

    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({
        "version": 1,
        "adapters": {
            "configured": True,
            "enabled": ["agy", "claude", "pi"],
        },
    }), encoding="utf-8")

    cfg = HarnessConfig(config_dir=tmp_path, kb_root=KB_ROOT)
    # Not installed yet: nothing is forced on.
    missing = [{"id": "pi-durable", "available": False}, {"id": "pi", "available": True}]
    assert cfg.auto_enable_detected(missing) is False
    assert "pi-durable" not in cfg.data["adapters"]["enabled"]

    # First detection turns it on, first in line, and persists.
    found = [{"id": "pi-durable", "available": True}, {"id": "pi", "available": True}]
    assert cfg.auto_enable_detected(found) is True
    assert cfg.data["adapters"]["enabled"][0] == "pi-durable"
    assert HarnessConfig(config_dir=tmp_path, kb_root=KB_ROOT).data["adapters"]["enabled"][0] == "pi-durable"

    # The user's later opt-out stands.
    cfg.data["adapters"]["enabled"] = ["agy", "claude", "pi"]
    cfg.save()
    cfg2 = HarnessConfig(config_dir=tmp_path, kb_root=KB_ROOT)
    assert cfg2.auto_enable_detected(found) is False
    assert "pi-durable" not in cfg2.data["adapters"]["enabled"]


def test_config_respects_unchecked_pi_durable_in_adapter_picker(tmp_path: Path) -> None:
    from core.harness.config import HarnessConfig

    cfg = HarnessConfig(config_dir=tmp_path, kb_root=KB_ROOT)
    found = [{"id": "pi-durable", "available": True}, {"id": "pi", "available": True}]
    cfg.data["adapters"]["configured"] = True
    cfg.data["adapters"]["enabled"] = ["pi"]  # user saw Pi Durable detected and left it off
    cfg.mark_auto_enable_seen(found)
    cfg.save()
    assert cfg.auto_enable_detected(found) is False
    assert cfg.data["adapters"]["enabled"] == ["pi"]


def test_config_drops_prerelease_migration_flag(tmp_path: Path) -> None:
    from core.harness.config import HarnessConfig

    (tmp_path / "config.json").write_text(json.dumps({
        "version": 1,
        "adapters": {"configured": True, "enabled": ["claude"], "pi_durable_migrated": True},
    }), encoding="utf-8")
    cfg = HarnessConfig(config_dir=tmp_path, kb_root=KB_ROOT)
    assert "pi_durable_migrated" not in cfg.data["adapters"]
    assert "pi-durable" in cfg.data["adapters"]["auto_enabled"]
    assert cfg.auto_enable_detected([{"id": "pi-durable", "available": True}]) is False


def test_installer_offers_pi_durable_as_recommended_one_click_install(monkeypatch) -> None:
    from core.harness.adapters import _installer as inst

    rt = inst._pi_durable_runtime()
    assert rt is not None
    inst._PI_DURABLE_PLAN_CACHE.clear()
    monkeypatch.setattr(rt, "status", lambda *a, **k: {
        "installed": False, "node": "/usr/bin/node", "node_version": "v24.0.0", "npm": "/usr/bin/npm",
        "missing_prereq": None, "install_cmd": "cd core/harness/pi_durable && npm ci",
    })
    monkeypatch.setattr(inst, "_pi_durable_runtime", lambda: rt)
    plan = inst._install_plan("pi-durable")
    inst._PI_DURABLE_PLAN_CACHE.clear()
    assert plan["installable"] is True and plan["missing_prereq"] is None
    assert plan["argv"][:2] == ["/usr/bin/npm", "ci"]
    assert plan["argv"][2:4] == ["--prefix", str(PI_DURABLE_DIR)]
    assert plan["cwd"] == str(PI_DURABLE_DIR)
    assert plan["timeout"] >= 600

    spec = inst.install_spec("pi-durable")
    inst._PI_DURABLE_PLAN_CACHE.clear()
    assert spec["recommended"] is True and "Pi" in spec["recommended_note"]
    assert inst.install_spec("pi")["recommended"] is False


def test_installer_reports_missing_node_for_pi_durable(monkeypatch) -> None:
    from core.harness.adapters import _installer as inst

    rt = inst._pi_durable_runtime()
    inst._PI_DURABLE_PLAN_CACHE.clear()
    monkeypatch.setattr(rt, "find_node", lambda *a, **k: None)
    monkeypatch.setattr(inst, "_pi_durable_runtime", lambda: rt)
    res = inst.install_adapter("pi-durable")
    inst._PI_DURABLE_PLAN_CACHE.clear()
    assert res["ok"] is False
    assert "Node.js" in res["error"]


def test_setup_script_pi_durable_modes(monkeypatch, tmp_path: Path, capsys) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("kb_setup_install", KB_ROOT / "core" / "skills" / "setup" / "install.py")
    setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup)

    rt = setup._load_pi_durable_runtime(KB_ROOT)
    assert rt is not None
    calls: list[str] = []
    state = {"installed": False, "missing_prereq": None}
    monkeypatch.setattr(rt, "status", lambda *a, **k: {
        "installed": state["installed"], "node": "/usr/bin/node", "node_version": "v24", "npm": "/usr/bin/npm",
        "missing_prereq": state["missing_prereq"], "install_cmd": "cd core/harness/pi_durable && npm ci",
    })
    monkeypatch.setattr(rt, "install", lambda *a, **k: calls.append("install") or {"ok": True, "command": "", "error": "", "output": ""})
    monkeypatch.setattr(setup, "_load_pi_durable_runtime", lambda _root: rt)

    # --check and non-interactive runs only recommend; they never install or fail.
    assert setup.setup_pi_durable(KB_ROOT, "ask", check_only=True, interactive=False) == []
    assert setup.setup_pi_durable(KB_ROOT, "ask", check_only=False, interactive=False) == []
    assert setup.setup_pi_durable(KB_ROOT, "no", check_only=False, interactive=True) == []
    assert calls == []
    assert "recommended over plain Pi" in capsys.readouterr().out

    # Interactive offer: Enter means yes, "n" means no.
    monkeypatch.setattr("builtins.input", lambda _p: "")
    assert setup.setup_pi_durable(KB_ROOT, "ask", check_only=False, interactive=True) == []
    monkeypatch.setattr("builtins.input", lambda _p: "n")
    assert setup.setup_pi_durable(KB_ROOT, "ask", check_only=False, interactive=True) == []
    assert calls == ["install"]

    # --with-pi-durable installs; a missing Node is a PROBLEM only when explicitly asked for.
    assert setup.setup_pi_durable(KB_ROOT, "yes", check_only=False, interactive=False) == []
    assert calls == ["install", "install"]
    state["missing_prereq"] = "Pi Durable needs Node.js 22.13+"
    assert setup.setup_pi_durable(KB_ROOT, "ask", check_only=False, interactive=True) == []
    assert setup.setup_pi_durable(KB_ROOT, "yes", check_only=False, interactive=False)[0].startswith("PROBLEM:")

    # Already installed: reported, nothing to do.
    state.update(installed=True, missing_prereq=None)
    assert setup.setup_pi_durable(KB_ROOT, "yes", check_only=False, interactive=False) == []
    assert calls == ["install", "install"]


def test_install_runtime_status_matches_adapter_detection() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("kb_pd_rt", PI_DURABLE_DIR / "install_runtime.py")
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    from core.harness.adapters import pi_durable as pd

    assert rt.runtime_installed() == pd._runtime_installed()
    argv = rt.install_argv("npm")
    assert argv[0] == "npm" and argv[1] in ("ci", "install") and "--prefix" in argv


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_kb_gate_task_rejects_leading_dash_and_runner_chmods_sqlite(tmp_path: Path) -> None:
    db_path = tmp_path / "gate.sqlite"
    r = subprocess.run(
        [
            NODE_BIN,
            str(RUNNER),
            "--run-task",
            "kb.gate",
            "--db",
            str(db_path),
            "--cwd",
            str(KB_ROOT),
            "--input",
            json.dumps({"paths": ["--evil-flag"]}),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r.returncode == 1, r.stdout + r.stderr
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert data["ok"] is False
    assert data["result"]["failedStage"] == "code_check"
    assert "start with '-'" in data["result"]["error"]
    # SQLite DB permissions must be private (0600 on POSIX).
    if os.name == "posix":
        mode = db_path.stat().st_mode & 0o777
        assert mode == 0o600, f"Expected 0600 on {db_path}, got {oct(mode)}"


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_rpc_resumed_session_skips_historical_tool_results_and_extracts_model_entry(tmp_path: Path) -> None:
    """Verify runner.mjs does not re-emit prior ToolResultEntry records on resume and reads entry.model[0] on new ones."""
    db_path = tmp_path / "resume.sqlite"
    seed_script = f"""
import {{ BACKGROUND_CONTEXT }} from "@earendil-works/chord/context";
import {{ createRegistry, Harness, ToolResultEntry }} from "@earendil-works/pi-durable";
import {{ openNodeSqliteStorage }} from "@earendil-works/pi-durable/storage/sqlite/node";
import {{ buildModels }} from "{(PI_DURABLE_DIR / 'auth.mjs').as_uri()}";

const ctx = BACKGROUND_CONTEXT;
const storage = await openNodeSqliteStorage({json.dumps(str(db_path))}, {{ prefix: "pi_" }});
const harness = await Harness.open(storage, {{ models: buildModels(), registry: createRegistry() }}, ctx);
const root = await harness.root(ctx);
await root.commit((tx) => tx.appendEntry(ToolResultEntry, root.id, {{
  model: [{{
    role: "toolResult",
    toolCallId: "old-call-1",
    toolName: "kb_search",
    content: [{{ type: "text", text: "historical-output" }}],
    isError: false,
    timestamp: Date.now(),
  }}],
  data: {{ diagnostics: [] }},
}}), ctx);
await harness.close(ctx);
"""
    r_seed = subprocess.run([NODE_BIN, "--input-type=module", "-e", seed_script], cwd=str(PI_DURABLE_DIR), capture_output=True, text=True, timeout=20, check=False)
    assert r_seed.returncode == 0, r_seed.stderr

    # Launch runner.mjs --rpc against the seeded DB, wait for ready, then close immediately.
    p = subprocess.Popen(
        [NODE_BIN, str(RUNNER), "--rpc", "--db", str(db_path), "--cwd", str(KB_ROOT), "--mode", "plan"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert p.stdin is not None and p.stdout is not None
    lines: list[dict] = []
    ready_line = p.stdout.readline()
    assert ready_line, p.stderr.read() if p.stderr else ""
    lines.append(json.loads(ready_line))
    p.stdin.write(json.dumps({"type": "close"}) + "\n")
    p.stdin.flush()
    rest, err = p.communicate(timeout=15)
    for ln in rest.splitlines():
        if ln.strip():
            lines.append(json.loads(ln))
    assert p.returncode == 0, err
    assert lines[0]["type"] == "ready"
    assert not any(ev.get("type") == "tool_result" for ev in lines), f"Unexpected historical replay: {lines}"
    if os.name == "posix":
        assert (db_path.stat().st_mode & 0o777) == 0o600


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_live_control_pumps_steer_and_closes_cleanly(monkeypatch, tmp_path: Path) -> None:
    """Verify PiDurableAdapter confines backend_session_id, uses LiveControl.get(), and calls ctrl.close()."""
    import asyncio
    from core.harness.adapters.base import RunRequest
    from core.harness.adapters.pi_durable import PiDurableAdapter
    from core.harness.agent_chats import LiveControl

    monkeypatch.setenv("KB_HARNESS_CONFIG_DIR", str(tmp_path))
    ctrl = LiveControl()
    adp = PiDurableAdapter()

    async def _run() -> list:
        req = RunRequest(
            session_id="steer-test",
            prompt="hello",
            workspace_path=str(KB_ROOT),
            kb_root=str(KB_ROOT),
            model="anthropic/claude-haiku-5-5",
            mode="plan",
            backend_session_id="/etc/passwd.sqlite",  # must be confined into sess_dir
            control=ctrl,
        )
        cancel = asyncio.Event()
        events = []

        async def _trigger_cancel() -> None:
            # Wait briefly until adapter sets ctrl.ready, push a steer message, then cancel.
            for _ in range(50):
                if ctrl.ready:
                    assert ctrl.put({"type": "say", "text": "steer message"}) is True
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.1)
            cancel.set()

        t = asyncio.create_task(_trigger_cancel())
        async for ev in adp.stream(req, cancel):
            events.append(ev)
        await t
        return events

    events = asyncio.run(_run())
    sid_evs = [e for e in events if e.type == "session_id"]
    assert sid_evs, events
    assert str(tmp_path.resolve()) in sid_evs[0].text
    assert "/etc/passwd" not in sid_evs[0].text
    assert ctrl.closed is True

