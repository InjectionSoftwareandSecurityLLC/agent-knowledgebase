# KB// Harness — Complete Application & Internals Guide

**KB// Harness** (`core/harness/`) is the optional, local-first web application and multi-CLI orchestrator built on top of the Knowledgebase.

You do **not** need KB// Harness to use the Knowledgebase or **KB// Wiki**. This guide explains *everything* the harness actually does under the hood — token-saving mechanics, static compaction, the Efficiency Engine, parallel-chat file claims, durable journals, quota fallback, voice/LiveKit, and security boundaries — so you can decide whether it fits your workflow.

---

## Should You Use KB// Harness? (Honest Tradeoffs)

| Use raw CLI + KB// Wiki if… | Use KB// Harness if… |
|---|---|
| You only work from one terminal/IDE with one coding CLI (e.g. Claude Code or Gemini CLI). | You switch between multiple CLIs (`claude`, `gemini`, `agy`, `pi`, `opencode`) and want one shared session history, cost ledger, and quota view. |
| You rarely run concurrent agent chats against the same repo. | You run multiple write chats in parallel and want per-file claims, safe per-chat commits, and non-invasive git checkpoints/rewind. |
| You don't need browser/phone access, voice, or automated token-saving middleware. | You want zero-token static compaction, tool-output filtering, pre-routing, Efficiency Engine review proposals, authenticated `/wiki-site/`, phone access over Tailscale, or LiveKit voice. |

---

## Architecture Overview

### System Component Map

How the browser/mobile clients, FastAPI control plane, zero-token efficiency middleware, parallel-chat safety layer, CLI adapters, optional plugins, and storage fit together:

```mermaid
flowchart TB
    subgraph CLIENTS["Clients & Access"]
        WEB["Desktop Web UI<br/>Dockable Panes · Files/Vim · PTY · Ops<br/>On-Device ONNX Wake Word"]
        MOB["Mobile PWA Shell<br/>Bottom Tabs · Swipe Nav<br/>Tailscale Serve HTTPS"]
        CLI["Local CLI &amp; Hooks<br/>kb-tool · kb-theme"]
    end

    subgraph CONTROL["Control Plane — server.py (127.0.0.1:8787)"]
        AUTH["Auth &amp; Security Gate<br/>scrypt · TOTP 2FA · HttpOnly Cookies<br/>CSRF · WS Origin · Rate Limit"]
        API["Core APIs &amp; Supervisors<br/>workspace_api.py · terminal_ws.py · ops_api.py<br/>wiki_server.py (/wiki-site/) · themes.py · backup.py"]
        AUTH --> API
    end

    subgraph EFFICIENCY["Zero-Token Efficiency &amp; Memory Middleware"]
        PREROUTE["pre_router.py<br/>0-Token Intent Classifier<br/>Pre-fetches via kb-tool"]
        COMPACT["compaction.py<br/>~24k Continuity Window<br/>Soft Auto-Compact (40 msgs / 60k chars)"]
        REVIEW["review_queue.py<br/>Efficiency Engine Detector<br/>Staged Human-Approval Queue"]
        RECALL["chat_import.py + FTS5<br/>Cross-CLI History Import<br/>(6 Local CLI Stores)"]
    end

    subgraph ORCH["Routing, Quotas, Concurrency &amp; Durability"]
        ROUTE["combos.py · quota.py · costs.py<br/>Named Combos · Live Quota Probes<br/>503/529 Retry · &gt;20m Stand-In Fallback<br/>List-Price Cost Ledger (models.json)"]
        SUBAGENT["subagent.py<br/>kb-tool delegate / kb_delegate<br/>Cheap-Model Routing + Depth Guard"]
        PARALLEL["concurrency.py · claims.py · commit_own.py<br/>Per-File Claims · Pre-Edit Snapshots<br/>Serialized Git Gate · Surgical Commits"]
        DURABLE["checkpoints.py · journal.py · gate_workflow.py<br/>GIT_INDEX_FILE Tree Snapshots (Rewind)<br/>Append-Only JSONL Journals · Resumable Gates"]
    end

    subgraph SANDBOX["Execution Sandbox &amp; Multi-CLI Adapters"]
        GUARD["PushGuardEnv · tool_guard.py · tool_filter.py<br/>Blocks git push/reset --hard/clean -f<br/>Redirects wiki/skills Sweeps to kb-tool<br/>Fail-Open Noisy Output Filter"]
        ADAPTERS["BaseAdapter (5 Built-In CLIs + Parity Gate)<br/>claude · gemini · agy · opencode (plugin)<br/>pi (native pi_package tools &amp; hooks)"]
        GUARD --> ADAPTERS
    end

    subgraph PLUGINS["Optional Plugins (plugins.py)"]
        VOICE["Voice &amp; LiveKit (live_api.py · livekit_agent/)<br/>Local: livekit-server + Whisper + MLX/PyTorch Clone<br/>Cloud: LiveKit Cloud + ElevenLabs + Gemini Tools"]
        COLAB["Colab GPU (colab_gpu.py)<br/>Remote GGUF Models · Tunnel Manager<br/>Zero-Token Start/Stop/Extend"]
    end

    subgraph STORAGE["State &amp; Workspace Separation"]
        CFG["Out-of-Repo State (~/.config/kb-harness/ or /data)<br/>harness.db (SQLite + FTS5) · config.json<br/>provider_keys.json (0600) · quota_state.json<br/>journals/ · parallel/ · filtered_output/ · review_queue.json"]
        REPO["Git Workspace (KB &amp; Project Repos)<br/>wiki/ · skills/ · core/ · _site/"]
    end

    WEB --> AUTH
    MOB --> AUTH
    CLI --> API
    CLI --> RECALL

    API --> PREROUTE
    API --> COMPACT
    API --> ROUTE
    API --> PARALLEL
    API --> DURABLE
    API --> VOICE
    API --> COLAB

    ROUTE --> SUBAGENT
    ROUTE --> GUARD
    SUBAGENT --> GUARD
    PARALLEL -. "PreToolUse / BeforeTool / Plugin Hooks" .-> GUARD

    ADAPTERS --> REPO
    ADAPTERS --> CFG
    COMPACT --> CFG
    REVIEW --> CFG
    RECALL --> CFG
    DURABLE --> CFG
    DURABLE --> REPO
    API --> CFG
    VOICE -. "Loopback Bridge" .-> API
    COLAB -. "models.json Sync" .-> ADAPTERS
```

