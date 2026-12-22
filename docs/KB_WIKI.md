# KB// Wiki — Application Guide

**KB// Wiki** (`core/site/`) is the standalone, searchable, human-readable static website built directly from the Markdown in `wiki/`, `skills/`, and `core/`.

It has **zero dependency on KB// Harness** — you can build it, browse it locally, or host `_site/` anywhere static files are served.

---

## CLI Reference (`core/site/kbsite.py`)

### Build the site

```bash
.venv/bin/python core/site/kbsite.py build
```

| Flag | Default | Description |
|---|---|---|
| `--out DIR` | `_site` | Output directory for the generated HTML, CSS, JS, assets, and search index. |
| `--clean` | off | Wipe the output directory before rebuilding from scratch (default is incremental). |

### Serve standalone locally

```bash
.venv/bin/python core/site/kbsite.py serve
```

| Flag | Default | Description |
|---|---|---|
| `--out DIR` | `_site` | Directory to serve (auto-builds if `_site/index.html` does not exist yet). |
| `--port N` | `8000` | Local port to bind on. |
| `--host ADDR` | `127.0.0.1` | Bind address (`0.0.0.0` if you explicitly want LAN access). |

> **Standalone vs. KB// Harness:** Running `kbsite.py serve` starts a standalone unauthenticated local HTTP server for direct browsing. When you start **KB// Wiki** from inside **KB// Harness** (**Settings → Background Jobs**), the Harness builds `_site/` and serves it directly at `/wiki-site/` behind your Harness login without opening an extra port.

---

## What Gets Built

`kbsite.py build` walks the repository and outputs a self-contained static site into `_site/`:

- **All public Markdown pages** across `wiki/`, `skills/`, and `core/conventions/`, with YAML frontmatter parsed into breadcrumbs, summaries, verification dates, and cross-links between skills and their paired wiki articles.
- **Full-text client-side search index** (`search-index.json`) — instant search across titles, headings, summaries, and body text with zero backend server required.
- **Syntax-highlighted code blocks** (via `Pygments`) and **Mermaid diagrams** (rendered client-side on demand).
- **Local assets & SVG figures** copied alongside each page (`assets/`).
- **Domain themes** (`core/site/static/css/themes/`):
  - Default `core` (cyan)
  - `engineering` (green)
  - `offensive_security` (red)
  - `defensive_security` (blue)

---

## Researching & Adding New Domains *(Works With Any Harness or Model)*

The three starter domains (`engineering`, `offensive_security`, `defensive_security`) are only a baseline. One of the biggest strengths of this Knowledgebase is that **it teaches any connected agent how to research and expand itself** — whether you use Claude Code, Gemini CLI, Antigravity, Pi, OpenCode, KB// Harness, or any other tool pointed at `AGENTS.md`.

### One-Prompt Domain Creation

Simply prompt your agent:

> **"Hey, add the domain of `<X>` to the KB."** *(e.g. Embedded Systems, Music Production, Reverse Engineering, Cloud FinOps, Game Dev)*

Because the repo ships with self-contained meta-skills under `core/skills/`, the agent automatically runs a structured, verifiable pipeline:

1. **Scope & Interview (`core/skills/add_domain/` + `core/skills/grill/`):** Clarifies your goals, subdomain breakdown, and preferred sources before writing anything.
2. **Primary-Source Research (`core/skills/research/`):** Gathers facts directly from primary documentation, RFCs, papers, or official specs — never from model memory — and stages working notes in `wiki/_drafts/`.
3. **Cited Wiki Articles (`core/skills/write_wiki/`):** Writes human-readable explanations in `wiki/<domain>/` with explicit citations, `sensitivity:` labels, and clear separation between verified facts and AI interpretation until you review them.
4. **Lean Paired Skills (`core/skills/write_skill/`):** Distills actionable procedures and checklists into `skills/<domain>/.../SKILL.md` (under the 6,000-char cap) linked bidirectionally to the wiki via frontmatter (`wiki:` / `skills:`).
5. **Router & Theme Wiring:** Wires the new domain into `skills/README.md`, `wiki/README.md`, and optionally creates a custom accent CSS file under `core/site/static/css/themes/<domain>.css` so both **KB// Wiki** and `kb-theme` pick it up automatically.
6. **Deterministic Verification:** Runs `cite_review.py`, `integrity_check.py`, and `skill_lint.py` before committing so every link, router, and citation is valid.

![Add Domain Demo — Embedded Systems](../assets/demo_add_domain.gif)

> *Demo is condensed & sped up for brevity; actual research and build times vary by model, depth, and compute.*

---

## Authoring New Articles & Diagrams

### Skills vs. Wiki
- Put **procedures, rules, and decision checklists** in `skills/<domain>/.../SKILL.md` (lean, under 6,000 chars).
- Put **explanations, background, and source-cited reference material** in `wiki/<domain>/.../*.md`.
- Link them bidirectionally via frontmatter (`wiki:` in skills, `skills:` in wiki articles).

### Diagrams & Vector Figures
- For standard flowcharts, sequence diagrams, and state machines, use fenced ` ```mermaid ` blocks.
- For custom architecture diagrams, network topologies, or precision vector figures, use **`core/skills/svg_diagrams/`**:
  - `svgkit.py` generates accessible, theme-consistent SVGs (`<title>`, `<desc>`, `filterUnits="userSpaceOnUse"`, zero scripts).
  - `layout_check.py` checks for label/stroke collisions and clipping.
  - `svgkit.check(svg_path, tmp_dir)` renders a PNG preview cross-platform (`rsvg-convert`, `resvg`, `cairosvg`, or macOS `qlmanage`).
- To trace a raster logo or diagram into clean SVG paths, use **`core/skills/trace_image/`**.

### Quality Checks Before Committing

```bash
# Check every internal link, router entry, frontmatter path, SVG safety, and script reference
.venv/bin/python core/skills/integrity/integrity_check.py

# Fast check (skip full static site build)
.venv/bin/python core/skills/integrity/integrity_check.py --quick

# Check skill length & style caps
.venv/bin/python core/skills/integrity/skill_lint.py
```

---

## Static Hosting

Because `_site/` is 100% static HTML, CSS, JS, and JSON:
- Open `_site/index.html` locally via `kbsite.py serve`.
- Deploy `_site/` to any static host (Nginx, Caddy, Cloudflare Pages, GitHub Pages, S3) if you want a private or public web reader.
- Keep `core/state.md`, `core/tasks.md`, and any `private`/`personal` drafts excluded — `kbsite.py` and `share.py` respect sensitivity frontmatter.
