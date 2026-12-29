---
sensitivity: public
---

# KB Harness Adapter Contract

Every agent backend in `core/harness/adapters/` implements `BaseAdapter` from [`base.py`](base.py) and is auto-discovered at server startup by [`__init__.py`](__init__.py).

## Built-in adapters

| File | Adapter ID | CLI | Models / Notes |
|---|---|---|---|
| [`base.py`](base.py) | *(contract)* | — | `BaseAdapter`, `RunRequest`, `StreamEvent`, `PushGuardEnv` (`git push` hard block), `tool_step()` / `tool_result_text()` (viewable steps: input, output, `command` → *Run in terminal*, `path` → *Open file*) |
| [`__init__.py`](__init__.py) | *(registry)* | — | Auto-discovers adapters, builds KB-tier presets, exposes detection status |
| [`_installer.py`](_installer.py) | *(helper)* | — | Cross-platform CLI installer (`opencode`, `claude`, `gemini`, `pi`; one-click `pi-durable` runtime via [`../pi_durable/install_runtime.py`](../pi_durable/install_runtime.py), flagged `recommended` over `pi`; manual hint for `agy`) and provider sign-in guidance/API-key storage (`provider_keys.json`) |
| [`agy.py`](agy.py) | `agy` | `~/.gemini/bin/agy` or `agy` | Gemini 4 + Claude 5.5 via `--output-format stream-json`, `--resume`, `--mode` |
| [`pi_durable.py`](pi_durable.py) | `pi-durable` | `node` + [`../pi_durable/`](../pi_durable/README.md) | Crash-proof `@earendil-works/pi-durable` runtime over WAL SQLite (`openNodeSqliteStorage`); resolves Claude OAuth (env → `~/.pi/agent/auth.json` → OS keystore fallback), Google Gemini, GitHub Copilot, OpenAI, OpenRouter; runs native KB tools & multi-phase `defineTask`/`defineSignal` jobs (`kb.gate`, `kb.workflow`, `kb.delegate`, `kb.colab`), `ToolTask` guard/filter hooks, live mid-turn steering (`req.control`), and shared Claude/Copilot live quotas |
| [`pi.py`](pi.py) | `pi` | `pi` | Any provider in `~/.pi/agent/` (Google Gemini, GitHub Copilot, Colab DeepSeek, local/custom) via `--mode rpc`, `--session <path>` continuity; auto-loads [`../pi_package/extensions/kb-tools.mjs`](../pi_package/README.md) for native KB tools, `tool_guard`, and parallel `claims`; usage summed from `message_end` |
| [`claude.py`](claude.py) | `claude` | `claude` | Claude Code via `-p --output-format stream-json --verbose --resume` |
| [`gemini.py`](gemini.py) | `gemini` | `gemini` | Standalone Gemini CLI via `-p --output-format stream-json`; parallel chats: a `kb-parallel-claims` BeforeTool hook in `~/.gemini/settings.json` (`ensure_claims_hook`) |
| [`opencode.py`](opencode.py) | `opencode` | `opencode` (`npm i -g opencode-ai`) | Free OpenCode Zen models (no login) plus any configured provider via `run --format json`, `--session`, `--agent plan` / `--auto`; quota status `free`; usage from `step_finish`; `PushGuardEnv` sets `PWD` to the workspace, because OpenCode takes its folder from it; models that may train on prompts are refused unless the user approved them for the chat (`req.training_ok`); `ping()` for the recovery poller |
| [`opencode_claims_plugin.js`](opencode_claims_plugin.js) | *(plugin)* | — | OpenCode plugin, loaded per run in harness chats and from `~/.config/opencode/plugins/` in a terminal ([`install.py`](../../skills/setup/install.py) writes that file). `config` hook: hides the skills nested under the routers, which otherwise all land in the system prompt and bury `AGENTS.md`; in a terminal it also asks before risky git commands and loads `AGENTS.md` when no global file points to it. `tool.execute.before` (harness chats): enforces both `tool_guard.py hook` (redirecting raw `wiki/`/`skills/` sweeps to `kb-tool`) and `claims.py hook` (parallel-chat file claims before edits) |

## Adding a custom ("Other") adapter

When a user selects **Other** during onboarding and describes another agent CLI or provider (for example Codex, Aider, or an HTTP API endpoint), an agent can add it in one file:

1. Create `core/harness/adapters/<name>.py` with a module docstring (required by `integrity_check.py`).
2. Subclass `BaseAdapter`, set `id`, `display_name`, and `description`, and implement:
   - `detect(self, override_path=None) -> dict` — returns `{"available": bool, "binary": str | None, "version": str, "models": list[dict]}`.
   - `def may_train(self, model) -> bool` (optional) — `True` if the provider may train on what that model is sent. The harness then asks the user first; `stream` must refuse without `req.training_ok`.
   - Usage events: send the CLI's own token report as a `usage` event; [`usage.py`](../usage.py) puts it in the shared shape. If the CLI reports each request separately, add them up with its `UsageMeter`, because each event replaces the last.
   - `async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]` — spawns the backend inside `req.workspace_path`, respects `req.mode` (`plan`, `edit`, `auto`), applies `PushGuardEnv` unless `req.allow_push` is explicitly `True`, and yields `StreamEvent` items (`delta`, `thinking`, `tool`, `session_id`, `error`, `done`; `agent` when a subagent starts or ends). If the CLI can take messages while it works, read `req.control` and set `control.ready` (see `_LiveInput` in [`claude.py`](claude.py)); without it, messages wait for the turn to end.
3. Register a module-level `ADAPTER_CLASS = MyAdapter` (or `create_adapter()` factory). `__init__.py` picks it up automatically on restart.
4. **Verify unified feature parity & subagent dispatch (required validation step):**
   - Ensure the adapter receives `DELEGATION_PROMPT` and `PushGuardEnv` (so `kb-tool delegate`, `kb-tool`, `kb-theme`, `tool_guard`, and `tool_filter` work out of the box), run `disk_watchdog.py hook` before every tool call if the CLI has hooks (declare `disk_watchdog` as `pre_hook…` in the matrix; without it the agent can't start during a disk halt), and test `kb-tool delegate --adapter <name> --dry-run` plus a real bounded subagent turn.
   - Add `<name>` to `adapter_matrix()` in [`../capabilities.py`](../capabilities.py) covering every required capability (including `subagent_dispatch`, `routing_combos`, and `cost_accounting`) and verify `kb-tool parity` exits 0 with zero gaps.
5. Add a row for `<name>.py` to the table above so `integrity_check.py` passes.
6. **Durable-feature parity:** Whenever a new durable-like KB harness native feature is added, also implement it as a `pi-durable` `defineTask`/`defineTool` job in [`../pi_durable/kb-jobs.mjs`](../pi_durable/kb-jobs.mjs) (or a private extra extension for non-OSS integrations).