### End-to-End Turn Lifecycle

What happens step by step when you send a prompt in a write chat:

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Server as server.py
    participant Pre as pre_router + compaction
    participant Chk as checkpoints + quota
    participant Sandbox as PushGuardEnv + Adapter CLI
    participant Hooks as claims + tool_guard + tool_filter
    participant Gate as Post-Write Gate + Efficiency

    User->>Server: Send prompt (Web UI, Mobile, or Voice Bridge)
    Server->>Pre: Classify intent (0 tokens) & build ~24k continuity window
    Pre-->>Server: Optional [KB-TOOL PRE-ROUTED] block + compacted history
    Server->>Chk: Capture GIT_INDEX_FILE snapshot & resolve combo/quota
    Chk-->>Server: Checkpoint tree hash + eligible (adapter, model)
    Server->>Sandbox: Spawn CLI turn with kb-tool on PATH & push guardrail

    loop During agent tool calls
        Sandbox->>Hooks: File edit, git command, or shell sweep
        Hooks-->>Sandbox: Enforce file claim / redirect wiki sweep / filter noisy output
    end

    Note over Sandbox,Chk: On 503/529 overload -> retry 10s/30s/60s.<br/>On >20m quota limit -> hand off to stand-in with turn_resume_context.

    Sandbox-->>Server: Stream events + final response + token usage
    Server->>Gate: Run integrity_check.py --quick & install.py --check
    Server->>Gate: Run detect_turn_efficiencies() & record costs/FTS5
    Gate-->>Server: Banner status + staged proposals (review_queue.json)
    Server-->>User: Final reply, gate badge, cost/usage, and rewind point
