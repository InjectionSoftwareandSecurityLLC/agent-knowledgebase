"""Claude Code hook: hands a person's message to the subagent they wrote to.

    python -I agent_inbox_hook.py AGENTS_DIR      (hook input on stdin)

Runs on PreToolUse and SubagentStop. While a message waits for a subagent, its tools are refused with
the reason, so it ends its turn; SubagentStop then returns the message, which Claude Code gives the
agent as a real user turn. The agent acts on it, finishes its task and reports to the lead as usual.
Text attached to a tool result would not do: models refuse it as possibly planted, and they should.

Messages are files written by agent_chats.py: inbox/<agent id>.<message id>.json. Taking one moves it
to taken/, so it is given once. Standard library only: this runs with -I, outside the harness.
"""
import json
import os
import re
import sys

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
PAUSED = (
    "Tools are paused in this chat because the user has written to this agent. Their message is delivered when "
    "you end your turn, and tools work again after that. End your turn now with one short line saying where you are."
)
CARRY_ON = "Act on this, then finish your original task and give your full report, including what was asked here."


def waiting(root: str, agent_id: str) -> list[str]:
    try:
        names = os.listdir(os.path.join(root, "inbox"))
    except OSError:
        return []
    return sorted(n for n in names if n.startswith(agent_id + ".") and n.endswith(".json"))


def take(root: str, agent_id: str) -> list[dict]:
    out = []
    os.makedirs(os.path.join(root, "taken"), mode=0o700, exist_ok=True)
    for name in waiting(root, agent_id):
        dest = os.path.join(root, "taken", name)
        try:
            os.rename(os.path.join(root, "inbox", name), dest)
            with open(dest, encoding="utf-8") as fh:
                msg = json.load(fh)
        except (OSError, ValueError):
            continue  # withdrawn, or already taken
        if isinstance(msg, dict) and msg.get("text"):
            out.append(msg)
    return out


def as_turn(messages: list[dict]) -> str:
    parts = []
    for m in messages:
        relay = str(m.get("relay") or "")
        who = f"Relayed to this chat by {relay}:" if relay else "The user wrote in this chat:"
        parts.append(f"{who}\n{m['text']}")
    return "\n\n".join(parts) + f"\n\n{CARRY_ON}"


def main() -> int:
    try:
        data = json.load(sys.stdin)
        root = sys.argv[1]
    except (ValueError, IndexError):
        return 0
    agent_id = str(data.get("agent_id") or "") if isinstance(data, dict) else ""
    if not ID_RE.match(agent_id):
        return 0  # the lead agent: it is written to directly
    event = data.get("hook_event_name")
    if event == "PreToolUse" and waiting(root, agent_id):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": PAUSED}}))
    elif event == "SubagentStop":
        messages = take(root, agent_id)
        if messages:
            print(json.dumps({"decision": "block", "reason": as_turn(messages)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
