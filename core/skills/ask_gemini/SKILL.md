---
name: ask_gemini
description: >
  Send a read-only prompt or file context to Google Gemini through the local
  `pi` CLI (`pi -p --provider google`). Use when an agent wants a second
  opinion, a long-context read, or a comparison from Gemini without modifying
  files or touching the active harness session.
sensitivity: public
wiki:
  - ../../../wiki/engineering/ai/pi_coding_agent.md
external: []
---

# Ask Gemini via Pi

**Use this when:** delegating a read-only prompt, comparison, or long-context summary to Google Gemini through `pi`.

## Rules
- **Respect free-tier privacy:** while the Google AI Studio key has no billing enabled, send only `public` or non-sensitive material — never client data, credentials, or `personal`/`private` files.
- **Keep calls read-only and isolated:** always pass `-p --no-session -nt -nc -ne -ns --no-mcp` unless tools or knowledgebase context are explicitly intended.
- **Close `stdin` when using `@file`:** pass `< /dev/null` when supplying `@path` arguments without piped input.
- **Allow enough timeout:** allow at least 30–60s for `gemini-4-hydrogen` (`--thinking low` for quick checks); use `--model gemini-flash-latest` for fast responses (~3–4s).

## Steps
1. Confirm credentials are ready if needed: `pi auth check --provider google`.
2. Run a prompt-only query:
   ```sh
   pi -p --no-session -nt -nc -ne -ns --no-mcp \
     --provider google --model gemini-4-hydrogen --thinking low \
     "Compare these two approaches." < /dev/null
   ```
3. Pass file context via `@path` (resolved from `cwd`) or piped `stdin`:
   ```sh
   pi -p --no-session -nt -nc -ne -ns --no-mcp \
     --provider google --model gemini-flash-latest --thinking low \
     "@notes.md" "Summarize the open points." < /dev/null

   pi -p --no-session -nt -nc -ne -ns --no-mcp \
     --provider google --model gemini-flash-latest --thinking low \
     "Summarize this diff." < changes.diff
   ```

## Decisions
- If a Gemini model returns HTTP 429 quota exceeded → switch to one of the enabled models (`gemini-4-hydrogen`, `gemini-flash-latest`, `gemini-3.8-flash`).
- If `pi auth check --provider google` reports `not_ready` → run [setup](../setup/SKILL.md) to verify the Keychain entry and `~/.pi/agent/auth.json`.
- If the input contains `personal`, `private`, or client data → don't send it on an unbilled key; enable billing on the API project first or ask the maintainer.
- If unsure → grill the maintainer.
