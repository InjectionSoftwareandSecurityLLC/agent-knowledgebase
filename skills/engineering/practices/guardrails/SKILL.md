---
name: guardrails
description: >
  Make a repository catch mistakes by itself: checks before each commit and in
  CI, and blocks on commands that destroy work. Use when setting up a repo,
  when the same mistake keeps coming back, or before agents work in it alone.
sensitivity: public
wiki: []
external: []
---

# Guardrails

**Use this when:** a rule matters enough that nobody should have to remember it.

## Rules
- **If a machine can check it, don't write it as a rule.** A linter rule, test, commit hook or CI job beats a line in a document. Keep written standards for judgement calls.
- **Look before adding.** A check may already exist but be broken or not connected. That's the finding.
- **Fast checks at commit, slow ones in CI.** A commit hook that takes minutes gets skipped.
- **Prove each check bites:** break the rule on purpose, see it fail, undo it. Also check that it looked at something: a checker that can't read the code may pass on 0 files.
- **Fit the project.** Use the tools and package manager it already has ([python conventions](../../languages/python/project_conventions/SKILL.md) for Python).

## Steps
1. List what the repo checks now: scripts, hooks, CI jobs. Run each one.
2. **Before a commit:** format and lint the staged files, then type check and quick tests where they exist ([commit_hooks](../../languages/typescript/commit_hooks/SKILL.md) for Node projects). Include a scan for secrets.
3. **In CI:** the same commands, plus the full test suite and the build.
4. **Structure:** where modules must stay separate, use an import checker so only their public files can be reached, and no imports run in circles ([module_design](../module_design/SKILL.md); in TypeScript, [package_boundaries](../../languages/typescript/package_boundaries/SKILL.md)).
5. **For agents:** the maintainer's own Claude Code (`~/.claude/settings.json`, `PreToolUse` matcher `Bash`) and Antigravity (`~/.gemini/config/hooks.json`, `PreToolUse` matcher `run_command`) settings ask for confirmation, in every project, before a push or a git command that throws work away: hard reset, clean, deleting a branch, discarding changes, dropping a stash (maintainer, 2026-12-11: confirm, don't block). The click doesn't replace asking first ([git](../../../../core/conventions/git.md)). Both call [block_dangerous_git.py](block_dangerous_git.py) with `--ask` (it auto-detects the Claude Code and Antigravity hook payloads; in Antigravity `--ask` emits `force_ask` so cached permissions cannot bypass a push); if you move or rename that file, update both harness configs too, and run [test_block_dangerous_git.py](test_block_dangerous_git.py) after changing it. For someone else's setup, or for agents working with nobody there to click, use it without `--ask`, which blocks (`exit 2` in Claude Code, `{"decision": "deny"}` in Antigravity). Settings belong to their owner, so change them only when asked. It catches slips, not a determined workaround.
6. Test each block with a harmless example, and document the one command that runs everything.

## Decisions
- If a check fails on old code → fix only what you touch, and have the check cover new changes first.
- If a block gets in the way of real work → tell the maintainer. Don't work around it.
- If unsure → grill the maintainer.
