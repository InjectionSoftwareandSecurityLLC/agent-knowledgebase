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


def test_ui_checks_never_switch_on_a_real_model(tmp_path: Path) -> None:
    """The UI checks run on stand-in CLIs; an installed pi-durable must not be auto-enabled there and take their chats."""
    pytest.importorskip("websockets")
    from core.harness.config import AUTO_ENABLE_ON_DETECT, HarnessConfig
    from core.harness.ui_check import make_config

    make_config(tmp_path, "a password")
    cfg = HarnessConfig(config_dir=tmp_path)
    assert cfg.auto_enable_detected([{"id": a, "available": True} for a in AUTO_ENABLE_ON_DETECT]) is False
    assert cfg.data["adapters"]["enabled"] == ["claude", "opencode"]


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


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_tool_arguments_come_from_the_assistant_entry() -> None:
    """Live tool slots carry no arguments, so the runner takes them from the message that made the call."""
    script = f"""
import {{ AssistantEntry }} from "@earendil-works/pi-durable";
import {{ collectToolArgs }} from "{(PI_DURABLE_DIR / 'tool-args.mjs').as_uri()}";
const call = (id, name, args) => ({{ type: "toolCall", id, name, arguments: args }});
const seen = new Map();
collectToolArgs([
  {{ kind: "other", model: [{{ content: [call("x", "bash", {{ command: "no" }})] }}] }},
  {{ kind: AssistantEntry.kind }},
  {{ kind: AssistantEntry.kind, model: [{{ content: [
    {{ type: "text", text: "hi" }},
    call("a", "bash", {{ command: "ls -la" }}),
    call("b", "write", {{ path: "f.txt", content: "long body" }}),
  ] }}] }},
], seen);
console.log(JSON.stringify(Object.fromEntries(seen)));
"""
    r = subprocess.run([NODE_BIN, "--input-type=module", "-e", script], cwd=str(PI_DURABLE_DIR), capture_output=True, text=True, timeout=20, check=False)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"a": {"command": "ls -la"}, "b": {"path": "f.txt"}}


