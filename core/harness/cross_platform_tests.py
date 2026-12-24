"""Cross-platform and Phase 3/4 abstraction tests for KB Harness.

Covers:
- `plugins.py` (PluginRegistry asset injection, CSP aggregation, summary)
- `persona.py` (neutral default "Assistant" vs custom configured persona)
- `model_registry.py` (bundled models.json + user override deep merge)
- `kb_api.py` (first-run identity stub detection & save_identity)
- `adapters/base.py` `PushGuardEnv` Windows `.cmd` shim generation & `os.pathsep`
- `core/skills/setup/install.py` cross-platform router discovery & pointer sync
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.harness.adapters.base import PushGuardEnv, RunRequest
from core.harness.kb_api import _kb_python, get_identity, save_identity
from core.harness.model_registry import default_combos, load_registry, local_llm_defaults, pricing_table
from core.harness.persona import DEFAULT_PERSONA_NAME, load_persona
from core.harness.plugins import HarnessPlugin, PluginRegistry
from core.skills.setup import install as kb_install


class CrossPlatformAndAbstractionTests(unittest.TestCase):
    def test_persona_defaults_neutral_and_honors_config(self):
        p_default = load_persona({})
        self.assertEqual(p_default.display_name, DEFAULT_PERSONA_NAME)
        self.assertEqual(p_default.effective_greeting, "Assistant here.")
        self.assertIn("Answer as Assistant", p_default.effective_voice_prompt)

        p_custom = load_persona({"persona": {"name": "Atlas", "aliases": ["Hey Atlas"], "greeting": "Atlas online."}})
        self.assertEqual(p_custom.display_name, "Atlas")
        self.assertEqual(p_custom.effective_greeting, "Atlas online.")
        self.assertEqual(p_custom.wake_phrases, ["Atlas", "Hey Atlas"])

    def test_plugin_registry_injects_assets_and_csp(self):
        reg = PluginRegistry()
        reg.add(HarnessPlugin(
            id="core_ui", label="UI", description="UI",
            css_assets=["/static/a.css"], js_assets=["/static/a.js"],
            csp_fn=lambda: ["https://api.example.com"],
        ))
        reg.add(HarnessPlugin(
            id="disabled_mod", label="Off", description="Off", enabled=False,
            js_assets=["/static/off.js"],
        ))
        html = "<html><head></head><body><h1>Hi</h1></body></html>"
        out = reg.inject_html_assets(html)
        self.assertIn('/static/a.css', out)
        self.assertIn('/static/a.js', out)
        self.assertNotIn('/static/off.js', out)
        self.assertEqual(reg.csp_connect_src(), ["https://api.example.com"])
        self.assertEqual(len(reg.summary()), 2)

    def test_model_registry_loads_defaults_and_merges_user_override(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_dir = Path(td)
            self.assertIn("cheap", default_combos(cfg_dir))
            self.assertTrue(len(local_llm_defaults(cfg_dir)) >= 1)
            self.assertIn("claude-sonnet", pricing_table(cfg_dir))

            (cfg_dir / "models.json").write_text(json.dumps({
                "pricing_per_million_usd": {"custom-model": {"input": 1.0, "output": 2.0}}
            }), encoding="utf-8")
            merged = load_registry(cfg_dir)
            self.assertIn("custom-model", merged["pricing_per_million_usd"])
            self.assertIn("claude-sonnet", merged["pricing_per_million_usd"])

    def test_identity_stub_and_save(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "core").mkdir()
            (root / "core" / "identity.md").write_text("- **Name:** <your name>\n", encoding="utf-8")
            st0 = get_identity(root)
            self.assertFalse(st0["configured"])

            st1 = save_identity(root, name="Alex Rivera", alias="arivera", title="Security Engineer")
            self.assertTrue(st1["configured"])
            self.assertEqual(st1["name"], "Alex Rivera")
            self.assertEqual(st1["alias"], "arivera")

    def test_push_guard_env_windows_cmd_shims(self):
        req = RunRequest(
            session_id="s1",
            prompt="hi",
            workspace_path=str(REPO_ROOT),
            kb_root=str(REPO_ROOT),
            theme_inbox_dir="/tmp/inbox",
            theme_token="tok",
        )
        with mock.patch("core.harness.adapters.base.sys.platform", "win32"), \
             mock.patch("core.harness.adapters.base.os.pathsep", ";"), \
             mock.patch("core.harness.adapters.base.shutil.which", return_value="C:\\Program Files\\Git\\bin\\git.exe"):
            with PushGuardEnv(allow_push=False, req=req) as env:
                shim_dir = env["PATH"].split(";")[0]
                self.assertTrue(os.path.isfile(os.path.join(shim_dir, "git.cmd")))
                self.assertTrue(os.path.isfile(os.path.join(shim_dir, "kb-tool.cmd")))
                self.assertTrue(os.path.isfile(os.path.join(shim_dir, "kb-theme.cmd")))
                git_cmd = Path(shim_dir, "git.cmd").read_text(encoding="utf-8")
                self.assertIn('if "0"=="0"', git_cmd)

    def test_kb_python_windows_path(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            win_py = root / ".venv" / "Scripts" / "python.exe"
            win_py.parent.mkdir(parents=True)
            win_py.write_text("", encoding="utf-8")
            with mock.patch("core.harness.kb_api.sys.platform", "win32"):
                self.assertEqual(_kb_python(root), str(win_py))

    def test_unified_installer_discovers_routers_and_syncs_pointer(self):
        routers = kb_install.discover_routers(REPO_ROOT)
        self.assertIn("knowledgebase", routers)
        self.assertIn("engineering", routers)
        self.assertIn("offensive_security", routers)
        self.assertIn("defensive_security", routers)
        with tempfile.TemporaryDirectory() as td:
            md = Path(td) / "CLAUDE.md"
            block = kb_install.pointer_block(REPO_ROOT)
            self.assertEqual(kb_install.sync_pointer_file(md, block, check_only=False), [])
            self.assertEqual(kb_install.sync_pointer_file(md, block, check_only=True), [])

    def test_server_create_app_openapi_and_get_routes(self):
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("fastapi/httpx not installed in this environment")
        from core.harness.server import create_app
        # Setup writes to core/ (state, tasks, identity), so it gets a throwaway KB, never the real one.
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as kb:
            state = Path(kb, "core", "state.md")
            state.parent.mkdir()
            state.write_text("| Key | Value |\n|---|---|\n| app_workspace | `~/my-apps` |\n", encoding="utf-8")
            app = create_app(config_dir=Path(td), kb_root=Path(kb))
            schema = app.openapi()
            self.assertGreater(len(schema.get("paths", {})), 50)
            with TestClient(
                app,
                base_url="http://127.0.0.1:8787",
                client=("127.0.0.1", 50000),
                raise_server_exceptions=False,
            ) as client:
                r = client.post(
                    "/api/setup/init",
                    json={"password": "test-password-12345", "enable_totp": False},
                )
                self.assertEqual(r.status_code, 200, r.text)
                client.headers["X-KB-Page-Key"] = r.headers["X-KB-Page-Key"]  # as static/page_key.js does
                self.assertIn("| app_workspace | `~/my-apps` |", state.read_text(encoding="utf-8"), "blank keeps the choice")
                again = client.post("/api/setup/init", json={"password": "test-password-12345", "enable_totp": False},
                                    headers={"X-CSRF-Token": r.json()["csrf_token"]})
                self.assertEqual(again.status_code, 200, "the wizard's step back and save again")
                r = again
                client.headers["X-KB-Page-Key"] = r.headers["X-KB-Page-Key"]
                r = client.post("/api/settings/persona", json={"name": "Ada", "aliases": ["Hey Ada"]},
                                headers={"X-CSRF-Token": r.json()["csrf_token"]})
                self.assertEqual(r.status_code, 200, r.text)
                self.assertIn("| agent_name | Ada (aliases: Hey Ada) |", state.read_text(encoding="utf-8"))
                self.assertEqual(client.get("/api/plugins").status_code, 200)
                self.assertEqual(client.get("/api/identity").status_code, 200)
                for route in app.routes:
                    path = getattr(route, "path", "")
                    methods = getattr(route, "methods", set()) or set()
                    if "GET" not in methods or "{" in path or path.startswith("/static") or path.startswith("/lk") or path.startswith("/wiki-site"):
                        continue
                    resp = client.get(path)
                    self.assertLess(resp.status_code, 500, f"5xx on GET {path}: {resp.text[:200]}")

    def test_agent_programs_install_without_root_where_npm_belongs_to_root(self):
        from core.harness.adapters import _installer as inst

        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ), mock.patch.object(inst.Path, "home", return_value=Path(td) / "me"), \
                mock.patch.object(inst.sys, "platform", "linux"):
            os.environ.pop("NPM_CONFIG_PREFIX", None)
            modules = Path(td, "usr/lib/node_modules")
            modules.mkdir(parents=True)
            npm = str(Path(td, "usr/bin/npm"))
            allow = "--allow-scripts=@anthropic-ai/claude-code"  # npm 12 leaves a stub without it
            with mock.patch.object(inst, "_find_npm", return_value=npm):
                self.assertEqual(inst._install_plan("claude")["argv"], [npm, "install", "-g", allow, "@anthropic-ai/claude-code"])
                with mock.patch.object(inst.os, "access", return_value=False):
                    plan = inst._install_plan("claude")
            self.assertEqual(plan["argv"], [npm, "install", "-g", "--prefix", str(Path(td, "me/.local")), allow, "@anthropic-ai/claude-code"])
            self.assertIn("--prefix ~/.local", plan["install_cmd"])

    def test_adapter_installer_plans_cross_platform(self):
        from core.harness.adapters import _installer as inst

        with mock.patch.object(inst.sys, "platform", "linux"), \
             mock.patch.object(inst.shutil, "which", side_effect=lambda x: f"/usr/bin/{x}" if x in ("bash", "curl") else None):
            p = inst._install_plan("opencode")
            self.assertTrue(p["installable"])
            self.assertIn("opencode.ai/install", p["install_cmd"])
            self.assertIsNotNone(p["argv"])

        with mock.patch.object(inst.sys, "platform", "win32"), \
             mock.patch.object(inst.shutil, "which", side_effect=lambda x: "C:\\Program Files\\nodejs\\npm.cmd" if x == "npm.cmd" else None):
            p = inst._install_plan("opencode")
            self.assertTrue(p["installable"])
            self.assertEqual(p["install_cmd"], "npm install -g opencode-ai")
            self.assertEqual(p["argv"][0], "C:\\Program Files\\nodejs\\npm.cmd")

        self.assertFalse(inst._install_plan("agy")["installable"])

    def test_provider_keys_are_private_from_the_first_byte(self):
        from core.harness.adapters import _installer as inst
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}):
            path = inst.provider_keys_path(Path(d))
            with mock.patch.object(inst.os, "replace", side_effect=OSError("stop here")), self.assertRaises(OSError):
                inst.save_provider_key(Path(d), "KB_TEST_KEY", "v1")
            self.assertEqual({p.stat().st_mode & 0o777 for p in Path(d).iterdir()}, {0o600})
            inst.save_provider_key(Path(d), "KB_TEST_KEY", "v2")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(inst.load_provider_keys(Path(d)), {"KB_TEST_KEY": "v2"})
            self.assertEqual([p.name for p in Path(d).iterdir()], [path.name])

    @unittest.skipIf(sys.platform == "win32", "shell stand-ins")
    def test_colab_sign_in_uses_whichever_keystore_the_system_has(self):
        import asyncio
        from core.harness import colab_gpu
        with tempfile.TemporaryDirectory() as d:
            env = {"HOME": d, "PATH": d, "KB_HARNESS_CONFIG_DIR": d}
            for system, program in (("darwin", "security"), ("linux", "secret-tool")):
                with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(colab_gpu.sys, "platform", system):
                    self.assertFalse(asyncio.run(colab_gpu._default_has_google_token()), "no keystore: a plain no")
                    tool = Path(d) / program
                    for body, want in (("exit 0", True), ("exit 1", False)):
                        tool.write_text(f"#!/bin/sh\n{body}\n")
                        tool.chmod(0o755)
                        self.assertEqual(asyncio.run(colab_gpu._default_has_google_token()), want)
                    tool.write_text("#!/bin/sh\nexec /bin/sleep 30\n")
                    self.assertFalse(asyncio.run(colab_gpu._exits_zero(program, timeout=0.3)), "a locked keyring")

    def test_backup_export_import_roundtrip_and_safety(self):
        import io
        import json
        import tarfile
        from core.harness.backup import create_backup_archive, restore_backup_archive

        with tempfile.TemporaryDirectory() as src_td, tempfile.TemporaryDirectory() as dst_td:
            src_cfg = Path(src_td) / "cfg"
            src_kb = Path(src_td) / "kb"
            src_cfg.mkdir()
            (src_kb / "core").mkdir(parents=True)
            (src_kb / "wiki" / "engineering").mkdir(parents=True)
            (src_cfg / "config.json").write_text(json.dumps({
                "kb_root": str(src_kb),
                "auth": {"initialized": True},
                "adapters": {"enabled": ["opencode", "claude"]},
                "workspaces": [{"id": "kb", "name": "KB", "path": str(src_kb)}],
            }), encoding="utf-8")
            (src_kb / "core" / "identity.md").write_text("- **Name:** Ada\n", encoding="utf-8")
            (src_kb / "wiki" / "engineering" / "note.md").write_text("# Note\n", encoding="utf-8")

            raw, manifest = create_backup_archive(src_cfg, src_kb)
            self.assertEqual(manifest["version"], 1)
            self.assertGreaterEqual(manifest["stats"]["kb_files"], 2)

            dst_cfg = Path(dst_td) / "cfg"
            dst_kb = Path(dst_td) / "kb"
            dst_kb.mkdir()
            res = restore_backup_archive(
                raw,
                dst_cfg,
                dst_kb,
                detected_adapters=[
                    {"id": "opencode", "display_name": "OpenCode", "available": True, "installable": True},
                    {"id": "claude", "display_name": "Claude Code", "available": False, "installable": True, "install_cmd": "npm install -g @anthropic-ai/claude-code"},
                ],
            )
            self.assertTrue(res["ok"])
            self.assertEqual((dst_kb / "wiki" / "engineering" / "note.md").read_text(encoding="utf-8"), "# Note\n")
            restored_cfg = json.loads((dst_cfg / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(restored_cfg["kb_root"], str(dst_kb))
            self.assertEqual([m["id"] for m in res["missing_adapters"]], ["claude"])
            self.assertTrue(any(a["id"] == "claude" for a in res["auth_checklist"]))

            # Path traversal archive must be rejected
            bad_buf = io.BytesIO()
            with tarfile.open(fileobj=bad_buf, mode="w:gz") as tf:
                m_bytes = json.dumps({"version": 1}).encode()
                ti = tarfile.TarInfo("kb_bundle_manifest.json")
                ti.size = len(m_bytes)
                tf.addfile(ti, io.BytesIO(m_bytes))
                evil = tarfile.TarInfo("config/../../evil.txt")
                evil.size = 1
                tf.addfile(evil, io.BytesIO(b"x"))
            # Should ignore or reject traversal; evil.txt must never be written outside dst_cfg
            restore_backup_archive(bad_buf.getvalue(), dst_cfg, dst_kb)
            self.assertFalse((Path(dst_td) / "evil.txt").exists())

    def test_custom_voice_cross_platform_engines(self):
        from core.harness.livekit_agent import custom_voice as cv

        with mock.patch.object(cv, "is_apple_silicon", return_value=False), \
             mock.patch.object(cv, "engine_installed", side_effect=lambda eid: eid == "chatterbox_torch"):
            st = cv.status()
            self.assertTrue(st["platform_supported"])
            self.assertEqual(st["install_pkg"], "chatterbox-tts")
            self.assertTrue(st["installed"])
            self.assertEqual(st["engine"], "chatterbox_torch")
            self.assertEqual([e["id"] for e in st["engines"]], ["chatterbox_torch", "f5_torch", "pocket"])

        with mock.patch.object(cv, "is_apple_silicon", return_value=True), \
             mock.patch.object(cv, "engine_installed", return_value=False):
            st = cv.status()
            self.assertTrue(st["platform_supported"])
            self.assertEqual(st["install_pkg"], "mlx-audio")
            self.assertFalse(st["installed"])
            self.assertEqual([e["id"] for e in st["engines"]], ["chatterbox", "qwen3", "f5"])

    def test_copilot_disabled_filter_plan_expiry_and_quota(self):
        import io
        import json
        from core.harness.adapters import pi as pi_mod

        class _Resp:
            def __init__(self, payload):
                self._b = json.dumps(payload).encode("utf-8")

            def read(self):
                return self._b

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with tempfile.TemporaryDirectory() as td:
            adir = Path(td)
            (adir / "auth.json").write_text(json.dumps({
                "github-copilot": {"type": "oauth", "refresh": "gho_test", "access": "tok_test", "expires": 9999999999000}
            }), encoding="utf-8")

            pi_mod._invalidate_copilot_caches()
            pi_mod._COPILOT_USER_CACHE.update({"ts": 0.0, "data": None, "plan_key": None})

            user_paid = {
                "copilot_plan": "individual_max",
                "access_type_sku": "max_monthly_subscriber_quota",
                "chat_enabled": True,
                "quota_reset_date_utc": "2027-01-01T00:00:00.000Z",
                "quota_snapshots": {
                    "chat": {"unlimited": True, "percent_remaining": 100.0},
                    "premium_interactions": {
                        "unlimited": False, "percent_remaining": 0.0, "credits_used": 20005,
                        "entitlement": 20000, "remaining": -6, "overage_permitted": False,
                    },
                },
            }
            models_payload = {
                "data": [
                    {"id": "claude-sonnet-5.6", "model_picker_enabled": True, "capabilities": {"type": "chat"}, "policy": {"state": "enabled"}},
                    {"id": "mai-code-2.1", "model_picker_enabled": True, "capabilities": {"type": "chat"}, "policy": {"state": "disabled"}},
                    {"id": "gpt-4.1", "model_picker_enabled": True, "capabilities": {"type": "chat"}, "policy": None},
                ]
            }

            def fake_open(req, timeout=6):
                url = req.full_url if hasattr(req, "full_url") else str(req)
                if "copilot_internal/user" in url:
                    return _Resp(user_paid)
                return _Resp(models_payload)

            with mock.patch.object(pi_mod.urllib.request, "urlopen", side_effect=fake_open):
                live = pi_mod._live_copilot_models(adir, force=True)
                self.assertEqual(live, {"claude-sonnet-5.6", "gpt-4.1"})
                res = pi_mod._build_copilot_quota(adir, [
                    {"id": "github-copilot/claude-sonnet-5.6"},
                    {"id": "github-copilot/gpt-4.1"},
                ])
                self.assertIsNotNone(res)
                buckets, mq, plan = res
                self.assertEqual(plan, "Copilot Pro+")
                self.assertEqual(mq["github-copilot/claude-sonnet-5.6"]["status"], "exhausted")
                self.assertEqual(mq["github-copilot/gpt-4.1"]["status"], "ok")
                self.assertTrue(any(b["id"] == "pi-github-copilot-premium" and b["status"] == "exhausted" for b in buckets))

            # Simulate subscription expiring to free tier -> cache invalidates automatically
            user_free = {
                "copilot_plan": "free",
                "access_type_sku": "free_limited_copilot",
                "chat_enabled": True,
                "quota_reset_date_utc": "2027-01-24T00:00:00.000Z",
                "quota_snapshots": {
                    "chat": {"unlimited": False, "percent_remaining": 80.0, "entitlement": 50, "remaining": 40},
                },
            }

            def fake_open_free(req, timeout=6):
                url = req.full_url if hasattr(req, "full_url") else str(req)
                if "copilot_internal/user" in url:
                    return _Resp(user_free)
                return _Resp({"data": [{"id": "gpt-4.1", "model_picker_enabled": True, "capabilities": {"type": "chat"}}]})

            with mock.patch.object(pi_mod.urllib.request, "urlopen", side_effect=fake_open_free):
                res_free = pi_mod._build_copilot_quota(adir, [{"id": "github-copilot/gpt-4.1"}])
                self.assertIsNotNone(res_free)
                _, mq_free, plan_free = res_free
                self.assertEqual(plan_free, "Copilot Free")
                self.assertAlmostEqual(mq_free["github-copilot/gpt-4.1"]["remaining"], 0.8)
                # Cache was invalidated by plan change, so _live_copilot_models fetches the new free list
                self.assertIsNone(pi_mod._COPILOT_LIVE_CACHE["ids"])
                live_free = pi_mod._live_copilot_models(adir)
                self.assertEqual(live_free, {"gpt-4.1"})


if __name__ == "__main__":
    unittest.main()