```

### Live In-App Demos

> *Demos are condensed & sped up from real workflows for brevity; actual execution times vary based on your model and compute.*

| 🔴 Offensive Security (`Hack 10.10.11.42` · `sudo vi` Root) | 🔵 Defensive Security (IR Triage · Containment · Sigma) |
|---|---|
| ![Offensive Security Demo](../assets/demo_offsec.gif) | ![Defensive Security Demo](../assets/demo_defsec.gif) |

| 🟢 Engineering (Building Sigilwright + Live App) | 🔷 General Workflow (Process Tree · Voice · Split Panes · Settings) |
|---|---|
| ![Building Sigilwright Demo](../assets/demo_sigilwright.gif) | ![General Workflow Demo](../assets/demo_workflow.gif) |

---

## 1. Deployment & Setup

### Docker *(Recommended on Windows; zero-install on macOS & Linux — ARM64 & x86_64)*

```bash
python3 core/skills/setup/install.py --docker --build
```

- Auto-detects your host LAN IP and passes `KB_LIVEKIT_NODE_IP` to `docker-compose.yml` so local auth-free LiveKit voice works in **Firefox, Chrome, Safari, and Edge**.
- Persistent state (`config.json`, `harness.db`, `provider_keys.json`, journals, review queue, voice assets) is stored in the Docker volume at `/data` (`KB_HARNESS_CONFIG_DIR=/data`).
- Open **[http://127.0.0.1:8787](http://127.0.0.1:8787)**.

### Native macOS / Linux

```bash
python3 core/skills/setup/install.py --venv
.venv/bin/python -m core.harness.server setup
```

- Persistent state lives in `~/.config/kb-harness/` (or `$KB_HARNESS_CONFIG_DIR`).
- Server CLI subcommands:
  - `python -m core.harness.server setup` — boot on `127.0.0.1:8787` and open the browser Setup Wizard.
  - `python -m core.harness.server serve [--host 127.0.0.1] [--port 8787]` — run directly.
  - `python -m core.harness.server init [--enable-totp]` — headless CLI auth initialization.
  - `python -m core.harness.server passwd [--sign-out-all]` — reset password (and optionally revoke all device sessions).
  - `python -m core.harness.server tailscale --port 8787` — configure private Tailscale Serve HTTPS.
  - `python -m core.harness.server service --install` — install macOS `launchd` (`~/Library/LaunchAgents/com.kb.harness.plist`) or Linux `systemd --user` (`~/.config/systemd/user/kb-harness.service`).

### Testing on Linux from Any Machine (`linux_test.py`)
A pass on macOS says nothing about Linux. `kb-tool linux-test` copies a project into throwaway containers and runs its tests there as a normal user. It needs Docker, and it works on any project, not only this one:

```bash
kb-tool linux-test [REPO]                      # x64 Arch Linux (emulated, so slower, on Apple silicon)
kb-tool linux-test [REPO] --docker             # also inside a real Linux Docker daemon
kb-tool linux-test [REPO] --images tag1,tag2   # the same, with local images your tests need
```

- Python, Node, Go and Rust projects are recognised. For anything else, pass `--cmd`, and `--setup` or `--packages` if the tests need something installed.
- It copies what git tracks plus new files git doesn't ignore, so an ignored `.env` stays behind. The project folder is never changed.
- Containers and downloaded images are removed afterwards; `--keep-images` keeps the images for the next run.
- Exit codes: `0` passed, `1` tests failed, `2` the tests couldn't run.
- It doesn't cover a desktop session, an unlocked keyring or a GPU. The usual macOS and Linux differences are listed in [`platforms.md`](../core/conventions/platforms.md).

### 5-Step Browser Setup Wizard
Every optional step supports **Back** and **Skip** and can be configured later from **Settings** or **Voice**:
1. **Password (or Import KB Backup `.tar.gz`)** — scrypt password setup, or one-click full restore from another machine.
2. **Offline TOTP 2FA** *(skippable)* — RFC 6238 QR code verified before saving.
3. **Agent CLIs & Identity** — detected & one-click installable adapters, inline per-provider API keys, plus `core/identity.md`, default workspace (`core/state.md`), and assistant name.
4. **Tailscale & Host Service** *(skippable)* — private tailnet HTTPS + background startup.
5. **Voice & Cloud Keys** *(skippable)* — one-click local LiveKit/Whisper/cloning install and optional Gemini/ElevenLabs/LiveKit Cloud keys.

### Sign In to Your Other Apps with the Harness (`oidc_provider.py`)
The harness can be the sign-in service (OpenID Connect) for apps you build, so they need no password of their own. It is off until you connect one:

```bash
kb-tool sso connect my-app --return-to http://localhost:3000/auth/callback   # prints the app's id and secret, once
kb-tool sso list
kb-tool sso disconnect my-app
```

Give the app the printed `issuer`, `client_id` and `client_secret`; any OpenID Connect library does the rest (authorization code with PKCE). If you open the harness at another address, such as your Tailscale one, add `--address https://host.tailnet.ts.net`. The app learns one random id for you and nothing else, so have it accept only that id (`your_id`).

### Move to Another Machine (`move.py`)
`kb-tool move` packs everything into one file: the knowledgebase, the projects in your `app_workspace`, uncommitted work, chats, and the harness's and agents' settings. macOS or Linux to macOS or Linux.

```bash
kb-tool move list                                          # what goes, how big, what stays
kb-tool move pack                                          # makes ~/kb-move.tar.gz
tar xzf kb-move.tar.gz && ./kb-move/restore                # on the new machine
kb-tool move finish                                        # after signing in to what only you can
```

The file holds keys and sign-ins: send it over a private channel and delete both copies afterwards. SSH keys and anything in the macOS Keychain stay behind. Nothing already on the new machine is overwritten; it is renamed first.

---

## 2. Token & Context Efficiency Stack (Zero-Token by Design)

