# Quickstart Guide

This guide covers setting up the three layers of the repository in order:

1. **The Knowledgebase** (`skills/`, `wiki/`, `core/`) — plain Markdown for any AI coding CLI or IDE.
2. **KB// Wiki** (`core/site/`) — the standalone, searchable human-readable wiki.
3. **KB// Harness** (`core/harness/`) — the optional self-hosted web app to drive and manage it all.

---

## 1. Install the Knowledgebase (Linux & macOS)

Requires **Python 3.10+**.

```bash
git clone <repo-url> agent-knowledgebase
cd agent-knowledgebase

# Wire detected agent CLIs (Claude Code, Gemini CLI, Antigravity, Pi) and create .venv
python3 core/skills/setup/install.py --venv
```

### Useful installer flags

| Flag | What it does |
|---|---|
| `--venv` | Creates `.venv/` and installs the package in editable mode (`pyproject.toml` + `site` extra). On macOS, automatically locates Python 3.10+ even if `/usr/bin/python3` is Apple's Python 3.9. |
| `--target <name>` | Explicitly wire one or more harnesses (`claude`, `antigravity`, `gemini`, `pi`, or `all`). Repeatable. Defaults to auto-detecting installed CLIs. |
| `--with-pdf` | Installs optional cross-platform PDF/image dependencies (`pypdf`, `pypdfium2`, `Pillow`) for `read_pdf` and `trace_image`. |
| `--with-voice` | Installs optional LiveKit / Whisper / Gemini voice dependencies. |
| `--check` | Verifies pointer blocks, skill symlinks, `core/state.md`, `core/tasks.md`, and `.venv` without modifying anything. |

### Verify your setup

```bash
.venv/bin/python core/skills/setup/install.py --check
.venv/bin/python core/skills/integrity/kb_health.py --quick --skip-export
```

### First-run files created for you
- **`core/state.md`** — tracks `app_workspace` (where new projects go), `agent_name`, and draft-review state.
- **`core/tasks.md`** — your open task list read at the start of every session.
- **`core/identity.md`** — optional attribution stub if you write `attributed` files.

Using another tool (Cursor, Windsurf, Codex, OpenCode, or a custom LLM)? Point its system instructions at [`AGENTS.md`](../AGENTS.md).

---

## 2. Run KB// Wiki Standalone (No Harness Required)

**KB// Wiki** builds a fast, searchable static website from your Markdown:

```bash
# Build _site/
.venv/bin/python core/site/kbsite.py build

# Serve locally at http://localhost:8000 (add --port 8080 to change port)
.venv/bin/python core/site/kbsite.py serve
```

See the full **[KB// Wiki Application Guide](KB_WIKI.md)** for search, themes, diagrams, static hosting, and authoring.

---

## 3. Optional: Launch KB// Harness

### Option A: Docker *(Recommended for Windows, or zero-install on macOS & Linux — ARM64 & x86_64)*

Docker is the officially supported path on Windows and works identically on Apple Silicon, ARM64 Linux, and x86_64:

```bash
git clone <repo-url> agent-knowledgebase
cd agent-knowledgebase
python3 core/skills/setup/install.py --docker --build
```

`install.py --docker` auto-detects your host LAN IP and passes `KB_LIVEKIT_NODE_IP` to Docker Compose so local auth-free LiveKit voice works across **Firefox, Chrome, Safari, and Edge**.

Open **[http://127.0.0.1:8787](http://127.0.0.1:8787)** to walk through the 5-step Setup Wizard.

### Option B: Native macOS or Linux

After running `python3 core/skills/setup/install.py --venv`:

```bash
.venv/bin/python -m core.harness.server setup
```

Then open **[http://127.0.0.1:8787](http://127.0.0.1:8787)**.

See the full **[KB// Harness Application Guide](KB_HARNESS.md)** for adapters, OAuth/API keys, voice & cloning, Colab GPU, Tailscale Serve HTTPS, and backups.

---

## 4. Clean Uninstall

To remove every trace of the KB without breaking other harnesses' own configs, skills, or notes:

```bash
# Preview everything that will be modified or deleted (touches nothing)
python3 core/skills/setup/install.py --uninstall --dry-run

# Interactive uninstall (prompts for confirmation)
python3 core/skills/setup/install.py --uninstall

# Remove harness edits, OS service, and ~/.config/kb-harness/, but keep the repo folder
python3 core/skills/setup/install.py --uninstall --keep-repo
```

What `--uninstall` cleans up:
- Removes only the `<!-- agent_knowledgebase:start ... -->` pointer blocks from `~/.claude/CLAUDE.md`, `~/.gemini/GEMINI.md`, and `~/.pi/agent/AGENTS.md` (deletes a file only if it becomes empty).
- Unlinks only skill symlinks/junctions pointing into this KB repo.
- Removes only `kb-parallel-claims` and `kb-tool-guard` hooks from `~/.gemini/settings.json`.
- Unloads and deletes the OS background service (`~/Library/LaunchAgents/com.kb.harness.plist` or `~/.config/systemd/user/kb-harness.service`).
- Deletes `~/.config/kb-harness/` (and `$KB_HARNESS_CONFIG_DIR` if set).
- Deletes the KB repository folder (unless `--keep-repo` is passed).
