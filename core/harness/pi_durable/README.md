---
sensitivity: public
---

# KB Harness Pi Durable Runtime (`core/harness/pi_durable/`)

Crash-proof durable agent and task-graph runtime powered by `@earendil-works/pi-durable`, `@earendil-works/pi-ai`, and Node's built-in WAL SQLite (`openNodeSqliteStorage`).

## Install

Pi Durable is the recommended way to run Pi models (it's shown first, marked *recommended*, but stays optional). Any of these installs it:

- **Setup script:** `python3 core/skills/setup/install.py --venv --with-pi-durable` (or `--target pi-durable`). An interactive `--venv` run offers it with a `[Y/n]` prompt; `--check` and non-interactive runs only recommend it; `--no-pi-durable` turns the offer off.
- **Harness UI:** the **Install Pi Durable** button in the setup wizard or the adapter settings.
- **By hand:** `cd core/harness/pi_durable && npm ci`.

Requires Node.js 22.13+ (built-in `node:sqlite`) and npm. `node_modules/` is gitignored and excluded from `share.py --oss` exports. [`install_runtime.py`](install_runtime.py) (stdlib only) does the Node check and the install for both the setup script and the UI.

Nothing else needs wiring: once `node_modules/@earendil-works/pi-durable` exists, the adapter is detected like any other, `runner.mjs` loads the KB's durable tools and jobs on every run, and an already-configured harness turns the adapter on the first time it detects it (`AUTO_ENABLE_ON_DETECT` in [`config.py`](../config.py)). If the user later switches it off, that choice stands.

## Architecture

| File | Role |
|---|---|
| `auth.mjs` | `AuthJsonCredentialStore` reading/refreshing `~/.pi/agent/auth.json` + env vars (`ANTHROPIC_OAUTH_TOKEN`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`) |
| `kb-guards.mjs` | `ToolTask` `beforeTool` / `afterTool` hooks enforcing `disk_watchdog`, `tool_guard`, parallel-chat `claims`, and fail-open `tool_filter` |
| `kb-jobs.mjs` | Replay-safe KB tools (`kb_search`, `kb_read`, `kb_tasks`, `kb_recall`, `kb_review`) + multi-phase durable `defineTask`/`defineSignal` jobs (`kb.gate`, `kb.workflow`, `kb.delegate`, `kb.colab`) |
| `runner.mjs` | JSONL RPC & task runner (`--list-models`, `--rpc`, `--run-task`) spoken to by [`core/harness/adapters/pi_durable.py`](../adapters/pi_durable.py) |
| `install_runtime.py` | Stdlib-only Node 22.13+/`node:sqlite` check and `npm ci` install, shared by the setup script and the harness's one-click installer |

## Extending with private/project durable jobs

Set `KB_PI_DURABLE_EXTRA_EXTENSIONS` to a comma-separated list of `.mjs` modules exporting `createExtension({ workspacePath })` (or `default`). The KB Harness automatically loads private plugin extensions (such as the Software Factory durable jobs) without coupling them to the open-source core.

## Standing rule for new durable features

Whenever a new durable-like KB harness native feature is added, implement it as a `pi-durable` `defineTask` / `defineTool` job here too (and register it in `kb-jobs.mjs` or a dedicated extension), so Pi Durable remains the reference crash-proof runtime.
