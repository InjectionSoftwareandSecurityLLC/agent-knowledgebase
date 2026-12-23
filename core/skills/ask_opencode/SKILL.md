---
name: ask_opencode
description: >
  Hand a scoped coding task (write or fix one module, a script, a test, a
  refactor) to OpenCode's free Zen models through `ask_opencode.py`, so the
  lead spends its own tokens only on the brief and the review. Use whenever a
  coding job has a clear spec and a check the lead can run afterwards.
sensitivity: public
wiki: []
external:
  - https://opencode.ai/docs/zen/
  - https://opencode.ai/docs/rules/
---

# Ask OpenCode (free coding models)

**Use this when:** a coding task can be written as a self-contained brief with a check at the end, and doing it yourself would cost more tokens than writing the brief and reviewing the diff.

## Rules
- **Zero-retention models only for anything not public.** The default is `opencode/deepseek-v4.1-flash-free`, with `opencode/hy4-flash-free` as the fallback. OpenCode's Zen page says both providers keep no data and don't train on it. Other free models (Big Pickle, Iceman, Flint, Tidepool and others) "may" use prompts to improve the model, so give them public material only ([sensitivity](../../conventions/sensitivity.md)). Inside a harness chat the script refuses them, because only the user can approve one, with the button in a chat on that model.
- **No inherited instructions.** `ask_opencode.py` runs OpenCode with `--pure` (no plugins), `OPENCODE_DISABLE_CLAUDE_CODE=1`, `OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1` and `OPENCODE_DISABLE_PROJECT_CONFIG=1`, and sets `PWD` to the work folder. Without these, OpenCode loads `~/.claude/CLAUDE.md`, the linked skills and the repo's `AGENTS.md`, follows the session-start rule and reads private files such as `core/state.md` and `core/tasks.md`. The brief carries everything the task needs.
- **The brief is the whole context.** Name the files to read, the one file (or files) to write, the exact behaviour, the verified data formats, and a command to run at the end. Say "do not commit".
- **The lead always reviews.** Read the diff, run the check yourself and fix anything wrong before committing. Free models do the typing; judgement stays with the lead ([delegate](../delegate/SKILL.md)).
- **Detach long jobs.** Use `--detach` for anything over a minute, so an interrupted turn doesn't kill the job (exit 137), then read the result with `--summarize`.
- **Never let it push.** It runs inside the same guardrails; briefs never ask for a commit or push.

## Steps
1. Write the brief to a file in a scratch folder (for example `$TMPDIR/oc-tasks/<task>.md`), following the rules above.
2. Run it, attached for short jobs:
   ```sh
   .venv/bin/python -I core/skills/ask_opencode/ask_opencode.py --prompt-file "$TMPDIR/oc-tasks/task.md"
   ```
   or detached for long ones:
   ```sh
   .venv/bin/python -I core/skills/ask_opencode/ask_opencode.py --detach --prompt-file "$TMPDIR/oc-tasks/task.md"
   # prints: PID <pid> LOG <path>
   .venv/bin/python -I core/skills/ask_opencode/ask_opencode.py --summarize <path>
   ```
3. Read the summary: tools used, files touched, the final reply.
4. Review: `git diff` the touched files, run the check, and fix anything off.
5. Delete the scratch briefs and logs when the job is done ([host_resources](../../conventions/host_resources.md)).

## Decisions
- If the task needs judgement, ambiguous calls or the maintainer's private material → do it yourself; don't delegate.
- If the job fails twice on the default model → try `opencode/hy4-flash-free`, then do it yourself.
- If the task is read-only (review, explain a diff) → `--mode plan`.
- If unsure → grill the maintainer.
