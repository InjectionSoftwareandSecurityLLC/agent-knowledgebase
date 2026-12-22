"""Tests for core/harness/colab_gpu.py (auth/access checks + start/stop/extend API)."""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.harness.colab_gpu import ColabGpuManager, register


def _write_exec(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _make_fake_colab(tmp_path: Path, mode_file: Path, session_file: Path) -> Path:
    return _write_exec(
        tmp_path / "fake-colab",
        f"""
set -euo pipefail
MODE="$(cat "{mode_file}" 2>/dev/null || echo ok)"
CMD="${{1:-}}"
case "$CMD" in
  usage)
    case "$MODE" in
      signed_out)
        echo "To authorize colab-cli, visit this URL in any browser:" >&2
        echo "EOFError: EOF when reading a line" >&2
        exit 1
        ;;
      no_access)
        echo "[colab] Warning: failed to fetch compute-unit info: 403 Forbidden: Colab is not available for this account" >&2
        exit 1
        ;;
      *)
        echo "Current balance: 12.50 compute units"
        echo "Usage rate: 1.32/hr"
        if [[ -s "{session_file}" ]]; then
          echo "Active assignments: 1"
        else
          echo "Active assignments: 0"
        fi
        ;;
    esac
    ;;
  sessions)
    if [[ -s "{session_file}" ]]; then
      cat "{session_file}"
    else
      echo "No active sessions."
    fi
    ;;
  *)
    echo "ok"
    ;;
esac
""",
    )


def _make_fake_script(tmp_path: Path, session_file: Path, log_file: Path) -> Path:
    return _write_exec(
        tmp_path / "fake-colab-deepseek",
        f"""
set -euo pipefail
echo "$*" >> "{log_file}"
PROF="free"
if [[ "${{1:-}}" == "--a100" ]]; then PROF="a100"; shift; fi
if [[ "${{1:-}}" == "--free" ]]; then PROF="free"; shift; fi
if [[ "${{1:-}}" == "--profile" ]]; then PROF="${{2:-free}}"; shift 2; fi
CMD="${{1:-}}"
shift || true
case "$CMD" in
  up)
    echo "Provisioning Colab session..."
    if [[ "$PROF" == "a100" ]]; then
      echo "[deepseek] gpu-a100-1 | Hardware: A100 | Shape: High-RAM | Variant: GPU" > "{session_file}"
    elif [[ "$PROF" == "free" ]]; then
      echo "[deepseek-free] gpu-t4-1 | Hardware: T4 | Shape: Standard | Variant: GPU" > "{session_file}"
    else
      echo "[colab-$PROF] gpu-l4-1 | Hardware: L4 | Shape: Standard | Variant: GPU" > "{session_file}"
    fi
    echo "$PROF" > "$COLAB_DEEPSEEK_STATE_DIR/active-profile"
    echo "connected $(date +%s)" > "$COLAB_DEEPSEEK_STATE_DIR/tunnel.state"
    echo "$$" > "$COLAB_DEEPSEEK_STATE_DIR/tunnel.pid"
    echo "Server ready."
    ;;
  stop)
    : > "{session_file}"
    rm -f "$COLAB_DEEPSEEK_STATE_DIR/active-profile"
    echo "stopped $(date +%s)" > "$COLAB_DEEPSEEK_STATE_DIR/tunnel.state"
    echo "Stopping Colab session..."
    ;;
  extend)
    if [[ ! -s "{session_file}" ]]; then
      echo "extend: session is not running" >&2
      exit 1
    fi
    echo "Auto-stop in ${{1:-60}} min"
    ;;
  restart)
    echo "Restarted llama-server"
    ;;
  reset-tunnel)
    echo "Tunnel ready: http://127.0.0.1:11434"
    ;;
esac
""",
    )


def _make_app(mgr: ColabGpuManager) -> FastAPI:
    app = FastAPI()

    def _no_auth(request, auth_cfg=None, check_csrf=False):
        return {"ok": True}

    register(app, None, _no_auth, manager=mgr)
    return app


def test_colab_missing_cli_blocks_start(tmp_path: Path):
    mgr = ColabGpuManager(
        colab_bin="",
        script_path=tmp_path / "missing",
        state_dir=tmp_path / "state",
        token_checker=_async_val(False),
        health_checker=_async_health(False),
    )
    client = TestClient(_make_app(mgr))
    st = client.get("/api/system/colab").json()
    assert st["installed"] is False
    assert st["signed_in"] is False
    assert st["colab_access"] is False
    assert st["state"] == "blocked"

    r = client.post("/api/system/colab/start", json={"profile": "free"})
    assert r.status_code == 503


def test_colab_signed_out_blocks_start(tmp_path: Path):
    mode = tmp_path / "mode"
    sess = tmp_path / "sessions"
    log = tmp_path / "calls.log"
    mode.write_text("signed_out", encoding="utf-8")
    fake_colab = _make_fake_colab(tmp_path, mode, sess)
    fake_script = _make_fake_script(tmp_path, sess, log)

    # First: no keyring/token at all
    mgr = ColabGpuManager(
        colab_bin=str(fake_colab),
        script_path=fake_script,
        state_dir=tmp_path / "state",
        token_checker=_async_val(False),
        health_checker=_async_health(False),
    )
    client = TestClient(_make_app(mgr))
    st = client.get("/api/system/colab").json()
    assert st["installed"] is True
    assert st["signed_in"] is False
    assert st["colab_access"] is False
    assert st["auth_state"] == "signed_out"
    assert client.post("/api/system/colab/start", json={"profile": "free"}).status_code == 412

    # Second: stale token present, but `colab usage` asks to authorize
    mgr2 = ColabGpuManager(
        colab_bin=str(fake_colab),
        script_path=fake_script,
        state_dir=tmp_path / "state",
        token_checker=_async_val(True),
        health_checker=_async_health(False),
    )
    client2 = TestClient(_make_app(mgr2))
    st2 = client2.get("/api/system/colab").json()
    assert st2["signed_in"] is False
    assert st2["colab_access"] is False
    assert st2["auth_state"] == "signed_out"
    assert client2.post("/api/system/colab/start", json={"profile": "free"}).status_code == 412


def test_colab_no_access_blocks_start(tmp_path: Path):
    mode = tmp_path / "mode"
    sess = tmp_path / "sessions"
    log = tmp_path / "calls.log"
    mode.write_text("no_access", encoding="utf-8")
    fake_colab = _make_fake_colab(tmp_path, mode, sess)
    fake_script = _make_fake_script(tmp_path, sess, log)

    mgr = ColabGpuManager(
        colab_bin=str(fake_colab),
        script_path=fake_script,
        state_dir=tmp_path / "state",
        token_checker=_async_val(True),
        health_checker=_async_health(False),
    )
    client = TestClient(_make_app(mgr))
    st = client.get("/api/system/colab").json()
    assert st["signed_in"] is True
    assert st["colab_access"] is False
    assert st["auth_state"] == "no_access"
    r = client.post("/api/system/colab/start", json={"profile": "free"})
    assert r.status_code == 403


def test_colab_start_extend_stop_lifecycle(tmp_path: Path):
    mode = tmp_path / "mode"
    sess = tmp_path / "sessions"
    log = tmp_path / "calls.log"
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    mode.write_text("ok", encoding="utf-8")
    fake_colab = _make_fake_colab(tmp_path, mode, sess)
    fake_script = _make_fake_script(tmp_path, sess, log)

    healthy_flag = {"up": False}

    async def fake_health(_port: int) -> bool:
        return healthy_flag["up"]

    mgr = ColabGpuManager(
        colab_bin=str(fake_colab),
        script_path=fake_script,
        state_dir=state_dir,
        token_checker=_async_val(True),
        health_checker=fake_health,
    )
    client = TestClient(_make_app(mgr))

    st0 = client.get("/api/system/colab").json()
    assert st0["signed_in"] is True
    assert st0["colab_access"] is True
    assert st0["balance"] == "12.50 compute units"
    assert st0["state"] == "stopped"

    # Extend while stopped -> 409
    assert client.post("/api/system/colab/extend", json={"minutes": 60}).status_code == 409

    # Start -> runs fake script -> session exists + healthy
    healthy_flag["up"] = True
    r_start = client.post("/api/system/colab/start", json={"profile": "free"})
    assert r_start.status_code == 200
    # Wait briefly for bg task to finish
    import time
    for _ in range(30):
        st1 = client.get("/api/system/colab?refresh=1").json()
        if st1["state"] == "running":
            break
        time.sleep(0.1)
    assert st1["state"] == "running"
    assert st1["hardware"] == "T4"
    assert st1["running"] is True

    # Extend while running -> 200
    r_ext = client.post("/api/system/colab/extend", json={"minutes": 90})
    assert r_ext.status_code == 200
    assert "90 min" in r_ext.json()["last_line"]

    # Stop -> stopped
    healthy_flag["up"] = False
    r_stop = client.post("/api/system/colab/stop", json={"profile": "free"})
    assert r_stop.status_code == 200
    assert r_stop.json()["running"] is False
    assert r_stop.json()["state"] == "stopped"


def test_colab_custom_profile_crud_and_per_profile_live_status(tmp_path: Path):
    mode = tmp_path / "mode"
    sess = tmp_path / "sessions"
    log = tmp_path / "calls.log"
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    mode.write_text("ok", encoding="utf-8")
    fake_colab = _make_fake_colab(tmp_path, mode, sess)
    fake_script = _make_fake_script(tmp_path, sess, log)

    async def fake_props(_port: int):
        return {"model_alias": "qwen3-32b", "n_ctx": 65536, "total_slots": 2}

    mgr = ColabGpuManager(
        colab_bin=str(fake_colab),
        script_path=fake_script,
        state_dir=state_dir,
        token_checker=_async_val(True),
        health_checker=_async_health(True),
        props_checker=fake_props,
    )
    client = TestClient(_make_app(mgr))

    # Add a custom model profile
    r_add = client.post("/api/system/colab/profiles", json={
        "id": "qwen32b",
        "label": "L4 · Qwen3 32B",
        "gpu": "L4",
        "hf_repo": "Qwen/Qwen3-32B-GGUF",
        "hf_file": "Qwen3-32B-Q4_K_M.gguf",
        "model": "qwen3-32b",
        "ctx_size": 65536,
        "default_minutes": 120,
        "sync_pi": False,
    })
    assert r_add.status_code == 200
    pids = [p["id"] for p in r_add.json()["profiles"]]
    assert pids == ["free", "a100", "qwen32b"]

    # Simulate only qwen32b live in Colab -> free & a100 stay stopped, qwen32b is running!
    sess.write_text("[colab-qwen32b] gpu-l4-1 | Hardware: L4 | Shape: Standard | Variant: GPU\n", encoding="utf-8")
    st = client.get("/api/system/colab?refresh=1").json()
    by_id = {p["id"]: p for p in st["profiles"]}
    assert by_id["free"]["state"] == "stopped"
    assert by_id["a100"]["state"] == "stopped"
    assert by_id["qwen32b"]["state"] == "running"
    assert by_id["qwen32b"]["live_n_ctx"] == 65536

    # Reset tunnel works for custom profile
    r_tun = client.post("/api/system/colab/tunnel", json={"profile": "qwen32b"})
    assert r_tun.status_code == 200

    # Refuses delete while live
    assert client.delete("/api/system/colab/profiles/qwen32b").status_code == 409

    # Stop & delete custom profile; built-in stays protected
    sess.write_text("", encoding="utf-8")
    assert client.delete("/api/system/colab/profiles/qwen32b").status_code == 200
    assert client.delete("/api/system/colab/profiles/free").status_code == 400


def _async_val(v: bool):
    async def _fn() -> bool:
        return v

    return _fn


def _async_health(v: bool):
    async def _fn(_port: int) -> bool:
        return v

    return _fn