Most token waste in agentic coding comes from unbounded context growth, raw `grep`/`find` sweeps, giant test/git logs, and repeating manual chores. KB// Harness tackles each deterministically in Python — **zero extra LLM calls**.

### 2.1 Zero-Token Static Compaction & Continuity Window (`compaction.py`)
Long chats degrade both cost and accuracy if every message is replayed verbatim. KB// Harness replaces fixed truncation with a **character-budgeted continuity window** (~24,000 chars by default):
- **Recent messages** are kept verbatim (capped at ~3,000 chars each).
- **Older messages** are compressed by a deterministic Python extractive summariser that pulls out headings, key decisions, referenced file paths, and `Outcome` / `Where we stopped` lines — spending **0 tokens**.
- **Soft auto-compaction** triggers automatically past **40 messages or 60,000 chars** (and can be triggered manually with `/compact`).
- **Lossless storage:** Original messages remain intact in SQLite (`messages` table with `compacted = 1`), so **Rewind**, **Fork**, **Backup Export**, and **FTS5 Recall** never lose history.

### 2.2 Deterministic Pre-Router (`pre_router.py`)
Before spawning a sub-harness turn, `pre_router.py` runs a fast, fail-open Python classifier over the user prompt:
- Detects clear KB lookup, task-board (`core/tasks.md`), or health-check intents.
- Runs `kb-tool` directly in Python (0 tokens) and injects a compact `[KB-TOOL PRE-ROUTED]` block into the turn context so the agent doesn't burn 3–5 tool-call round trips searching the repo.

### 2.3 Codified Tool CLI (`kb-tool`) & Code-Enforced Tool Guard (`tool_guard.py`)
Every sub-harness runs with `kb-tool` (`core/harness/kb_cli.py`) injected on `PATH`:
- `kb-tool search <query> [--domain D] [--type wiki|skills|core|all]`
- `kb-tool read <path> [--section H] [--lines A-B] [--meta-only]`
- `kb-tool tasks [--status open|doing|waiting|done|all]`
- `kb-tool gate [--resume RUN_ID] [--full]`
- `kb-tool journal list|show|start|checkpoint|park|resolve|finish`
- `kb-tool recall <query> | import | reindex | stats`
- `kb-tool lint` · `kb-tool review` · `kb-tool parity` · `kb-tool filter-stats` · `kb-tool delegate`
- `kb-tool disk status|review|propose|pending` (section 3.5)
- `kb-tool linux-test [REPO]` (section 1)
- `kb-tool test [REPO]` runs a Python project's test files side by side, slowest first
- `kb-tool agents` (section 3.6) · `kb-tool sso` · `kb-tool move` (section 1)

`tool_guard.py` enforces this in code across **every** adapter (Claude `PreToolUse`, Gemini `BeforeTool`, OpenCode plugin, Pi native extension, and `PATH` shims for `rg`/`grep`/`find` inside `PushGuardEnv`):
- Broad raw sweeps over `wiki/` or `skills/` are blocked (exit 2) with the exact `kb-tool` replacement printed to stderr.
- Targeted single-file reads and all searches inside `core/` or outside the KB repo remain allowed.
- Can be disabled with `KB_TOOL_GUARD=0`.

### 2.4 Fail-Open Tool-Output Filtering (`tool_filter.py`)
Noisy shell commands eat thousands of context tokens. `tool_filter.py` intercepts an explicit allowlist of commands via `PushGuardEnv` shims and Pi's `tool_result` hook:
- **Allowlist:** `git status`, `git log`, `git diff` (skipping machine flags like `--porcelain` / `-z`), `ls -R` / `ls --recursive`, `pytest` / `unittest`, and `npm install` / `npm ci`.
- **Safety guarantees:**
  - Small output (`≤ 40 lines` and `≤ 8,000 chars`) passes through untouched.
  - Any filter error — or any case where the filtered output isn't smaller — fails open and returns the raw output.
  - Full raw output is saved privately under `~/.config/kb-harness/filtered_output/` (`0600`) and referenced on the final line of the shortened output so the agent can inspect any slice if needed.
  - Disable anytime with `KB_TOOL_FILTER=0`; inspect cumulative savings with `kb-tool filter-stats`.

### 2.5 Efficiency Engine & Staged Review Queue (`review_queue.py`)
At the end of finished turns, `detect_turn_efficiencies()` runs deterministically in Python (0 tokens) over the turn's step list to spot repeated manual work that ordinary scripts could do instead (e.g. repeated grep/read loops, manual checks, boilerplate edits):
- Proposals (Efficiency Engine candidates, skill patches, memory/rule updates) are staged out-of-repo in `~/.config/kb-harness/review_queue.json` (mode `0600`).
- **Nothing auto-edits the knowledgebase.** Every staged proposal requires explicit human approval via `/api/review-queue` or `kb-tool review`.

