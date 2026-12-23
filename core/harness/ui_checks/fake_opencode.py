#!/usr/bin/env python3
"""Stand-in `opencode` CLI for ui_check: lists two zero-retention free models and one that may train on prompts, and answers a run
with one text event, saying whether the harness handed the job over with the stopped turn's
own file list (quota fallback check)."""
import json
import sys

if "--version" in sys.argv:
    print("1.0.0")
    sys.exit(0)
if sys.argv[1:2] == ["models"]:
    print("opencode/deepseek-v4.1-flash-free\nopencode/hy4-flash-free\nopencode/big-pickle")
    sys.exit(0)
prompt = sys.argv[-1] if len(sys.argv) > 1 else ""
said = "STAND-IN DONE: handoff received." if ("[KB-HARNESS HANDOFF]" in prompt and "Edit app.py" in prompt
                                              and "Files the stopped turn edited with its edit tools:\n- app.py" in prompt) else "STAND-IN DONE: no handoff."
print(json.dumps({"type": "text", "sessionID": "oc-fake-1", "part": {"type": "text", "text": said}}), flush=True)
print(json.dumps({"type": "step_finish", "sessionID": "oc-fake-1", "part": {"type": "step-finish", "tokens": {
    "input": 1000, "output": 150, "reasoning": 50, "total": 5200, "cache": {"read": 3500, "write": 500}}}}), flush=True)
