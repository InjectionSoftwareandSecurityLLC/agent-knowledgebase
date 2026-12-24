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
# The harness writes the prompt, and anything said during the turn, to stdin as JSON lines.
SENT = json.loads(sys.stdin.readline())["message"]["content"][0]["text"]
PROMPT = SENT.rsplit("[END CONTEXT", 1)[-1]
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
    gate = "gate" if os.environ.get("KB_PARALLEL_DIR") and "[KB-HARNESS PARALLEL]" in SENT else "no-gate"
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
        folder = os.path.join(os.environ["KB_HARNESS_CONFIG_DIR"], "logs", f"kb-disk-probe-{name}-{os.getpid()}")  # its own each time: a "no" is remembered
        os.makedirs(folder, exist_ok=True)
        subprocess.run(f"{script} propose {folder} --why 'made by the UI check'", shell=True, capture_output=True)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": f"hook exit {r.returncode}"}]}})
    time.sleep(60)
    sys.exit(0)
if "AGENT-CHAT" in PROMPT:
    # Talking to agents: a subagent ("Survey") that started its own ("Deep dive"), each with the files the
    # real CLI keeps, the real hooks run for the inner one, and stdin read for messages and stop requests.
    import os
    import pathlib
    import select
    import subprocess
    import uuid

    sid = str(uuid.uuid4())
    home = pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / "fake" / sid / "subagents"
    home.mkdir(parents=True)
    hooks = json.loads(sys.argv[sys.argv.index("--settings") + 1])["hooks"]
    ids = {"survey": "a" + uuid.uuid4().hex[:16], "deep": "a" + uuid.uuid4().hex[:16]}

    def row(who, kind, content, **extra):
        with open(home / f"agent-{ids[who]}.jsonl", "a") as fh:
            fh.write(json.dumps({"type": kind, "isSidechain": True, "agentId": ids[who], "sessionId": sid,
                                 "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "message": {"role": kind, "model": "claude-haiku-5-5", "content": content}, **extra}) + "\n")

    def meta(who, **extra):
        parent = {"parentAgentId": ids["survey"]} if who == "deep" else {}
        name = {"survey": "Survey the files", "deep": "Deep dive"}[who]
        (home / f"agent-{ids[who]}.meta.json").write_text(json.dumps(
            {"agentType": "general-purpose", "description": name, "toolUseId": f"call-{who}", "model": "haiku", **parent, **extra}))

    def hook(event):
        given = {"hook_event_name": event, "agent_id": ids["deep"], "tool_name": "Bash", "tool_input": {"command": "x"}}
        for h in hooks.get(event, []):
            if "agent_inbox_hook" in h["hooks"][0]["command"]:
                got = subprocess.run(h["hooks"][0]["command"], shell=True, input=json.dumps(given), capture_output=True, text=True).stdout
                return json.loads(got) if got.strip() else {}
        return {}

    def ended(who, status="completed"):
        out({"type": "system", "subtype": "task_notification", "task_id": ids[who], "tool_use_id": f"call-{who}", "status": status}, 0)

    out({"type": "system", "subtype": "init", "session_id": sid})
    for who, above in (("survey", ""), ("deep", "call-survey")):
        name = {"survey": "Survey the files", "deep": "Deep dive"}[who]
        out({"type": "assistant", "session_id": sid, **({"parent_tool_use_id": above} if above else {}), "message": {"content": [
            {"type": "tool_use", "id": f"call-{who}", "name": "Agent", "input": {"description": name, "prompt": f"Brief for {name}"}}]}})
        out({"type": "system", "subtype": "task_started", "task_id": ids[who], "tool_use_id": f"call-{who}", "description": name, "task_type": "local_agent"})
        row(who, "user", f"Brief for {name} <img src=x onerror=alert(1)>")
        meta(who)
    row("deep", "assistant", [{"type": "text", "text": "Reading **the files** now."}])
    row("deep", "assistant", [{"type": "tool_use", "id": "d1", "name": "Bash", "input": {"command": "wc -l *"}}])
    row("deep", "user", [{"type": "tool_result", "tool_use_id": "d1", "content": "42 total"}])
    said, end, why = "", time.time() + 25, "completed"
    while time.time() < end and not said and why == "completed":
        if select.select([sys.stdin], [], [], 0.3)[0]:
            line = sys.stdin.readline()
            if not line:
                break
            msg = json.loads(line)
            if msg["type"] == "control_request":
                why = "stopped"
                ended({v: k for k, v in ids.items()}[msg["request"]["task_id"]], "stopped")
            else:
                heard = msg["message"]["content"][0]["text"]
                out({"type": "assistant", "message": {"content": [{"type": "text", "text": f"LEAD HEARD: {heard}"}]}})
        elif hook("PreToolUse"):
            row("deep", "assistant", [{"type": "text", "text": "Pausing here."}])
            said = hook("SubagentStop").get("reason", "")
            row("deep", "user", [{"type": "text", "text": f"Stop hook feedback:\n{said}"}], isMeta=True)
            time.sleep(1)
            row("deep", "assistant", [{"type": "text", "text": f"HEARD {len(said)} characters. All done."}])
    if why == "completed":
        meta("deep", finished=True)
        ended("deep")
    time.sleep(1)
    row("survey", "assistant", [{"type": "text", "text": "Survey report."}])
    meta("survey", finished=True)
    ended("survey")
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "AGENTS DONE"}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "result": "AGENTS DONE"})
    sys.exit(0)
if "SCROLL-LONG" in PROMPT:
    # Reading-place check: about 12 s of steps with long output, then about 8 s of growing text, so the check
    # can scroll away and read while both arrive.
    for i in range(48):
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"s{i}", "name": "Bash", "input": {"command": f"probe {i}"}}]}}, 0.1)
        text = "\n".join(f"step {i} line {n}" for n in range(40))
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"s{i}", "content": text}]}})
    parts = [f"Paragraph {i}. " + "It is long enough to wrap on a phone and on a wide screen. " * 4 + "\n\n" for i in range(36)]
    for part in parts:
        out({"type": "assistant", "message": {"content": [{"type": "text", "text": part}]}}, 0.2)
    out({"type": "result", "subtype": "success", "is_error": False, "result": "".join(parts)})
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