### 2.6 Cross-CLI Historical Recall (`chat_import.py` + SQLite FTS5)
`kb-tool recall import` performs an idempotent, read-only import of historical sessions from all 6 local CLI stores (`claude` including subagents, `opencode` SQLite, `agy`, `agy-cli`, `gemini`, `pi`) into `harness.db`, indexed by SQLite FTS5 (`messages_fts`) and deduplicated by `(source, external_id)`. Query past decisions across every CLI in milliseconds with `kb-tool recall <query>`.

---

## 3. Parallelism, Rollback & Durable Workflows

### 3.1 Parallel Chats & Advisory File Claims (`claims.py`, `concurrency.py`, `commit_own.py`)
By default (**Settings → Parallel chats**), multiple write chats can run simultaneously in the same workspace without clobbering each other:
- **Per-file claims:** On first edit, a chat claims that file (`~/.config/kb-harness/parallel/`) until its turn ends.
- **Pre-edit enforcement:** Enforced before the write occurs via hooks in Claude Code (`PreToolUse`), OpenCode (`opencode_claims_plugin.js`), Gemini CLI (`BeforeTool` entry `kb-parallel-claims` in `~/.gemini/settings.json`), and Pi (`pi_package`). If another chat holds the file, the hook waits up to 2 minutes, then refuses with the holder's chat title.
- **Serialized git gate:** Index-changing git commands run one at a time across chats. While another chat is writing in the repo, sweeping commands (`git add -A`/`.`, `git commit -a`, bare `git commit`, `git stash`, `git checkout <branch>`, bare `git reset`, `merge`/`rebase`/`pull`) are refused.
- **Per-chat surgical commits (`commit_own.py`):** Because the edit hook saves a pre-edit snapshot of each touched file (`snapshots/<session>/`), `.venv/bin/python -I core/harness/commit_own.py -m "..." <file>...` can merge and commit *only* this chat's hunks onto `HEAD` using `git merge-file` in a private index — refusing cleanly on overlap — even while another chat has uncommitted edits in the same file.
- **Scoped write locks (`concurrency.py`):** If Parallel chats is turned off (or a chat sets an explicit `write_scope`), read-only (`plan`) turns run concurrently, disjoint write scopes run concurrently, and overlapping write scopes queue in order.

### 3.2 Non-Invasive Git Checkpoints & File-Level Rewind (`checkpoints.py`)
Before each write turn, KB// Harness captures a git tree snapshot using a **temporary `GIT_INDEX_FILE` + `git write-tree`**:
- Never touches `.git/index`, never pollutes `git status`, and never creates `git stash` entries.
- **Rewind** restores modified tracked files back to any prior turn's exact tree snapshot (scoped strictly to that chat's edited files when Parallel chats is on).

### 3.3 Durable Step Journals & Resumable Gates (`journal.py`, `gate_workflow.py`)
Long multi-stage jobs don't have to restart from scratch on failure or interruption:
- `journal.py` writes append-only JSONL step logs to `~/.config/kb-harness/journals/` (mode `0600`), recording each step before running and before returning.
- Supports idempotent `request_id`s, `replay="unsafe"` guards (preventing blind retries of side-effecting steps), and parked maintainer signals.
- `gate_workflow.py` (`kb-tool gate`) runs the 4-stage KB validation pipeline (`code_check` → `merge_gate` → `cite_review` → `integrity`). Re-running `kb-tool gate --resume <run_id>` replays passed stages from disk and resumes directly at the failed stage.
- **Pi Durable chats go further (`pi_durable/`, `pi_jobs.py`).** Their jobs live in the chat's own SQLite file, so they survive a restart of the harness and go on by themselves. A job that needs your go-ahead ends the turn and shows a card with **Approve**, **Decline** and **Stop job**; nothing runs while it waits, and your answer carries the chat on.

### 3.4 Guardrails & Post-Write Auto-Gate (`PushGuardEnv`, `concurrency.py`)
- **Git Push Guardrail:** Every adapter runs inside `PushGuardEnv` (`adapters/base.py`), which wraps `git` on `PATH` and blocks `git push`, `git push --force`, `git reset --hard`, and `git clean -f` unless explicitly authorized for that turn.
- **Post-Write Integrity Gate:** After KB writes, `concurrency.py` automatically runs `integrity_check.py --quick` and `install.py --check` and displays the exact pass/error status in the UI banner.

