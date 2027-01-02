---
name: harness
description: >
  Set up, run, secure, or extend the bundled KB Harness web app
  (`core/harness/`) for private multi-device access over Tailscale Serve,
  multi-harness chat (`agy`, `pi`, `claude`, `gemini`, or custom adapters),
  KB health audits, and serialized git sync. Use when setting up remote/phone
  access, installing OS services (macOS launchd / Linux systemd), or building a
  custom adapter.
sensitivity: public
wiki: []
external: []
---

# KB Harness

**Use this when:** configuring private multi-device access to the KB from any browser (laptop, phone, dedicated Linux/Omarchy host), managing the background service, or adding a custom agent adapter.

## Rules
- **Bind loopback only (`127.0.0.1`)** by default; expose privately over **Tailscale Serve** (`tailscale serve --bg`), never Tailscale Funnel or unauthenticated public ports.
- **Keep secrets out of git:** auth hashes, TOTP keys, session secrets, workspace allowlists, and `harness.db` live strictly in `~/.config/kb-harness/` (mode `700`/`600`). Never commit them into the KB.
- **Never auto-push:** all adapters run inside `PushGuardEnv` (`core/harness/adapters/base.py`), blocking `git push` and `git reset --hard` unless the maintainer explicitly authorizes a push.
- **On new/open-source installs, ask about adapters:** auto-detect installed harnesses (`agy`, `pi`, `claude`, `gemini`), pre-check detected ones for user confirmation (or show all 4 if none are detected), and honor the **Other** option by implementing custom adapters against `core/harness/adapters/README.md`.

- **Never check the session cookie by itself:** use `require_auth` or `session_of` ([`auth.py`](../../harness/auth.py)), which also want the page's key.

## Steps

### 1. First-time setup (macOS or Arch/Omarchy Linux)
1. Ensure `.venv` and harness routers are installed:
   ```sh
   core/skills/setup/setup.sh --venv
   ```
2. Launch the **guided browser Setup Wizard** (recommended — opens `http://127.0.0.1:8787` so the maintainer sets their password, scans a TOTP 2FA QR code in Authy/authenticator, confirms detected adapters or describes **Other** adapters, optionally sets a universal agent name/wake-word, enables private Tailscale HTTPS, and installs the background service without terminal password prompts):
   ```sh
   .venv/bin/python -m core.harness.server setup
   ```
3. **Headless / SSH CLI alternative** (when no local browser is available):
   ```sh
   .venv/bin/python -m core.harness.server init [--enable-totp] [--adapters agy,pi,claude,gemini]
   .venv/bin/python -m core.harness.server serve
   .venv/bin/python -m core.harness.server tailscale --port 8787
   .venv/bin/python -m core.harness.server service --install
   ```

4. For the on-device voice wake word, fetch its pinned assets once (about 14 MB into the git-ignored `core/harness/static/vendor/`), then train each wake phrase in the **Voice** view on every device that will listen:
   ```sh
   .venv/bin/python -m core.harness.voice_assets
   ```

### 2. Rehosting onto a dedicated Linux / Omarchy AI hub
One command each side; the maintainer shouldn't have to set anything up by hand ([`move.py`](../../harness/move.py)).
1. On the old machine: `kb-tool move list` (what goes, what stays), then `kb-tool move pack` (`--skip PATH`, `--also PATH`). It takes everything: the knowledgebase, `app_workspace`, projects mapped in `skills/projects`, and the agents' and apps' settings and chats, uncommitted work included.
2. Send the file with the `tailscale file cp` line it prints. It holds keys: never commit or upload it.
3. On the new machine, run the line it prints: `tar xzf kb-move.tar.gz && ./kb-move/restore`. It installs packages (Arch), puts everything back, rebuilds the environments, and starts the harness.
4. It ends with the few things only the maintainer can do, such as signing in to Tailscale and Claude. After those: `kb-tool move finish`, which does only what is still missing.
5. Update `agent_host` in `core/state.md`, stop the old machine's harness, and delete both copies of the file.

### 3. Adding a custom ("Other") adapter
1. Read [`core/harness/adapters/README.md`](../../harness/adapters/README.md) and [`core/harness/adapters/base.py`](../../harness/adapters/base.py).
2. Create `core/harness/adapters/<name>.py` implementing `BaseAdapter` (`detect`, `stream`, `PushGuardEnv`) and exporting `ADAPTER_CLASS`.
3. Add `<name>.py` to `core/harness/adapters/README.md` and run `integrity_check.py`.

## Decisions
- If the maintainer does not use Tailscale → run `server.py serve --tls-cert <cert> --tls-key <key>` or front `127.0.0.1:8787` with Caddy/Nginx TLS while keeping mandatory app auth enabled.
- If a session is blocked in `queued` state → another chat holds an overlapping **Write scope** on the same workspace (or Settings > Parallel chats is off); clear the scope, or switch to **Plan** mode.
- If an agent reports "KB-HARNESS PARALLEL: … is being edited by the chat …" → another running chat holds that file (`core/harness/claims.py`); let it finish, or have this chat work on other files. `GET /api/sessions` (`concurrency.parallel`) and the Command view (FILES HELD on each card) show who is writing and which files are claimed. Claude Code, OpenCode and Gemini CLI are stopped before the edit; other adapters are only warned after it.
- To read, correct or stop one agent inside a chat, at any depth → the *agents* bar over the composer, *Open its chat* on its step, or `kb-tool agents [list|show|tell|stop]` ([`agent_chats.py`](../../harness/agent_chats.py)). Other CLIs than Claude can't take a message mid-turn: they are stopped and resumed with it.
- If the maintainer wants something done at set times → `kb-tool schedule add --help`; add only what they asked for.
- If a chat says **Provider busy** (HTTP 503/529, "high demand", "overloaded") → that's the provider, not your quota: the harness already retried three times and set a short `busy` cooldown with an auto-resume. Let it resume, or switch models. Measured limits and recoveries are in `~/.config/kb-harness/limit_events.jsonl`, and per-model usage in `model_usage.json`.
- If unsure → grill the maintainer.
