# Architecture

This repository is structured as three cleanly decoupled layers so the knowledgebase remains useful with **any** AI tool — or with no AI at all.

```mermaid
flowchart TB
    subgraph CORE["Layer 1 — Plain-Markdown Knowledgebase (Source of Truth)"]
        A["AGENTS.md<br/>Global agent rules"]
        B["skills/&lt;domain&gt;/SKILL.md<br/>Lean imperative checklists"]
        C["wiki/&lt;domain&gt;/*.md<br/>Source-cited explanations"]
        D["core/conventions/ &amp; core/skills/<br/>Rules, installer, lint, integrity, share"]
    end

    subgraph WIKI["Layer 2 — KB// Wiki (Standalone Human Reader)"]
        W1["core/site/kbsite.py<br/>Static HTML + Search Index + Themes"]
        W2["_site/<br/>Self-contained static output"]
        W1 --> W2
    end

    subgraph HARNESS["Layer 3 — KB// Harness (Optional Multi-CLI Web App)"]
        H1["core/harness/server.py<br/>FastAPI control plane + Auth/CSRF/TOTP"]
        H2["core/harness/adapters/<br/>claude · gemini · agy · pi · opencode"]
        H3["core/harness/wiki_server.py<br/>Authenticated /wiki-site/ serving"]
        H4["core/harness/claims.py &amp; tool_guard.py<br/>Parallel file claims + kb-tool guard"]
        H5["Optional Integrations<br/>Voice/LiveKit · Colab GPU · Plugins"]
        H1 --> H2
        H1 --> H3
        H1 --> H4
        H1 --> H5
    end

    CORE --> WIKI
    CORE --> HARNESS
    W2 -. "Served at /wiki-site/ behind auth" .-> H3
```

---

## Layer 1: Plain-Markdown Knowledgebase

### Follow-Links Discovery (Zero Context Bloat)
Instead of loading hundreds of files into every prompt, agents follow a strict 4-hop tree:
1. [`AGENTS.md`](../AGENTS.md) points to [`skills/README.md`](../skills/README.md).
2. `skills/README.md` routes to one domain router (`skills/<domain>/SKILL.md`).
3. The domain router points to a subdomain `README.md`, then to a single `SKILL.md`.
4. If depth is needed, the skill's `wiki:` YAML frontmatter lists only the relevant wiki articles.

### Skills vs. Wiki Separation
- **`skills/`** holds lean, imperative procedures, rules, and decisions (soft cap: 6,000 chars, enforced by `core/skills/integrity/skill_lint.py`).
- **`wiki/`** holds readable, source-cited explanations written for humans first.

### Sensitivity & Export Pipeline (`core/skills/share/share.py`)
Every Markdown file carries a `sensitivity:` label (`public`, `attributed`, `personal`, or `private`). `share.py` enforces those boundaries when exporting subsets or open-source releases:
- Drops undeclared private/personal/attributed files.
- Prunes frontmatter paths and rewrites dangling body links to excluded files.
- Runs a full-source secret & credential scanner (`--strict-leaks`) across all exported code, configs, and Markdown.

### Deterministic Quality Gates (`core/skills/integrity/`)
- **`integrity_check.py`** — validates every internal Markdown link, router entry, frontmatter path, SVG safety (no `<script>` or remote hrefs), and script reference.
- **`skill_lint.py`** — enforces skill size caps and router description token budgets.
- **`kb_health.py`** — combines token-budget audit, `integrity_check.py`, `install.py --check`, `skill_lint.py`, freshness/backlog checks, and `share.py --dry-run` into a single zero-token health report.

---

## Layer 2: KB// Wiki (`core/site/`)

- `kbsite.py` compiles Markdown (via `markdown-it-py`, `mdit-py-plugins`, `Pygments`, and `PyYAML`) into `_site/`.
- Generates a client-side `search-index.json` for instant search without a backend.
- Applies domain-specific CSS themes (`core/site/static/css/themes/`) and copies page-local `assets/` (including SVGs built with `core/skills/svg_diagrams/`).
- Runs completely standalone via `kbsite.py serve`, or gets built and served behind Harness auth at `/wiki-site/`.

---

## Layer 3: KB// Harness (`core/harness/`)

> For the full internal component map and end-to-end turn lifecycle diagrams, see **[`KB_HARNESS.md` — Architecture Overview](KB_HARNESS.md#architecture-overview)**.

- **Control Plane (`server.py`):** FastAPI + Uvicorn server bound to `127.0.0.1:8787`, with scrypt auth, `HttpOnly` session cookies, CSRF tokens, and optional TOTP 2FA.
- **State Storage (`config.py`, `store.py`):** Persistent configuration (`config.json`), SQLite session/message history (`harness.db`), provider keys (`provider_keys.json`), and quota state live in `~/.config/kb-harness/` (or `$KB_HARNESS_CONFIG_DIR`, `/data` in Docker).
- **Adapter Layer (`adapters/`):** Unified streaming interface (`BaseAdapter`) wrapping `claude`, `gemini`, `agy`, `pi`, and `opencode` with live model discovery, cost accounting, and interactive OAuth terminal sign-in.
- **Concurrency & Safety (`claims.py`, `concurrency.py`, `tool_guard.py`):** Per-file advisory claims across parallel chats, `kb-tool` redirect hooks, git push guardrails, and post-write integrity gates.
- **Extensibility (`models.json`, `themes.py`, `plugins.py`):** Data-driven model/quota/pricing registry with user overrides, dynamic CSS themes, configurable `PersonaConfig` (`persona.py`), and a `HarnessPlugin` loader.
- **Cross-Platform Packaging (`pyproject.toml`, `install.py`, `Dockerfile`):** Unified installer & uninstaller for macOS/Linux, plus multi-arch (`arm64`/`amd64`) Docker image for Windows/macOS/Linux.