@pytest.mark.skipif(not NODE_BIN, reason="Node not installed")
def test_tool_steps_show_the_command_and_path(monkeypatch, tmp_path: Path) -> None:
    """The chat's tool rows show what was run, from the first event through the result."""
    import asyncio
    from core.harness.adapters import pi_durable as pd_mod
    from core.harness.adapters.base import RunRequest

    fake = tmp_path / "runner.mjs"
    fake.write_text("""
const say = (o) => console.log(JSON.stringify(o));
const args = { command: "echo hello" };
say({ type: "tool", callId: "1", name: "bash", args, status: "running", output: "" });
say({ type: "tool_result", callId: "1", name: "bash", args, isError: false, output: "hello" });
say({ type: "tool_result", callId: "2", name: "read", args: { path: "/x/a.txt" }, isError: false, output: "hi" });
say({ type: "done" });
""", encoding="utf-8")
    monkeypatch.setenv("KB_HARNESS_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(pd_mod, "RUNNER_SCRIPT", fake)
    monkeypatch.setattr(pd_mod, "_runtime_installed", lambda: True)

    async def _run() -> list:
        req = RunRequest(session_id="args", prompt="x", workspace_path=str(tmp_path), kb_root="", model="anthropic/claude-haiku-5-5", mode="edit")
        return [ev async for ev in pd_mod.PiDurableAdapter().stream(req, asyncio.Event())]

    steps = [e.data for e in asyncio.run(_run()) if e.type == "tool"]
    assert [s.get("command") for s in steps] == ["echo hello", "echo hello", None]
    assert steps[0]["label"] == "Run: echo hello" and steps[1]["output"] == "hello"
    assert steps[2]["path"] == "/x/a.txt" and steps[2]["label"] == "Read a.txt"


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_optional_pi_gemini_app_provider_additive_discovery(tmp_path: Path) -> None:
    """Verify optional `pi-gemini-app` under PI_CODING_AGENT_DIR registers alongside built-in providers without displacing them."""
    prov_dir = tmp_path / "npm" / "node_modules" / "pi-gemini-app" / "extensions" / "pi"
    prov_dir.mkdir(parents=True)
    (prov_dir / "provider.js").write_text(
        """
export function createGeminiAppProvider({ createProvider }) {
  return createProvider({
    id: "gemini-app",
    name: "Google Gemini App",
    baseUrl: "https://example.invalid",
    auth: {
      oauth: {
        name: "Google Gemini App",
        login: async () => ({ type: "oauth", access: "a", refresh: "r", expires: Date.now() + 3600_000 }),
        refresh: async (c) => c,
        toAuth: async (c) => ({ apiKey: c.access }),
      },
    },
    models: [
      {
        id: "gemini-neon",
        name: "Gemini Neon",
        api: "gemini-app-api",
        provider: "gemini-app",
        baseUrl: "https://example.invalid",
        type: "chat",
        contextWindow: 256000,
        maxTokens: 16384,
        input: ["text"],
        reasoning: true,
        cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
      },
    ],
    api: { stream: () => { throw new Error("unused"); }, streamSimple: () => { throw new Error("unused"); } },
  });
}
""",
        encoding="utf-8",
    )
    (tmp_path / "auth.json").write_text(
        json.dumps(
            {
                "google": {"type": "api_key", "key": "dummy-google-api-key"},
                "gemini-app": {
                    "type": "oauth",
                    "access": "dummy-access",
                    "refresh": "dummy-refresh",
                    "expires": 9999999999999,
                    "subscriptionTier": "pro",
                    "subscriptionRpc": "GetUserStatus",
                },
            }
        ),
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["PI_CODING_AGENT_DIR"] = str(tmp_path)
    r = subprocess.run([NODE_BIN, str(RUNNER), "--list-models"], capture_output=True, text=True, timeout=20, env=env, check=False)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["authStatus"]["google"]["ready"] is True
    assert data["authStatus"]["gemini-app"]["ready"] is True
    assert data["authStatus"]["gemini-app"]["tier"] == "pro"
    ids = {m["id"] for m in data["models"]}
    assert "gemini-app/gemini-neon" in ids
    assert any(mid.startswith("google/gemini-") for mid in ids)
    base = next(m for m in data["models"] if m["id"] == "gemini-app/gemini-neon")
    assert base.get("short_label") == "Gemini Neon"
    for lvl, lbl in (("low", "Low"), ("medium", "Medium"), ("high", "High")):
        mid = f"gemini-app/gemini-neon-{lvl}"
        assert mid in ids
        entry = next(m for m in data["models"] if m["id"] == mid)
        assert entry.get("effort") == lvl
        assert entry.get("short_label") == f"Gemini Neon ({lbl})"
        assert entry.get("label") == f"Gemini Neon ({lbl}) · gemini-app"


def test_quota_prefers_pi_durable_without_inverting_model_priority(tmp_path: Path) -> None:
    """Verify pi-durable wins within every model family, falls back to native harnesses when unsupported,
    never inverts FAMILIES model priority, and inherits pi's free-tier guard for google/* API keys."""
    from core.harness.quota import QuotaManager, best_harness_for, parse_model, recommend_best

    assert parse_model("pi-durable", "gemini-app/gemini-neon")["family"] == "gemini-4-neon"
    assert parse_model("pi-durable", "gemini-app/gemini-carbon")["family"] == "gemini-4-carbon"
    assert parse_model("pi-durable", "gemini-app/gemini-auto")["family"] == "gemini-auto"

    detected = [
        {
            "id": "pi-durable",
            "available": True,
            "models": [
                {"id": "anthropic/claude-opus-5-6", "label": "anthropic/claude-opus-5-6"},
                {"id": "gemini-app/gemini-neon", "label": "gemini-app/gemini-neon"},
                {"id": "github-copilot/gpt-6.3-astra", "label": "github-copilot/gpt-6.3-astra"},
                {"id": "google/gemini-4-hydrogen", "label": "google/gemini-4-hydrogen"},
            ],
        },
        {
            "id": "claude",
            "available": True,
            "models": [
                {"id": "claude-opus-5-6-high", "label": "Claude Opus 5.6 (High)"},
                {"id": "claude-sonnet-5-6-high", "label": "Claude Sonnet 5.6 (High)"},
            ],
        },
        {
            "id": "agy",
            "available": True,
            "models": [
                {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
                {"id": "gemini-4-carbon-high", "label": "Gemini 4 Carbon (High)"},
            ],
        },
        {
            "id": "pi",
            "available": True,
            "models": [{"id": "github-copilot/gpt-6.3-astra", "label": "github-copilot/gpt-6.3-astra"}],
        },
    ]
    quotas = {
        "pi-durable": {
            "auth_ready": True,
            "model_quota": {
                "anthropic/claude-opus-5-6": {"remaining": 0.8, "status": "ok"},
                "gemini-app/gemini-neon": {"remaining": None, "status": "unknown"},
                "github-copilot/gpt-6.3-astra": {"remaining": None, "status": "unknown"},
                "google/gemini-4-hydrogen": {"remaining": None, "status": "metered"},
            },
        },
        "claude": {
            "auth_ready": True,
            "model_quota": {
                "claude-opus-5-6-high": {"remaining": 0.8, "status": "ok"},
                "claude-sonnet-5-6-high": {"remaining": 0.8, "status": "ok"},
            },
        },
        "agy": {
            "auth_ready": True,
            "model_quota": {
                "gemini-4-neon-high": {"remaining": 1.0, "status": "ok"},
                "gemini-4-carbon-high": {"remaining": 1.0, "status": "ok"},
            },
        },
        "pi": {
            "auth_ready": True,
            "model_quota": {"github-copilot/gpt-6.3-astra": {"remaining": None, "status": "unknown"}},
        },
    }

    # Same-family harness preference: pi-durable beats native harnesses across all vendors.
    assert best_harness_for(detected, quotas, "claude-opus-5.6")["adapter"] == "pi-durable"
    assert best_harness_for(detected, quotas, "gemini-4-neon")["adapter"] == "pi-durable"
    assert best_harness_for(detected, quotas, "gpt-6.3-astra")["adapter"] == "pi-durable"

    # Model priority stays intact: Claude Sonnet 5.6 (94, on claude only) still beats Gemini 4 Neon (93, on pi-durable).
    quotas_no_opus_or_gpt = {
        **quotas,
        "pi-durable": {
            "auth_ready": True,
            "model_quota": {
                "anthropic/claude-opus-5-6": {"remaining": 0.0, "status": "exhausted"},
                "gemini-app/gemini-neon": {"remaining": None, "status": "unknown"},
                "github-copilot/gpt-6.3-astra": {"remaining": 0.0, "status": "exhausted"},
                "google/gemini-4-hydrogen": {"remaining": None, "status": "metered"},
            },
        },
        "claude": {
            "auth_ready": True,
            "model_quota": {
                "claude-opus-5-6-high": {"remaining": 0.0, "status": "exhausted"},
                "claude-sonnet-5-6-high": {"remaining": 0.8, "status": "ok"},
            },
        },
        "pi": {"auth_ready": True, "model_quota": {"github-copilot/gpt-6.3-astra": {"remaining": 0.0, "status": "exhausted"}}},
    }
    rec = recommend_best(detected, quotas_no_opus_or_gpt)
    assert (rec["adapter"], rec["family"]) == ("claude", "claude-sonnet-5.6")

    # Fallback to respective native harness when pi-durable doesn't support a model (gemini-4-carbon -> agy).
    assert best_harness_for(detected, quotas, "gemini-4-carbon")["adapter"] == "agy"

    # Free-tier Google API key guard inherited from `pi` protects `google/*` without blocking `gemini-app/*`.
    qm = QuotaManager(config_dir=tmp_path)
    qm.billing_prefs = {"pi": "free"}
    relabeled = qm.apply_key_tier(
        "pi-durable",
        {
            "plan": "Claude Pro · Copilot Pro",
            "buckets": [
                {"id": "pi-durable-google", "label": "google · API key", "status": "metered"},
                {"id": "pi-durable-gemini-app", "label": "gemini-app · oauth (pro)", "status": "unknown"},
            ],
            "model_quota": {
                "google/gemini-4-hydrogen": {"group": "Pi Durable · google", "status": "metered"},
                "gemini-app/gemini-neon": {"group": "Pi Durable · gemini-app", "status": "unknown"},
            },
        },
    )
    assert relabeled["plan"] == "Claude Pro · Copilot Pro"
    assert relabeled["model_quota"]["google/gemini-4-hydrogen"]["status"] == "free-tier"
    assert relabeled["model_quota"]["google/gemini-4-hydrogen"]["auto_eligible"] is False
    assert relabeled["model_quota"]["gemini-app/gemini-neon"]["status"] == "unknown"
    assert relabeled["model_quota"]["gemini-app/gemini-neon"].get("auto_eligible") is not False


def test_pi_durable_quota_uses_real_gemini_app_windows_not_antigravity(monkeypatch, tmp_path):
    """pi-durable reads live Gemini App GetUsageInfo windows directly (separate from Antigravity)."""
    import datetime as dt

    from core.harness.adapters import agy as agy_mod
    from core.harness.adapters import claude as claude_mod
    from core.harness.adapters import pi_durable as pd_mod
    from core.harness.quota import QuotaManager

    t_5h = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2, minutes=15)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    t_wk = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3, hours=15)).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    monkeypatch.setattr(pd_mod, "_find_node", lambda override=None: "/usr/bin/node")
    monkeypatch.setattr(pd_mod, "_runtime_installed", lambda: True)
    monkeypatch.setattr(
        pd_mod,
        "_probe_models_and_auth",
        lambda node_bin, force=False: {
            "authStatus": {
                "anthropic": {"ready": True, "authType": "oauth", "source": "auth.json"},
                "gemini-app": {"ready": True, "authType": "oauth", "tier": "pro"},
                "antigravity": {"ready": True, "authType": "oauth", "source": "agy-cli"},
            },
            "models": [
                {"id": "anthropic/claude-opus-5-6", "label": "Claude Opus 5.6"},
                {"id": "gemini-app/gemini-neon", "label": "Gemini Neon"},
                {"id": "gemini-app/gemini-neon-high", "label": "Gemini Neon (High)"},
                {"id": "antigravity/gemini-4-neon-high", "label": "Gemini Neon (High)"},
                {"id": "antigravity/claude-opus-5-5-high", "label": "Claude Opus 5.5 (High)"},
            ],
        },
    )
    monkeypatch.setattr(
        claude_mod.ClaudeAdapter,
        "get_quota",
        lambda self, override_path=None: {
            "plan": "Claude Pro",
            "buckets": [
                {"id": "claude-5h", "window": "5h", "remaining": 0.9, "status": "ok", "reset_time": None},
                {
                    "id": "claude-weekly",
                    "window": "weekly",
                    "remaining": 0.0,
                    "status": "exhausted",
                    "reset_time": "2026-12-31T05:00:00+00:00",
                    "reset_eta": "in 1d 6h",
                    "reset_when": "Thu 12:00 AM",
                },
            ],
        },
    )
    monkeypatch.setattr(
        agy_mod.AgyAdapter,
        "get_quota",
        lambda self, override_path=None: {
            "plan": "Antigravity",
            "buckets": [
                {
                    "id": "gemini-5h",
                    "quota_group": "gemini",
                    "window": "5h",
                    "remaining": 0.65,
                    "status": "ok",
                    "reset_time": t_wk,
                    "reset_eta": "in 3h",
                    "reset_when": "tomorrow 2:39 AM",
                },
                {
                    "id": "3p-weekly",
                    "quota_group": "3p",
                    "window": "weekly",
                    "remaining": 0.0,
                    "status": "exhausted",
                    "reset_time": t_wk,
                    "reset_eta": "in 2d",
                    "reset_when": "Mon 4:09 PM",
                },
            ],
        },
    )
    monkeypatch.setattr(
        pd_mod,
        "_probe_gemini_app_quota",
        lambda node_bin: {
            "ok": True,
            "tier": "pro",
            "usageRows": [
                {
                    "label": "Current usage",
                    "providerPercent": 95.0,
                    "providerTimestamp": t_5h,
                    "groupType": 1,
                    "helpItems": [{"label": "Current usage", "description": "Your usage over a 5-hour window."}],
                },
                {
                    "label": "Weekly limit",
                    "providerPercent": 9.51,
                    "providerTimestamp": t_wk,
                    "groupType": 2,
                    "helpItems": [],
                },
            ],
        },
    )

    adapter = pd_mod.PiDurableAdapter()
    q = adapter.get_quota()
    assert q["plan"] == "Claude Pro · Gemini AI Pro · Antigravity"
    anth_mq = q["model_quota"]["anthropic/claude-opus-5-6"]
    assert anth_mq["status"] == "exhausted"
    assert anth_mq["limiting"] == "weekly"
    assert anth_mq["reset_when"] == "Thu 12:00 AM"

    # gemini-app uses its own real GetUsageInfo (5% left), NEVER Antigravity's 65%.
    gem_mq = q["model_quota"]["gemini-app/gemini-neon-high"]
    assert gem_mq["group"] == "Pi Durable · Gemini App"
    assert gem_mq["quota_group"] == "gemini-app"
    assert gem_mq["status"] == "low"
    assert gem_mq["limiting"] == "5h"
    assert gem_mq["remaining"] == 0.05
    assert gem_mq["five_hour"] == 0.05
    assert gem_mq["weekly"] == 0.9049
    assert gem_mq["reset_time"] == t_5h
    assert "separate from Antigravity" in gem_mq["note"]

    # antigravity/* uses Antigravity's real pool (65% for Gemini, 0% exhausted for 3p Claude).
    ag_gem = q["model_quota"]["antigravity/gemini-4-neon-high"]
    assert ag_gem["group"] == "Pi Durable · Antigravity"
    assert ag_gem["quota_group"] == "antigravity-gemini"
    assert ag_gem["status"] == "ok"
    assert ag_gem["remaining"] == 0.65
    ag_3p = q["model_quota"]["antigravity/claude-opus-5-5-high"]
    assert ag_3p["quota_group"] == "antigravity-3p"
    assert ag_3p["status"] == "exhausted"

    # QuotaManager.live_reset picks up gemini-app's real 5h reset even at 95% used (<=5% left).
    class _Reg:
        def get(self, aid):
            return adapter if aid == "pi-durable" else None

    qm = QuotaManager(tmp_path)
    live = qm.live_reset(_Reg(), "pi-durable", "gemini-app/gemini-neon-high")
    assert live is not None and live.startswith(t_5h[:19])
    # Cooldown on antigravity 3p Claude must never cool down antigravity Gemini or gemini-app.
    qm.record_rate_limit("pi-durable", "antigravity/claude-opus-5-5-high", "third-party quota exhausted")
    assert qm.active_cooldown("pi-durable", "antigravity/claude-sonnet-5-5-high")
    assert not qm.active_cooldown("pi-durable", "antigravity/gemini-4-neon-high")
    assert not qm.active_cooldown("pi-durable", "gemini-app/gemini-neon-high")


