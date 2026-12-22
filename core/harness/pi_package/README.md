---
sensitivity: public
---

# KB Harness Pi Package (`core/harness/pi_package/`)

A zero-dependency Pi package that exposes the knowledgebase's codified tools and durable step journal as native first-class Pi tools, and enforces the KB tool guard and parallel-chat file claims on every `tool_call`.

## How it is loaded

- **Inside the KB Harness:** automatically loaded per run by [`core/harness/adapters/pi.py`](../adapters/pi.py) via `--extension core/harness/pi_package/extensions/kb-tools.mjs` (no global install needed).
- **Standalone Pi terminal sessions (optional):** install locally with `pi install ./core/harness/pi_package` (or `pi -e ./core/harness/pi_package/extensions/kb-tools.mjs`).

## Tools provided (`extensions/kb-tools.mjs`)

| Tool | Backed by | Purpose |
|---|---|---|
| `kb_search` | `kb_cli.py search` | Structured KB search returning paths, titles, headings, and snippets |
| `kb_read` | `kb_cli.py read` | Targeted section, line-range, or front-matter/outline reads |
| `kb_tasks` | `kb_cli.py tasks` | Structured query over `core/tasks.md` |
| `kb_gate` | `kb_cli.py gate` | Durable 4-stage resumable KB gate (`code_check` → `merge_gate` → `cite_review` → `integrity`) |
| `kb_review` | `kb_cli.py review` | List or stage Efficiency Engine / skill-patch proposals (never auto-edits) |
| `kb_journal` | `kb_cli.py journal` | Generic `pi-durable`-style multi-phase workflow checkpoints, signals, and resume |
