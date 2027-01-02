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
| `auth.mjs` | `AuthJsonCredentialStore` reading/refreshing `~/.pi/agent/auth.json` + env vars (`ANTHROPIC_OAUTH_TOKEN`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `OPENCODE_API_KEY`), plus optional fail-open discovery of user-installed `pi-gemini-app` (Gemini App pool) and `pi-antigravity` (official `agy acp` Antigravity pool) under `~/.pi/agent/npm/node_modules/` |
| `tool-args.mjs` | Takes each tool call's arguments from its assistant entry (live tool slots have none), so chat tool rows show the command or path |
| `kb-guards.mjs` | `ToolTask` `beforeTool` / `afterTool` hooks enforcing `disk_watchdog`, `tool_guard`, parallel-chat `claims`, and fail-open `tool_filter` |
| `kb-jobs.mjs` | Replay-safe KB tools (`kb_search`, `kb_read`, `kb_tasks`, `kb_recall`, `kb_review`, `kb_schedule`) + multi-phase durable `defineTask`/`defineSignal` jobs (`kb.gate`, `kb.workflow`, `kb.delegate`, `kb.colab`) |
| `runner.mjs` | JSONL RPC & task runner (`--list-models`, `--gemini-app-quota`, `--rpc`, `--run-task`) spoken to by [`core/harness/adapters/pi_durable.py`](../adapters/pi_durable.py) |
| `scripted_provider.mjs` | Test stand-in for a model (no tokens): calls the tool a message names, then repeats its result |
| `install_runtime.py` | Stdlib-only Node 22.13+/`node:sqlite` check and `npm ci` install, shared by the setup script and the harness's one-click installer |

## Jobs that wait for you, and restarts

A job that needs a person sleeps on a signal, without a deadline, with what it asks in its checkpoint (`ask: { signal, key, title, detail }`). When nothing else in the chat can go on:

1. **The turn ends and the process exits.** The chat's SQLite file is the only record; [`../pi_jobs.py`](../pi_jobs.py) reads it. The chat is marked *needs your answer*, and shows a card ([`../static/job_answer.js`](../static/job_answer.js)) with Approve, Decline (or Send back, with a note) and Stop job.
2. **The answer opens the same run again.** `POST /api/sessions/{id}/jobs/{job}/answer` starts the runner with `{type: "resume", answer}`: it delivers the signal and the tool call returns to the model. Only the question that was on screen (`key`) is answered. While a turn still runs, the answer goes straight into it.
3. **Messages wait behind the question.** *Send now* ends the job first.

**A restart keeps jobs.** On shutdown the runner is told to `detach`, not to abort. At the next start `resume_left_jobs` (in [`../server.py`](../server.py)) carries on every chat whose job was at work or asleep, and marks those that wait for you. A restart also doesn't wait for a turn that only follows a sleeping job. A command that mustn't run twice (`kb.delegate`, `kb.colab`) isn't repeated: the agent is told it was cut off.

Agents are told to use these tools instead of `kb-tool` in bash (`NATIVE_TOOL_PROMPT` in [`../adapters/base.py`](../adapters/base.py)). To ask for a go-ahead: `kb_journal` with action `park`, `signal` and `prompt`, and no `run_id`.

**Writing a job:** start it from a tool with `runChildTask` (the call must own it), and run commands with `runCommand`, never `spawnSync`: that blocks Stop, steering and answers. Tests, end to end through the server: [`../pi_jobs_tests.py`](../pi_jobs_tests.py).

## Extending with private/project durable jobs

Set `KB_PI_DURABLE_EXTRA_EXTENSIONS` to a comma-separated list of `.mjs` modules exporting `createExtension({ workspacePath, sdk, registerJobSignal })` (or `default`). A job that waits for a person passes its signal to `registerJobSignal({ token, encode })`. The KB Harness automatically loads private plugin extensions (such as the Software Factory durable jobs) without coupling them to the open-source core.

## Standing rule for new durable features

Whenever a new durable-like KB harness native feature is added, implement it as a `pi-durable` `defineTask` / `defineTool` job here too (and register it in `kb-jobs.mjs` or a dedicated extension), so Pi Durable remains the reference crash-proof runtime.
