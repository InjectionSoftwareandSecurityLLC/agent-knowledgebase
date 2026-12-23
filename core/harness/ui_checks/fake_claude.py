#!/usr/bin/env python3
"""Stand-in `claude` CLI for ui_check: replays a fixed stream-json turn (narration, two tools,
final answer) so chat rendering can be checked without spending tokens."""
import json
import sys
import time

if "--version" in sys.argv:
    print("2.1.0 (Claude Code)")
    sys.exit(0)


def out(obj, pause=0.15):
    print(json.dumps(obj), flush=True)
    time.sleep(pause)


out({"type": "system", "subtype": "init", "session_id": "fake-session-1"})
# Only the new prompt picks a mode: injected chat history may quote earlier test prompts.
PROMPT = (sys.argv[-1] if len(sys.argv) > 1 else "").rsplit("[END CONTEXT", 1)[-1]
if "QUOTA-FAR" in PROMPT:
    # Quota fallback check: some code work, then a limit that lasts hours.
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "e1", "name": "Edit", "input": {"file_path": "app.py", "old_string": "a", "new_string": "b"}}]}})
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "e1", "content": "ok"}]}})
    out({"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your 5-hour limit · resets in 4h 30m"})
    sys.exit(1)
if "QUOTA-HIT" in PROMPT:
    # Auto-resume check: Claude Code's real 5-hour-limit wording (a clock time and a zone).
    msg = "You've hit your 5-hour limit · resets 10:20am (America/New_York) · out of usage credits"
    out({"type": "result", "subtype": "success", "is_error": True, "result": msg})
    sys.exit(1)
if "BUSY-ONCE" in PROMPT or "BUSY-ALWAYS" in PROMPT:
    # Overload check: Anthropic's real 529 wording. BUSY-ONCE is busy on the first try only
    # (a marker file per server process remembers the try), BUSY-ALWAYS on every try.
    import os
    import tempfile
    marker = os.path.join(tempfile.gettempdir(), f"kb-fake-busy-{os.getppid()}")
    if "BUSY-ALWAYS" in PROMPT or not os.path.exists(marker):
        if "BUSY-ALWAYS" not in PROMPT:
            open(marker, "w").close()  # BUSY-ONCE: the retry finds it and answers
        out({"type": "result", "subtype": "success", "is_error": True,
             "result": 'API Error: 529 {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}'})
        sys.exit(1)
    os.remove(marker)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "BUSY RECOVERED: answered on the retry."}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "result": "BUSY RECOVERED: answered on the retry."})
    sys.exit(0)
if "PARALLEL-PROBE" in PROMPT:
    # Parallel-chats check: run the claim hook the harness passed in --settings for one probe
    # file (claim only, nothing is written), hold the file a few seconds, then report.
    import os
    import subprocess
    rc, why = "no-hook", ""
    if "--settings" in sys.argv:
        groups = json.loads(sys.argv[sys.argv.index("--settings") + 1])["hooks"]["PreToolUse"]
        hooks = next(g["hooks"][0] for g in groups if "claims.py" in g["hooks"][0]["command"])
        r = subprocess.run(hooks["command"], shell=True, capture_output=True, text=True,
                           input=json.dumps({"tool_name": "Edit", "tool_input": {"file_path": "ui_parallel_probe.txt"}, "cwd": os.getcwd()}),
                           env=dict(os.environ, KB_CLAIM_WAIT="2"))
        rc, why = r.returncode, r.stderr.strip()[:60]
    gate = "gate" if os.environ.get("KB_PARALLEL_DIR") and "[KB-HARNESS PARALLEL]" in sys.argv[-1] else "no-gate"
    time.sleep(6)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": f"PARALLEL rc={rc} {gate} {why}"}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "result": f"PARALLEL rc={rc} {gate} {why}"})
    sys.exit(0)
if "THEME-PROBE" in PROMPT:
    # Domain-theme check: run the injected `kb-theme` helper like a real agent would, hold the
    # turn open so the UI can recolor live, then report the helper's exit code.
    import subprocess
    r = subprocess.run("kb-theme security", shell=True, capture_output=True, text=True)
    time.sleep(3)
    msg = f"THEME rc={r.returncode} {r.stdout.strip()[:60]}{r.stderr.strip()[:60]}"
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": msg}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "result": msg})
    sys.exit(0)
if "DISK-PROBE" in PROMPT:
    # Disk watchdog check: run the hook the harness passed in --settings as if the disk were nearly
    # full. It turns the halt on; the harness must then stop this turn, which would last 60 s.
    import os
    import subprocess
    hooks = json.loads(sys.argv[sys.argv.index("--settings") + 1])["hooks"]["PreToolUse"]
    cmd = next(h["hooks"][0]["command"] for h in hooks if "disk_watchdog.py" in h["hooks"][0]["command"])
    r = subprocess.run(cmd, shell=True, input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "npm install"}}),
                       env=dict(os.environ, KB_DISK_HALT_GB="10000000"), capture_output=True, text=True)
    # Then propose two throwaway folders for cleanup, as an agent would.
    script = cmd.split(" hook")[0]
    for name in ("yes", "no"):
        folder = os.path.join(os.environ["KB_HARNESS_CONFIG_DIR"], "logs", f"kb-disk-probe-{name}")
        os.makedirs(folder, exist_ok=True)
        subprocess.run(f"{script} propose {folder} --why 'made by the UI check'", shell=True, capture_output=True)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": f"hook exit {r.returncode}"}]}})
    time.sleep(60)
    sys.exit(0)
if "SLOW-OPS" in PROMPT:
    # Command-view check: a subagent with one child step, then hold the turn open
    # long enough for the Command view to show it live (the check stops it early).
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a1", "name": "Agent", "input": {"description": "survey files", "prompt": "look"}}]}})
    out({"type": "assistant", "parent_tool_use_id": "a1", "message": {"content": [{"type": "tool_use", "id": "a1-b", "name": "Bash", "input": {"command": "sleep 30"}}]}})
    time.sleep(30)
    sys.exit(0)
out({"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 100, "cache_creation_input_tokens": 900, "cache_read_input_tokens": 5000, "output_tokens": 5}, "content": [{"type": "text", "text": "I'll look at the files first."}]}})
out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}})
out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "a.txt"}]}})
out({"type": "assistant", "message": {"content": [{"type": "text", "text": "Found one file; reading it now."}]}})
out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "a.txt"}}]}})
out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "content": "hello"}]}})
out({"type": "assistant", "message": {"content": [{"type": "text", "text": "FINAL ANSWER: the file says hello."}]}})
out({"type": "result", "subtype": "success", "is_error": False, "result": "FINAL ANSWER: the file says hello.", "num_turns": 3,
     "usage": {"input_tokens": 200, "cache_creation_input_tokens": 1800, "cache_read_input_tokens": 12000, "output_tokens": 300}})
