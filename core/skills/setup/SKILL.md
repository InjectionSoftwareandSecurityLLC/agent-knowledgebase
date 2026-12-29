---
name: setup
description: >
  Install, verify, or repair the knowledgebase on this device so agents load
  it automatically. Use when the maintainer says "set up my agent knowledgebase",
  after cloning onto a new machine, after adding a domain, or whenever skills
  aren't loading or something seems broken.
sensitivity: public
wiki: []
external: []
---

# Set Up the Knowledgebase

**Use this when:** connecting the knowledgebase to an agent tool, or fixing that connection.

## Rules
- The repository is the **only source of truth**. Setup creates pointers to it and never copies content.
- Setup must be **safe to run repeatedly**. Run it again after any structural change.
- Never overwrite something you didn't create. Report conflicts and ask.

## Steps

**All supported harnesses (Claude Code, Antigravity, Gemini CLI, Pi, OpenCode) on Windows, Linux, and macOS:**
1. Confirm the knowledgebase path. It must contain `AGENTS.md` and `core/SKILL.md`. If it doesn't exist yet, ask the maintainer where to clone or copy it from.
2. Run the unified cross-platform installer (`python3 <path>/core/skills/setup/install.py --check`, or `py` on Windows; `setup.sh` remains as a POSIX wrapper) and read the report.
3. Run `python3 <path>/core/skills/setup/install.py --venv` (adding `--target claude|antigravity|gemini|pi|opencode|all`, `--with-pdf`, `--with-voice`, or `--with-pi-durable` / `--no-pi-durable` as needed) to install or repair. For each selected harness it:
   - links `<skills-dir>/knowledgebase` → `core/`, and `<skills-dir>/<domain>` → each `skills/<domain>/` router (skipping `_drafts`)
   - removes stale links pointing into this repo that no longer match a router
   - writes the marked pointer block (`<!-- agent_knowledgebase:start ... -->`) into the harness's global instructions file:
     - **Claude Code:** `~/.claude/CLAUDE.md` and `~/.claude/skills/`
     - **Antigravity (App, CLI, IDE):** `~/.gemini/GEMINI.md` and `~/.gemini/config/skills/` (also checks `~/.gemini/config/GEMINI.md` doesn't hold a duplicate block)
     - **Gemini CLI:** `~/.gemini/GEMINI.md` and `~/.gemini/skills/`
     - **Pi (`@earendil-works/pi-coding-agent`):** `~/.pi/agent/AGENTS.md` and `~/.pi/agent/skills/` (also enforces mode `700` on `~/.pi` and `~/.pi/agent`; `pi` stops recursing once a folder has `SKILL.md`, so nested skills aren't loaded at startup)
     - **OpenCode:** no pointer block, because a global `AGENTS.md` there would hide `~/.claude/CLAUDE.md`, which OpenCode reads. It uses `~/.claude/skills/` when `~/.claude` exists (else `~/.config/opencode/skills/`), and gets `~/.config/opencode/plugins/agent_knowledgebase.js`, which lists only the routers, asks before risky git commands and loads `AGENTS.md` if nothing else points to it
   - creates `core/state.md` and `core/tasks.md` if they're missing; a new `state.md` has `app_workspace | not set: ask`, so ask the maintainer where new projects should live and record it ([new_project](../new_project/SKILL.md) refuses to create one until it's set)
   - with `--venv`, creates `.venv/` and installs `core/site/requirements.txt` and `core/harness/requirements.txt`
   - **Pi Durable** (the recommended way to run Pi models in the web harness; optional): reports whether its runtime is installed. `--with-pi-durable` (or `--target pi-durable`, or `--target all`) installs it with `npm ci` in `core/harness/pi_durable/` (needs Node.js 22.13+ and npm); an interactive `--venv` run asks `[Y/n]`; `--check` and non-interactive runs only recommend it; `--no-pi-durable` skips it. Once installed, the KB's durable tools and jobs load on their own and the harness enables the adapter when it first detects it. See [pi_durable/README.md](../../harness/pi_durable/README.md)
4. Fix any remaining **PROBLEM** lines. A typical one is a name collision with an unrelated existing skill: ask the maintainer which one to rename.
5. Run `setup.sh --check` again. It must report "All good."
6. **Optional — Universal Web KB Harness (`core/harness/`):** Ask the maintainer if they also want to set up the self-hosted web KB Harness so all their devices (including phone browsers over Tailscale) can use the KB interactively. If yes, launch the guided browser Setup Wizard (`.venv/bin/python -m core.harness.server setup`, or follow [harness](../harness/SKILL.md) for headless CLI): it handles password setup, scannable TOTP 2FA QR code, auto-detected adapter checkboxes (plus **Other** for agent-built custom adapters against `core/harness/adapters/base.py`), optional universal agent name/wake-word, private Tailscale Serve HTTPS, and background service install.
7. Start a new session (or run `/skills reload` in CLI) so the harness loads the routers.

**Harness-specific extras (after `setup.sh`):**
- **Claude Code:** git push / destructive-git guardrail lives in `~/.claude/settings.json` (`PreToolUse`, matcher `Bash`, running `skills/engineering/practices/guardrails/block_dangerous_git.py --ask`).
- **Antigravity:** mirror the git guardrail in `~/.gemini/config/hooks.json` (`PreToolUse`, matcher `run_command`, running `skills/engineering/practices/guardrails/block_dangerous_git.py --ask` — emits `force_ask` so cached permissions cannot bypass a push). Confirm `nonWorkspaceFileAccessPolicy` allows reading the KB when working in other workspaces.
- **Pi:** if configuring a provider key (e.g. `google`), keep it in the system keystore and have `~/.pi/agent/auth.json` (`600`) read it from there, never plaintext:
  - macOS: `security add-generic-password -a "$USER" -s <service> -w`, then `"key": "!security find-generic-password -a \"$USER\" -s <service> -w"`.
  - Linux with a keyring (`libsecret` + `gnome-keyring`, both on Omarchy): `secret-tool store --label=<service> service <service>`, then `"key": "!secret-tool lookup service <service>"`.
  - Docker, or a server with no unlocked keyring: save the key in the harness (Settings → adapters; `provider_keys.json`, mode 600), which passes it to Pi as an environment variable.
  Optionally scope `enabledModels` in `~/.pi/agent/settings.json` (`600`) to working `provider/model` IDs for `Ctrl+P` cycling, then verify with `pi auth check --provider <provider>`.

**Other agent tools:**
1. Find the tool's global instructions file (e.g. Codex reads `~/.codex/AGENTS.md`). Check the tool's documentation.
2. Add the same pointer block: the knowledgebase path, "follow `AGENTS.md`", the session-start draft check, and "if uncertain, grill me."
3. If the tool supports `SKILL.md` folders, symlink the routers the same way `setup.sh` does.

**Uninstall (clean removal):**
- Run `python3 <path>/core/skills/setup/install.py --uninstall --dry-run` to preview, then `--uninstall` (or `--uninstall --keep-repo` to keep the repo folder; add `--yes` for non-interactive use).
- Removes only the managed KB pointer blocks, KB skill symlinks, KB hooks in `~/.gemini/settings.json`, the OpenCode plugin file, OS background service (`com.kb.harness.plist` / `kb-harness.service`), `~/.config/kb-harness/`, and (unless `--keep-repo`) the KB repository itself — leaving other harnesses' own configs, skills, and notes intact.

## Decisions
- If skills don't appear in Claude Code → check that the links resolve (`ls -L ~/.claude/skills/<name>/SKILL.md`), then start a new session.
- If a symlinked skill in `~/.gemini/config/skills/` or `~/.pi/agent/skills/` doesn't appear → check `ls -L <skills-dir>/<name>/SKILL.md`, verify `SKILL.md` has both `name:` and `description:`, and reload or start a new session.
- If `pi` reports `stored key did not resolve` → run `pi auth check --provider <provider>` and choose **Always Allow** if macOS Keychain prompts; on Linux, unlock the keyring (log in to the desktop once).
- If OpenCode ignores the knowledgebase's rules → run `install.py --check --target opencode`, then `opencode debug agent build` in the project: nested skills should show as denied. OpenCode takes its folder from `$PWD`, so a script that starts it must set `PWD` as well as the working directory.
- If the repository moved → rerun `setup.sh` and re-point the symlinks and pointer blocks in any other configured harnesses.
- If unsure → grill the maintainer.