### 3.5 Disk Watchdog & Approved Cleanup (`disk_watchdog.py`, `disk_cleanup.py`)
Agents fill disks: builds, browser profiles, container images and test copies pile up unnoticed. Below **10 GB** free, all agent work halts until you have reviewed a cleanup:
- **One shared halt:** running turns stop, and queued messages, auto-resumes, subagents and gates wait. The halt stays on even if space comes back by itself.
- **Agents may look but not delete.** They run `kb-tool disk review` to size the usual leak spots, then `kb-tool disk propose PATH... --why "..."` to put items in front of you.
- **You decide item by item.** Tick what may go on the banner and confirm, or press **Keep**. Only the items you ticked are deleted. `kb-tool disk pending` shows what is waiting and your answers.
- **Only you clear the halt**, with **Resume work** on the banner or `python3 core/harness/disk_watchdog.py resume` in your own terminal. It needs 15 GB free, so the halt doesn't come straight back.
- **Early warning:** below 20 GB, agents are told not to start large downloads or builds. After each turn the harness also lists anything over 50 MB that turn left in the temp folders.

Change the limits in `config.json` under `maintenance`: `disk_halt_gb`, `disk_warn_gb` and `disk_resume_margin_gb`.

**What it doesn't cover:** Claude Code and Antigravity sessions you start in a plain terminal, unless you add `python3 -I <repo>/core/harness/disk_watchdog.py hook` as a pre-tool hook in their own settings. The full rule is in [`host_resources.md`](../core/conventions/host_resources.md).

### 3.6 Talk to Every Agent (`agent_chats.py`)
When a chat hands work to subagents, and those start their own, you can step in at any layer:
- **Find it:** the bar over the composer counts the chat's agents and opens them as a tree. *Open its chat* on a subagent's step, or in the Command view, goes straight there.
- **Write to it while it works.** Its tools pause, your message arrives as a real user turn, and it then finishes its job. The agent above it is told that you stepped in.
- **Stop it** without stopping the rest of the chat.
- **Go on after it has finished:** it keeps everything it knew, and you can send its new answer to the main chat.
- **Add a queued message to a running turn** with *Add now* in the queue, instead of interrupting it.
- **From a script or by voice:** `kb-tool agents` lists them, with `show`, `tell` and `stop`; the voice assistant has the same four actions.

Works with Claude Code's subagents and with agents started by `kb-tool delegate` on any CLI. Other CLIs' own built-in subagents can't be written to: those CLIs offer no way in.

---

## 4. Multi-CLI Adapters, Routing Combos, Quotas & Costs

### 4.1 Built-In Adapters & Capability Parity (`adapters/`, `capabilities.py`)
KB// Harness wraps 5 CLIs behind `BaseAdapter` (`core/harness/adapters/base.py`):

| Adapter | CLI | Highlights |
|---|---|---|
| `claude` | Claude Code | Streaming JSON events, `--settings` PreToolUse hooks for claims & tool guard, OAuth or `ANTHROPIC_API_KEY`. |
| `gemini` | Gemini CLI | BeforeTool hooks in `~/.gemini/settings.json` (inert outside harness), OAuth or `GEMINI_API_KEY`. |
| `agy` | Antigravity CLI | Live Gemini & 3p model catalog with isolated Gemini vs. 3p Claude quota tracking. |
| `pi` | Pi (`@mariozechner/pi-coding-agent`) | Auto-loads `core/harness/pi_package/` (native `kb_search`, `kb_read`, `kb_tasks`, `kb_gate`, `kb_review`, `kb_journal`, `kb_recall`, `kb_delegate`, `kb_colab` tools + `tool_guard`, `tool_filter`, `claims` hooks). Supports GitHub Copilot, Google, OpenAI, and custom models. |
| `opencode` | OpenCode | Per-run `opencode_claims_plugin.js` via `OPENCODE_CONFIG_CONTENT`, zero-retention free models, step token accounting. |

- Run `kb-tool parity` (or `GET /api/capabilities`) to verify capability parity across all 5 adapters.
- Manage CLIs, one-click installs, mode-`0600` provider API keys (`provider_keys.json`), and interactive web-PTY OAuth logins under **Settings → Agents**.
- Build custom adapters by subclassing `BaseAdapter` in `core/harness/adapters/base.py`.

### 4.2 Routing Combos & Subagent Delegation (`combos.py`, `subagent.py`)
- Define named ordered `(adapter, model)` fallback chains in `config.json` under `"combos"` (built-in defaults: `knowledge`, `code`, `cheap`, `general`, plus custom names).
- Walking a combo checks `quota.is_option_eligible()` at every step, skipping exhausted, busy, unauthenticated, vetoed, cooled-down, or usage-credit-only options with a transparent trace.
- `kb-tool delegate --combo cheap --prompt "..."` (and `kb_delegate` on Pi) dispatches bounded subagent jobs to cheaper/free models with `PushGuardEnv` (`allow_push=False`), nesting-depth guards, and automatic usage/cost recording.

