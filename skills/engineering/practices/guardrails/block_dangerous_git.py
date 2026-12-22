#!/usr/bin/env python3
"""PreToolUse hook (Claude Code & Antigravity): stop git commands that destroy work or leave the machine.

Reads the hook's JSON on stdin and detects the harness format automatically:
  - Claude Code:  {"tool_input": {"command": "..."}}
  - Antigravity:  {"toolCall": {"name": "run_command", "args": {"CommandLine": "..."}}}

Two modes:
  (default)  block: Claude Code exits 2; Antigravity emits {"decision": "deny", ...} (exit 0).
  --ask      confirm: Claude Code emits permissionDecision "ask"; Antigravity emits
             {"decision": "force_ask", ...} so cached permissions cannot bypass a push or reset.
Anything else is left to the normal permission rules (exit 0, no output).
A seat belt against slips, not a security boundary: a script or an alias can still get past it.
Idea and command list from Matt Pocock's git-guardrails (MIT); rewritten in Python so it needs no jq.

Test: python3 test_block_dangerous_git.py
"""
import json
import re
import sys

# "git", then any global options such as -C <dir> or --no-pager, then the subcommand.
VALUE = r"""(?:"[^"]*"|'[^']*'|\S+)"""
GIT = r"\bgit\s+(?:(?:-[Cc]\s+" + VALUE + r"|--?[\w-]+(?:=" + VALUE + r")?)\s+)*"
REST = r"[^;&|\n]*"
RISKY = [
    (GIT + r"push\b", "pushes to a remote"),
    (GIT + r"reset\b" + REST + r"\s--hard\b", "throws away uncommitted work"),
    (GIT + r"clean\b" + REST + r"\s(?:-[a-zA-Z]*f|--force\b)", "deletes untracked files"),
    (GIT + r"branch\b" + REST + r"\s(?:-[a-zA-Z]*[dD]\b|--delete\b)", "deletes a branch"),
    (GIT + r"checkout\b" + REST + r"\s(?:--\s|\.(?:\s|$)|-f\b|--force\b)", "discards uncommitted changes"),
    (GIT + r"switch\b" + REST + r"\s(?:-f\b|--force\b|--discard-changes\b)", "discards uncommitted changes"),
    # Unstaging only (--staged without --worktree) loses nothing.
    (GIT + r"restore\b(?!" + REST + r"\s(?:--staged|-S)\b)", "discards uncommitted changes"),
    (GIT + r"restore\b" + REST + r"\s(?:--worktree|-W)\b", "discards uncommitted changes"),
    (GIT + r"stash\s+(?:clear|drop)\b", "deletes stashed work"),
]


def why_risky(command):
    return next((why for pattern, why in RISKY if re.search(pattern, command)), None)


def extract_command(payload):
    """Return (harness, command) from a Claude Code or Antigravity PreToolUse payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a JSON object")
    if "toolCall" in payload:
        args = payload["toolCall"]["args"]
        return "antigravity", args["CommandLine"]
    return "claude", payload["tool_input"]["command"]


def main():
    ask = "--ask" in sys.argv[1:]
    harness = "claude"
    try:
        payload = json.load(sys.stdin)
        if isinstance(payload, dict) and ("toolCall" in payload or "hookEventName" in payload):
            harness = "antigravity"
        harness, command = extract_command(payload)
        if not isinstance(command, str):
            raise TypeError("command must be a string")
        why = why_risky(command)
    except (ValueError, KeyError, TypeError):
        why = "could not be read by the git guard"
    if not why:
        if harness == "antigravity":
            print("{}")
        return 0
    if harness == "antigravity":
        decision = "force_ask" if ask else "deny"
        reason = (
            f"This command {why}."
            if ask
            else f"BLOCKED: this command {why}. The maintainer has to run it, or allow it."
        )
        print(json.dumps({"decision": decision, "reason": reason}))
        return 0
    if ask:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": f"This command {why}.",
        }}))
        return 0
    print(f"BLOCKED: this command {why}. The maintainer has to run it, or allow it.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