def test_build_catalog_splits_per_harness_and_prefers_pi_durable():
    from core.harness.quota import build_catalog

    detected = [
        {
            "id": "pi-durable",
            "available": True,
            "display_name": "Pi Durable",
            "models": [
                {"id": "gemini-app/gemini-neon", "label": "Gemini Neon"},
                {"id": "gemini-app/gemini-neon-low", "label": "Gemini Neon (Low)"},
                {"id": "gemini-app/gemini-neon-high", "label": "Gemini Neon (High)"},
                {"id": "antigravity/gemini-4-neon-high", "label": "Gemini Neon (High) · antigravity"},
                {"id": "google/gemini-4-neon-high", "label": "Gemini 4 Neon (High) · google"},
                {"id": "anthropic/claude-opus-5-6-high", "label": "Claude Opus 5.6 (High)"},
                {"id": "github-copilot/claude-opus-5.6", "label": "Claude Opus 5.6 · github-copilot"},
            ],
        },
        {
            "id": "agy",
            "available": True,
            "display_name": "Antigravity",
            "models": [
                {"id": "gemini-4-neon-low", "label": "Gemini 4 Neon (Low)"},
                {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
            ],
        },
        {
            "id": "claude",
            "available": True,
            "display_name": "Claude Code",
            "models": [
                {"id": "claude-opus-5-6-high", "label": "Claude Opus 5.6 (High)"},
            ],
        },
    ]
    quotas = {
        "pi-durable": {
            "adapter": "pi-durable",
            "auth_ready": True,
            "model_quota": {
                "gemini-app/gemini-neon": {"remaining": 0.8, "status": "ok"},
                "gemini-app/gemini-neon-low": {"remaining": 0.8, "status": "ok"},
                "gemini-app/gemini-neon-high": {"remaining": 0.8, "status": "ok"},
                "antigravity/gemini-4-neon-high": {"remaining": 0.9, "status": "ok"},
                "google/gemini-4-neon-high": {"remaining": None, "status": "key-unknown"},
                "anthropic/claude-opus-5-6-high": {"remaining": 0.8, "status": "ok"},
                "github-copilot/claude-opus-5.6": {"remaining": 0.7, "status": "ok"},
            },
        },
        "agy": {
            "adapter": "agy",
            "auth_ready": True,
            "model_quota": {
                "gemini-4-neon-low": {"remaining": 0.8, "status": "ok"},
                "gemini-4-neon-high": {"remaining": 0.8, "status": "ok"},
            },
        },
        "claude": {
            "adapter": "claude",
            "auth_ready": True,
            "model_quota": {
                "claude-opus-5-6-high": {"remaining": 0.8, "status": "ok"},
            },
        },
    }
    cat = build_catalog(detected, quotas)
    neon_cards = [c for c in cat if c["family"] == "gemini-4-neon"]
    assert [(c["adapter"], c["provider"], c["pill_label"]) for c in neon_cards] == [
        ("pi-durable", "antigravity", "pi-durable · Antigravity"),
        ("pi-durable", "gemini-app", "pi-durable · Gemini App"),
        ("agy", "", "agy · Antigravity"),
        ("pi-durable", "google", "pi-durable · API key"),
    ]
    assert neon_cards[0]["pool_label"] == "Antigravity pool"
    assert neon_cards[1]["pool_label"] == "Gemini App pool"
    assert neon_cards[2]["pool_label"] == "Antigravity pool"
    assert "high" in neon_cards[0]["efforts"]
    assert "high" in neon_cards[1]["efforts"]
    opus_cards = [c for c in cat if c["family"] == "claude-opus-5.6"]
    assert [(c["adapter"], c["provider"], c["pill_label"]) for c in opus_cards] == [
        ("pi-durable", "anthropic", "pi-durable · Anthropic"),
        ("pi-durable", "github-copilot", "pi-durable · Copilot"),
        ("claude", "", "claude"),
    ]


def test_ensure_model_available_migrates_stale_and_preserves_valid():
    import asyncio
    from types import SimpleNamespace
    from core.harness.server import SessionHub

    class _FakeStore:
        def __init__(self):
            self.updates = {}

        def update_session(self, sid, **kwargs):
            self.updates[sid] = kwargs
            return {"id": sid, **kwargs}

    class _FakeRegistry:
        def __init__(self):
            self._adapters = {"pi-durable": object(), "agy": object(), "custom": object()}

        def get(self, aid):
            return self._adapters.get(aid)

        def detect_all(self, overrides=None, force=False, include_models=True):
            return [
                {
                    "id": "pi-durable",
                    "available": True,
                    "display_name": "Pi Durable",
                    "models": [
                        {"id": "gemini-app/gemini-neon-high", "label": "Gemini Neon (High)"},
                    ],
                },
                {
                    "id": "agy",
                    "available": True,
                    "display_name": "Antigravity",
                    "models": [
                        {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
                    ],
                },
                {
                    "id": "custom",
                    "available": True,
                    "display_name": "Custom",
                    "models": [],
                },
            ]

    hub = SessionHub.__new__(SessionHub)
    hub.cfg = SimpleNamespace(data={"adapters": {}})
    hub.store = _FakeStore()
    hub.registry = _FakeRegistry()
    hub.subscribers = {}

    # Stale github-copilot model migrates to pi-durable gemini-app/gemini-neon-high (same adapter -> keeps backend_session_id)
    stale = {"id": "s1", "adapter": "pi-durable", "model": "github-copilot/gemini-4-neon-high", "backend_session_id": "db1"}
    migrated = asyncio.run(hub._ensure_model_available(stale))
    assert migrated["adapter"] == "pi-durable"
    assert migrated["model"] == "gemini-app/gemini-neon-high"
    assert "backend_session_id" not in hub.store.updates["s1"]

    # Valid model stays untouched
    valid = {"id": "s2", "adapter": "agy", "model": "gemini-4-neon-high"}
    res_valid = asyncio.run(hub._ensure_model_available(valid))
    assert res_valid is valid
    assert "s2" not in hub.store.updates

    # So does a model saved without its effort: moving it would lose the agent's own session
    bare = {"id": "s4", "adapter": "agy", "model": "gemini-4-neon"}
    assert asyncio.run(hub._ensure_model_available(bare)) is bare

    # Available adapter that doesn't enumerate models stays untouched
    custom = {"id": "s3", "adapter": "custom", "model": "my-local-model"}
    res_custom = asyncio.run(hub._ensure_model_available(custom))
    assert res_custom is custom
    assert "s3" not in hub.store.updates


def test_schedule_restart_waits_without_killing_active_turns(tmp_path):
    import asyncio
    from types import SimpleNamespace
    from core.harness.server import create_app

    app = create_app(config_dir=tmp_path)

    async def _run():
        srv = SimpleNamespace(should_exit=False)
        app.state.uvicorn_server = srv
        gate = asyncio.Event()

        async def _fake_turn():
            await gate.wait()

        t = asyncio.create_task(_fake_turn())
        app.state.hub.active_tasks["s-active"] = t
        try:
            route = next(r for r in app.routes if getattr(r, "path", "") == "/api/system/restart")
            sched = next(
                c.cell_contents
                for c in (route.endpoint.__closure__ or ())
                if callable(c.cell_contents) and getattr(c.cell_contents, "__name__", "") == "_schedule_restart"
            )
            res = sched(delay=0.15, wait_for_turns=True)
            assert res["status"] == "waiting_for_turns"
            assert res["active_turns"] == 1
            await asyncio.sleep(0.5)
            assert srv.should_exit is False
            assert not t.done()

            # Once the turn completes, restart proceeds cleanly
            gate.set()
            await t
            for _ in range(20):
                if srv.should_exit:
                    break
                await asyncio.sleep(0.1)
            assert srv.should_exit is True
        finally:
            gate.set()
            if not t.done():
                t.cancel()
            if app.state.restart_task and not app.state.restart_task.done():
                app.state.restart_task.cancel()

    asyncio.run(_run())


def test_schedule_restart_immediate_overrides_waiting(tmp_path):
    import asyncio
    from types import SimpleNamespace
    from core.harness.server import create_app

    app = create_app(config_dir=tmp_path)

    async def _run():
        srv = SimpleNamespace(should_exit=False)
        app.state.uvicorn_server = srv
        gate = asyncio.Event()

        async def _fake_turn():
            await gate.wait()

        t = asyncio.create_task(_fake_turn())
        app.state.hub.active_tasks["s-active"] = t
        try:
            route = next(r for r in app.routes if getattr(r, "path", "") == "/api/system/restart")
            sched = next(
                c.cell_contents
                for c in (route.endpoint.__closure__ or ())
                if callable(c.cell_contents) and getattr(c.cell_contents, "__name__", "") == "_schedule_restart"
            )
            res1 = sched(delay=0.15, wait_for_turns=True)
            assert res1["status"] == "waiting_for_turns"
            await asyncio.sleep(0.25)
            assert srv.should_exit is False

            # Explicit wait_for_turns=False (e.g. user clicking Restart in UI) overrides waiting
            res2 = sched(delay=0.15, wait_for_turns=False)
            assert res2["status"] == "restarting"
            for _ in range(20):
                if srv.should_exit:
                    break
                await asyncio.sleep(0.1)
            assert srv.should_exit is True
        finally:
            gate.set()
            if not t.done():
                t.cancel()
            if app.state.restart_task and not app.state.restart_task.done():
                app.state.restart_task.cancel()

    asyncio.run(_run())


def test_pi_durable_wired_as_default_across_server_and_combos() -> None:
    from core.harness.server import EDIT_HOOK_ADAPTERS

    assert "pi-durable" in EDIT_HOOK_ADAPTERS

    data = json.loads((KB_ROOT / "core" / "harness" / "models.json").read_text(encoding="utf-8"))
    combos = data["default_combos"]
    for name in ("knowledge", "code", "general", "cheap"):
        entries = combos[name]
        assert entries[0]["adapter"] == "pi-durable"
        # Every gemini entry that pi-durable supports has a pi-durable twin immediately before it.
        for idx, e in enumerate(entries):
            if e["adapter"] == "gemini":
                assert idx > 0 and entries[idx - 1]["adapter"] == "pi-durable"
                assert entries[idx - 1]["model"] == f"google/{e['model']}"
    # OpenCode's free models: last, for coding only, and only through its own CLI (it refuses other clients).
    free = {name: [e for e in entries if e["model"].startswith("opencode/")] for name, entries in combos.items()}
    assert free.pop("code") == combos["code"][-2:] == [
        {"adapter": "opencode", "model": "opencode/deepseek-v4.1-flash-free"},
        {"adapter": "opencode", "model": "opencode/hy4-flash-free"},
    ]
    assert not any(free.values())


def test_free_opencode_models_are_only_picked_for_coding() -> None:
    """With nothing else left, coding goes to DeepSeek and then Hy4; everything else waits."""
    from core.harness.combos import get_combos, resolve_combo

    left = [
        {"adapter": "opencode", "model": m, "tier": "fast", "status": "free", "remaining": None}
        for m in ("opencode/hy4-flash-free", "opencode/deepseek-v4.1-flash-free")
    ]
    picked = lambda name, **kw: (resolve_combo(name, get_combos({}), left, **kw)["picked"] or {}).get("model")  # noqa: E731
    assert picked("code") == "opencode/deepseek-v4.1-flash-free"
    assert picked("code", exclude={("opencode", "opencode/deepseek-v4.1-flash-free")}) == "opencode/hy4-flash-free"
    for name in ("knowledge", "general", "cheap"):
        assert picked(name) is None and picked(name, task_kind="code") is None


def test_a_provider_at_its_limit_leaves_the_others_on_pi_durable(tmp_path: Path) -> None:
    from core.harness.quota import QuotaManager

    qm = QuotaManager(tmp_path)
    qm.record_rate_limit("pi-durable", "anthropic/claude-opus-5-6", "usage limit reached")
    assert qm.active_cooldown("pi-durable", "anthropic/claude-sonnet-5-6")
    assert not qm.active_cooldown("pi-durable", "gemini-app/gemini-neon")
    qm.record_rate_limit("pi-durable", "gemini-app/gemini-neon", "quota exhausted, or try gemini-helium")
    assert qm.active_cooldown("pi-durable", "gemini-app/gemini-carbon")
    assert not qm.active_cooldown("pi-durable", "gemini-app/gemini-helium")


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_node_runner_discovers_opencode_when_api_key_set(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["PI_CODING_AGENT_DIR"] = str(tmp_path)
    env["OPENCODE_API_KEY"] = "dummy-opencode-key"
    r = subprocess.run([NODE_BIN, str(RUNNER), "--list-models"], capture_output=True, text=True, timeout=20, env=env, check=False)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["authStatus"]["opencode"]["ready"] is True
    assert any(m["id"] == "opencode/deepseek-v4.1-flash-free" for m in data["models"])


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_auth_json_credential_store_concurrent_oauth_refresh_preserves_entry(tmp_path: Path) -> None:
    """Concurrent OAuth refresh (e.g. generation + background compaction) must not wipe auth.json."""
    auth_path = tmp_path / "auth.json"
    auth_path.write_text(
        json.dumps({
            "google": {"type": "api_key", "key": "test-google-key"},
            "gemini-app": {
                "type": "oauth",
                "access": "expired-access",
                "refresh": "refresh-v1",
                "expires": 1,
            },
        }),
        encoding="utf-8",
    )
    script = f"""
import {{ readFileSync }} from "node:fs";
import {{ createModels }} from "@earendil-works/pi-ai/models";
import {{ AuthJsonCredentialStore }} from "{(PI_DURABLE_DIR / 'auth.mjs').as_uri()}";

const authPath = {json.dumps(str(auth_path))};
const store = new AuthJsonCredentialStore(authPath);
const models = createModels({{ credentials: store }});

let refreshCount = 0;
models.setProvider({{
  id: "gemini-app",
  name: "Test Gemini App",
  auth: {{
    oauth: {{
      name: "Test OAuth",
      async login() {{ throw new Error("unused"); }},
      async refresh(cred) {{
        refreshCount += 1;
        await new Promise((r) => setTimeout(r, 40));
        return {{
          ...cred,
          type: "oauth",
          access: `fresh-access-${{refreshCount}}`,
          refresh: `refresh-v${{refreshCount + 1}}`,
          expires: Date.now() + 3600_000,
        }};
      }},
      async toAuth(cred) {{
        return {{ apiKey: cred.access }};
      }},
    }},
  }},
  getModels() {{ return []; }},
}});

// Simulate generation + background compaction both resolving an expired OAuth token simultaneously.
const [a1, a2] = await Promise.all([
  models.getAuth("gemini-app"),
  models.getAuth("gemini-app"),
]);

// Direct modify returning undefined must leave entry unchanged and return current.
const unchanged = await store.modify("gemini-app", async () => undefined);

// Concurrent modify on a different provider must not clobber gemini-app.
await Promise.all([
  store.modify("gemini-app", async (cur) => {{
    await new Promise((r) => setTimeout(r, 30));
    return cur;
  }}),
  store.modify("anthropic", async () => ({{ type: "api_key", key: "test-anth-key" }})),
]);

const beforeDelete = JSON.parse(readFileSync(authPath, "utf8"));
await store.delete("anthropic");
const afterDelete = JSON.parse(readFileSync(authPath, "utf8"));

console.log(JSON.stringify({{
  refreshCount,
  a1: a1?.auth?.apiKey,
  a2: a2?.auth?.apiKey,
  unchangedAccess: unchanged?.access,
  beforeDeleteKeys: Object.keys(beforeDelete).sort(),
  afterDeleteKeys: Object.keys(afterDelete).sort(),
  geminiAccess: afterDelete["gemini-app"]?.access,
}}));
"""
    r = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", script],
        cwd=str(PI_DURABLE_DIR),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert r.returncode == 0, r.stderr or r.stdout
    out = json.loads(r.stdout.strip())
    assert out["refreshCount"] == 1
    assert out["a1"] == "fresh-access-1"
    assert out["a2"] == "fresh-access-1"
    assert out["unchangedAccess"] == "fresh-access-1"
    assert out["beforeDeleteKeys"] == ["anthropic", "gemini-app", "google"]
    assert out["afterDeleteKeys"] == ["gemini-app", "google"]
    assert out["geminiAccess"] == "fresh-access-1"


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_node_runner_gemini_app_quota_reads_mock_package(tmp_path: Path) -> None:
    """`runner.mjs --gemini-app-quota` invokes pi-gemini-app's quota helpers without leaking tokens."""
    pkg = tmp_path / "npm" / "node_modules" / "pi-gemini-app"
    (pkg / "extensions" / "pi").mkdir(parents=True, exist_ok=True)
    (pkg / "src" / "gateway").mkdir(parents=True, exist_ok=True)
    (pkg / "extensions" / "pi" / "provider.js").write_text(
        """
export function createGeminiAppProvider({ createProvider }) {
  return createProvider({
    id: "gemini-app",
    name: "Google Gemini App",
    baseUrl: "https://robinfrontend-pa.googleapis.com",
    auth: {
      oauth: {
        name: "Google Gemini App",
        login: async () => ({ type: "oauth", access: "tok", refresh: "ref", expires: Date.now() + 60000 }),
        refresh: async (c) => ({ ...c, access: "refreshed-tok", expires: Date.now() + 60000 }),
        toAuth: async (c) => ({ apiKey: c.access }),
      },
    },
    models: [],
    api: { streamSimple: () => { throw new Error("unused"); } },
  });
}
""",
        encoding="utf-8",
    )
    (pkg / "src" / "gateway" / "quota-transport.mjs").write_text(
        'export async function fetchGoogleUsageInfo(tok) { if (tok !== "live-tok") throw new Error("bad_tok"); return { payload: Buffer.from("ok") }; }\n',
        encoding="utf-8",
    )
    (pkg / "src" / "gateway" / "quota.mjs").write_text(
        'export function decodeUsageInfo() { return { usageRows: [{ label: "Current usage", providerPercent: 95, providerTimestamp: "2027-01-02T06:11:51.081Z", groupType: 1 }] }; }\n',
        encoding="utf-8",
    )
    (pkg / "src" / "gateway" / "subscription-transport.mjs").write_text(
        'export async function fetchGoogleSubscription() { return { payload: Buffer.from("sub") }; }\n',
        encoding="utf-8",
    )
    (pkg / "src" / "gateway" / "subscription.mjs").write_text(
        'export function decodeSubscription() { return { tier: "pro" }; }\n',
        encoding="utf-8",
    )
    (tmp_path / "auth.json").write_text(
        json.dumps({
            "gemini-app": {
                "type": "oauth",
                "access": "live-tok",
                "refresh": "ref-tok",
                "expires": 9999999999999,
                "subscriptionTier": "pro",
            }
        }),
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["PI_CODING_AGENT_DIR"] = str(tmp_path)
    r = subprocess.run(
        [NODE_BIN, str(RUNNER), "--gemini-app-quota"],
        capture_output=True,
        text=True,
        timeout=20,
        env=env,
        check=False,
    )
    assert r.returncode == 0, r.stderr or r.stdout
    assert "live-tok" not in r.stdout and "ref-tok" not in r.stdout
    out = json.loads(r.stdout.strip())
    assert out["ok"] is True
    assert out["tier"] == "pro"
    assert out["usageRows"][0]["providerPercent"] == 95


@pytest.mark.skipif(not RUNTIME_READY, reason="Node / @earendil-works/pi-durable not installed")
def test_node_runner_discovers_optional_pi_antigravity(tmp_path: Path) -> None:
    """Optional `pi-antigravity` (.ts) under PI_CODING_AGENT_DIR loads via built-in TS strip hook."""
    pkg = tmp_path / "npm" / "node_modules" / "pi-antigravity"
    (pkg / "src" / "acp").mkdir(parents=True, exist_ok=True)
    (pkg / "src" / "models").mkdir(parents=True, exist_ok=True)
    (pkg / "src" / "acp" / "index.ts").write_text(
        """
export const ACP_AUTH_SENTINEL: string = "antigravity-acp";
export function isAgyAvailable(): boolean { return true; }
export async function discoverAcpModels(): Promise<{ catalog: { models: any[] } }> {
  return {
    catalog: {
      models: [{
        id: "gemini-4-neon",
        name: "Gemini Neon",
        reasoning: true,
        thinkingLevelMap: { off: null, minimal: null, low: "low", medium: "medium", high: "high", xhigh: "xhigh", max: null },
        input: ["text", "image"],
        cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
        contextWindow: 1048576,
        maxTokens: 262144,
      }],
    },
  };
}
export class AcpSessionManager { async shutdown(): Promise<void> {} }
export function streamAntigravityAcp(): never { throw new Error("unused"); }
""",
        encoding="utf-8",
    )
    (pkg / "src" / "models" / "index.ts").write_text(
        """
export const PROVIDER_ID: string = "antigravity";
export const PROVIDER_NAME: string = "Antigravity";
let cur: { models: any[] } = { models: [] };
export function getCurrentAntigravityCatalog() { return cur; }
export function resolvedCatalog(next: { models: any[] }) { return next; }
export function applyAntigravityCatalog(next: { models: any[] }) { cur = next; }
export function stampSideTurnCache(models: any[]) { return models; }
""",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["PI_CODING_AGENT_DIR"] = str(tmp_path)
    r = subprocess.run(
        [NODE_BIN, str(RUNNER), "--list-models"],
        capture_output=True,
        text=True,
        timeout=20,
        env=env,
        check=False,
    )
    assert r.returncode == 0, r.stderr or r.stdout
    data = json.loads(r.stdout.strip())
    assert data["authStatus"]["antigravity"]["ready"] is True
    assert data["authStatus"]["antigravity"]["source"] == "agy-cli"
    ids = {m["id"] for m in data["models"]}
    assert "antigravity/gemini-4-neon" in ids
    assert "antigravity/gemini-4-neon-high" in ids
    assert "antigravity/gemini-4-neon-xhigh" in ids