### 4.3 Live Quota Probing, Overload Backoff & Automatic Stand-In Fallback (`quota.py`)
- **Live probing:** Refreshes CLI usage windows every 30 s while visible and tracks cooldowns in `quota_state.json`.
- **Overload vs. Quota separation:** Transient provider overload (HTTP 503/529, "overloaded", "high demand") retries in place after `10s → 30s → 60s` with a clean status line before entering a short `busy` cooldown.
- **Measured limits:** Records limit/recovery events (`limit_events.jsonl`) and per-model daily requests/tokens (`model_usage.json`). Parses exact reset timestamps from CLI error messages; falls back to measured median recovery times when no reset is stated.
- **Automatic stand-in fallback:** When a hard quota wait exceeds 20 minutes (**Settings → Keep going on a stand-in**), the harness hands off the turn to the best eligible stand-in model with `turn_resume_context` (the commit the stopped turn started from + files its edit tools touched), then returns the chat to its primary model once that resets. Never auto-picks free-tier keys or models vetoed for prompt training.

### 4.4 Cost-at-List-Price Accounting (`costs.py`, `models.json`)
- Tracks **list-price equivalent USD** (what your token usage would cost at published API list prices) alongside **actual metered spend** (`$0` for flat subscriptions, free tiers, or local models).
- Model catalog, quota families, default combos, and list prices live in `core/harness/models.json` and can be overridden out-of-repo in `~/.config/kb-harness/models.json`.

---

## 5. UI Workspace, Command View, KB// Wiki & Mobile App Shell

