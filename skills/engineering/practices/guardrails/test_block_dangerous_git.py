#!/usr/bin/env python3
"""Checks block_dangerous_git.py. Runs no git commands. Run: python3 test_block_dangerous_git.py"""
import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).with_name("block_dangerous_git.py")
RISKY = [
    "git push", "git push origin main", "git push --force", "cd x && git push", "git -C /a/b push",
    "git -C '/a b/c' push", "git -c user.name=x push", "git reset --hard HEAD~1", "git clean -fd",
    "git clean --force", "git branch -D x", "git branch -d x", "git branch --delete x",
    "git checkout .", "git checkout -- a.txt", "git checkout -f main", "git switch --discard-changes main",
    "git restore a.txt", "git restore .", "git restore --staged --worktree a.txt",
    "git stash drop", "git stash clear",
]
SAFE = [
    "git status", "git commit -m 'x'", "git log", "git pull", "git reset HEAD a.txt", "git reset --soft HEAD~1",
    "git clean -n", "git branch", "git branch new", "git branch --sort -committerdate", "git checkout main",
    "git checkout -b new", "git switch main", "git restore --staged a.txt", "git stash", "git stash pop", "ls",
]


def run_claude(command, *args):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    return subprocess.run([sys.executable, str(HOOK), *args], input=payload, capture_output=True, text=True)


def run_antigravity(command, *args):
    payload = json.dumps({
        "hookEventName": "PreToolUse",
        "toolCall": {"id": "toolu_01", "name": "run_command", "args": {"CommandLine": command}},
    })
    return subprocess.run([sys.executable, str(HOOK), *args], input=payload, capture_output=True, text=True)


def main():
    failed = 0
    for command, risky in [(c, True) for c in RISKY] + [(c, False) for c in SAFE]:
        # Claude Code contract
        blocked, asked = run_claude(command), run_claude(command, "--ask")
        ok = blocked.returncode == (2 if risky else 0) and asked.returncode == 0
        if risky:
            ok = ok and json.loads(asked.stdout or "{}").get("hookSpecificOutput", {}).get("permissionDecision") == "ask"
        else:
            ok = ok and not asked.stdout
        if not ok:
            failed += 1
            print("✗ claude:", command)

        # Antigravity contract
        agy_blocked, agy_asked = run_antigravity(command), run_antigravity(command, "--ask")
        agy_ok = agy_blocked.returncode == 0 and agy_asked.returncode == 0
        if risky:
            agy_ok = (
                agy_ok
                and json.loads(agy_blocked.stdout or "{}").get("decision") == "deny"
                and json.loads(agy_asked.stdout or "{}").get("decision") == "force_ask"
            )
        else:
            agy_ok = (
                agy_ok
                and json.loads(agy_blocked.stdout or "null") == {}
                and json.loads(agy_asked.stdout or "null") == {}
            )
        if not agy_ok:
            failed += 1
            print("✗ antigravity:", command)

    total = (len(RISKY) + len(SAFE)) * 2
    print(f"{total - failed} passed, {failed} failed")
    return failed


def test_every_command():
    assert main() == 0


if __name__ == "__main__":
    sys.exit(bool(main()))