- **Dockable Multi-Pane Workspace (`dock.js`):** Split any view right or down (Chat, Files/Vim editor, PTY Terminal, Command/Ops, Voice, Tasks board, Health & Git, Settings), drag gutters, drag headers to rearrange, maximize, and save per-device layouts (`Alt+1…8`, `Alt+\`).
- **Native Mobile App Shell (`mobile_nav.js`, `native_ui.css`):** Below `820px`, switches to a phone-native shell with per-view headers, 2-level Chat push stack with edge-swipe back, bottom tab bar + swipe-to-dismiss **More** sheet, and installable PWA icons (`/manifest.webmanifest`).
- **Your Scrolling Decides (`reading.js`):** Live updates never move what you are reading, in any view. A view follows the newest content only while you are at its newest end; otherwise a small **New** button appears and takes you there.
- **Command / Ops View (`ops_api.py`, `ops.js`):** Live cards for every active turn showing workspace path, scope, session ID, prompt, active subagents (flagging any subagent that inherits the lead model without an explicit `model`), full command lines + working directories, held file claims, and descendant-only process stop (`SIGTERM` / Force).
- **Integrated Authenticated KB// Wiki (`wiki_server.py`, `wiki_job.js`):** Under **Settings → Background Jobs → KB// Wiki**, click **Start**, **Rebuild**, or **Stop** to serve `_site/` directly at **`/wiki-site/`** behind Harness authentication (returns HTTP 503 when stopped). Works identically on macOS, Linux, Docker, and Tailscale Serve HTTPS with zero extra open ports.
- **Scheduled Jobs (`scheduled_tasks.py`):** Ask any agent for "every Sunday at 9, check the links", or use `kb-tool schedule`. A job is a shell command (no tokens) or a message to an agent (uses your allowance on every run). Each has its own chat for results, runs once after a missed time, pauses after five failures in a row, and can never push. One comes built in: a weekly knowledgebase health check that writes only about errors and new warnings.
- **Dynamic Domain Themes (`themes.py`, `theme_cli.py`):** `kb-theme <domain>` recolors all connected screens in real time (`core` cyan, `engineering` green, `offensive_security` red, `defensive_security` blue). Reads `core/site/static/css/themes/*.css` plus custom themes in `~/.config/kb-harness/themes/`. Override or pin a custom accent in **Settings → Appearance**.

---

## 6. Optional Integrations (`plugins.py`)

Optional subsystems register declaratively via `HarnessPlugin` (`/api/plugins`) so they can be inspected or toggled cleanly.

### 6.1 Voice, LiveKit, On-Device Wake Word & Local Voice Cloning
- **Two engines, one instant switch (`Alt+E`):**
  - **Local (default):** Supervised local `livekit-server` (signaling proxied same-origin at `/lk/rtc`), `faster-whisper` (`base.en`) STT, and macOS `say` or local zero-shot voice cloning. Nothing leaves your machine except what the chat's model sees.
  - **Cloud:** LiveKit Cloud (with automatic 8 s fallback to your local server if browser media is blocked) + LiveKit Inference STT + ElevenLabs TTS + optional **General Questions → Gemini** toggle (with keyless tools: `ddgs` web search, page reader, camera, arithmetic, unit/currency conversion, weather, timers/reminders — never burns chat tokens).
- **Local Voice Cloning:** Cross-platform zero-shot voice cloning — **Apple Silicon (macOS)** uses MLX (`mlx-audio` / Qwen3-TTS); **Linux / Windows** uses PyTorch (`qwen-tts` / `soundfile`, CUDA when available with CPU fallback).
- **On-Device Wake Word (`wake_local.js`, `wake_worklet.js`):** Runs openWakeWord feature models in-browser via `onnxruntime-web` (SHA-256 pinned, downloaded on demand by `voice_assets.py` into git-ignored `static/vendor/`). Train any phrase in 4 takes; uses a browser Web Lock so only one tab listens at a time, self-heals stuck Firefox mic streams, and supports mid-call wake cut-in to interrupt a working turn.
- **Shared Memory & Efficiency (Two-Way Voice ↔ Chats/KB):**
  - **Voice → Chats & Efficiency:** Voice turns routed to a chat run through the full chat pipeline (`harness.db`, FTS5, `compaction.py`, `review_queue.py`). Voice **General Questions** exchanges are also mirrored into `harness.db` + SQLite FTS5 (`source="voice"` via `/api/livekit/bridge/record_voice` and `chat_import.py`) and checked by `detect_turn_efficiencies()`, so every chat model and `kb-tool recall` learns from spoken sessions too.
  - **Chats & KB → Voice:** Both spoken calls (`agent.py`) and Voice text chat (`text_chat.py`) expose a `recall_kb_and_chats` tool backed by `/api/livekit/bridge/recall` (searching `harness.db` FTS5 + `kb-tool search`), so the Voice Assistant recalls past chat decisions and KB skills/wiki on demand.
- **Spoken Chat Control & Camera:** Say *"next chat"*, *"previous chat"*, *"new chat in plan mode"*, or *"switch to the … chat"*. Optional camera preview saves the end-of-request frame to `~/.config/kb-harness/live_frames/` for the agent.
- **Configurable Persona (`persona.py`):** Neutral `"Assistant"` default (HUD tag `KB//Assistant`); setting a name in Settings updates the topbar to `KB// <NAME>`, the Voice HUD to `KB//<Name>`, and the `[KB-HARNESS IDENTITY]` prompt across every CLI.

### 6.2 Colab GPU / Local OpenAI-Compatible LLMs (`colab_gpu.py`)
Under **Settings → Colab GPU** (also `kb-tool colab`, Pi `kb_colab`, and Voice bridge):
- Verifies Google sign-in and Colab access non-interactively, tracks live per-model status (`/props` + `colab sessions`), and manages Start / Stop / Extend / Restart / Reset-tunnel with zero tokens.
- Ships with abliterated DeepSeek as the default profile and supports adding/removing custom GGUF models (auto-synced to Pi's `models.json`).

---

## 7. Security Model, Backups, Verification & Uninstall

- **Authentication & Network:** Loopback-only (`127.0.0.1`), `scrypt` password hashing, optional RFC 6238 TOTP 2FA, signed `HttpOnly; SameSite=Strict` cookies, per-session CSRF tokens, WebSocket Origin validation, a page key beside the cookie, login rate limiting, and **Tailscale Serve** (private tailnet HTTPS — never Funnel) for remote/phone access.
- **A stolen cookie opens nothing:** browsers send a cookie to every server on the same host name, whatever its port, so another web server on your machine would receive the harness's. Each request therefore also needs a key that is kept in the page's own storage, which only the harness's own pages can read (`auth.py`, `page_key.js`).
- **Backup & Migration (`backup.py`):** Under **Settings → Backup & Migration**, export a portable `.tar.gz` (config, safe online SQLite backup of `harness.db`, journals, review queue, `wiki/`, `skills/`, `core/` working files) and import it on any new machine with path-traversal/symlink rejection and `0600` secret permissions.
- **Automated Verification Suites:**
  - Unit tests: `.venv/bin/python -m pip install -e '.[dev]'` once, then `.venv/bin/python -m pytest core/harness/*_tests.py`. Tests that need the optional voice packages are skipped without them.
  - Headless browser UI checks: `.venv/bin/python -m core.harness.ui_check` (disposable server + Chrome desktop & phone emulation, zero tokens via `fake_claude.py`).
  - Wake-word & real-call checks: `wake_check.py` and `live_check.py`.
- **Clean Uninstall:** Run `python3 core/skills/setup/install.py --uninstall --dry-run` to preview, then `--uninstall` (or `--uninstall --keep-repo`). See [`QUICKSTART.md`](QUICKSTART.md#4-clean-uninstall).
