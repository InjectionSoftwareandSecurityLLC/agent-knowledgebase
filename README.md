<div align="center">

![KB// Agent Knowledgebase](assets/banner.svg)

<br/>

[![License: MIT](https://img.shields.io/badge/LICENSE-MIT-00e5ff?style=for-the-badge&logo=open-source-initiative&logoColor=060911)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/PYTHON-3.10%2B-38bdf8?style=for-the-badge&logo=python&logoColor=060911)](#kb-quickstart)
[![Docker Multi-Arch](https://img.shields.io/badge/DOCKER-ARM64%20%C2%B7%20x86__64-0ea5e9?style=for-the-badge&logo=docker&logoColor=ffffff)](#kb-harness)
[![Local-First](https://img.shields.io/badge/LOCAL--FIRST-ZERO%20TELEMETRY-38f28e?style=for-the-badge&logo=shield&logoColor=060911)](#security-model)
[![Multi-CLI](https://img.shields.io/badge/CLI-CLAUDE%20%C2%B7%20GEMINI%20%C2%B7%20AGY%20%C2%B7%20PI%20%C2%B7%20OPENCODE-00e5ff?style=for-the-badge&logo=gnubash&logoColor=060911)](#kb-quickstart)

<br/>

<!-- Quick-Nav CTA Buttons (all wired to explicit anchors below) -->
<a href="#domains"><img src="https://img.shields.io/badge/1._THE_KB-268_SKILLS_%C2%B7_355_WIKI-00e5ff?style=for-the-badge&labelColor=0d1322" alt="Explore the KB"/></a>
&nbsp;
<a href="#kb-wiki"><img src="https://img.shields.io/badge/2._KB%2F%2F_WIKI-HUMAN_READER-38f28e?style=for-the-badge&labelColor=0d1322" alt="KB// Wiki"/></a>
&nbsp;
<a href="#kb-harness"><img src="https://img.shields.io/badge/3._KB%2F%2F_HARNESS-OPTIONAL_APP-38bdf8?style=for-the-badge&labelColor=0d1322" alt="KB// Harness"/></a>
&nbsp;
<a href="#demos"><img src="https://img.shields.io/badge/DEMOS-LIVE_CAPTURES-ff4060?style=for-the-badge&labelColor=0d1322" alt="Demos"/></a>
&nbsp;
<a href="#documentation"><img src="https://img.shields.io/badge/DOCS-GUIDES_%26_ARCH-e2eaf6?style=for-the-badge&labelColor=0d1322" alt="Documentation"/></a>
&nbsp;
<a href="#uninstall"><img src="https://img.shields.io/badge/UNINSTALL-CLEAN_REMOVAL-8496b2?style=for-the-badge&labelColor=0d1322" alt="Uninstall"/></a>

</div>

---

<!-- MAINTAINER_INTRO_START (keep static — maintainer-written text; do not rewrite) -->
## ✍️ A Human Wrote This Part (ACTUALLY READ THIS FIRST!)

This is an implementation of the Wiki pattern with a smidge of the Knowledgebase pattern sprinkled in. Don't know what those are?
- [Read about the Wiki pattern](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
- [Read about the KB pattern](https://aws.plainenglish.io/implementing-rag-with-amazon-bedrock-knowledge-bases-agents-guardrails-pricing-explained-4c7b7c8ea9a2)

TLDR; The Wiki pattern is a way to hierarchically deep-link high-level skills that point back to local sourced datasets with more detailed information (the wiki). This gives agents more context and drives direction, thus making them more useful and less wasteful. The KB pattern is usually for RAG systems and is usually some sort of agentic endpoint in a RAG system that just has a structured data store of knowledge that it is good at searching through. In this system other agents in the RAG deployment would query this service for information rather than generating their own.

This Agent Knowledgebase is a mix of these two patterns. It was built as a custom implementation of the Wiki pattern, but evolved into a fully featured harness set that was influenced by projects like [pi](https://github.com/earendil-works/pi) ([pi-durable](https://github.com/earendil-works/pi/tree/main/packages/durable)), [hermes-agent](https://github.com/NousResearch/hermes-agent), [9-router](https://github.com/decolua/9router), and [flue](https://github.com/withastro/flue). Using the design principles from these projects one gains even further efficiencies in their workflow. As such the harness included is utilizing local databases, task specific tooling (durable workflows), and self-learning and iteration processes not to just keep token costs down, but to work smarter and faster. The idea is to automate repetition and build processes at every step (if it's not doing so already). The result is that building things/doing things becomes way smarter, faster, and more efficient since it's not wasting context building a tool, workflow, or idea just to support whatever new venture you're one shotting unless that process doesn't exist (and once it does then that becomes a permanent efficiency gain going forward).

### Important things to note:
1. This whole things basically built itself *(no seriously I baselined the KB and taught it how to research and once the data I wanted was present, it knew how to build things my way so it was fairly successful)*.
2. **THIS WHOLE THING BUILT ITSELF** 
    - I am a very credible and experienced software engineer and even specialize in writing custom malware for all kinds of architectures ***(learn more about me professionally on my portfolio [site](https://injection.sh))***. The models I used had my baseline approved skills/processes, ***but this is 100% a vibe coded resource/wiki/app***. It's meant to be driven by agents, and even drive itself. What I'm shipping is a stable baseline, but by the time this is open source my personal version will have changed significantly in many ways. The point isn't to maintain a product - it's to give away a starter kit so you can build your own shit. So if something breaks, ask your agent to fix it - prompt stupider and ***lean into the AI yo***.
3. There's a lot of integrations - use what you want, but know that the less you give it, the less useful it is.
4. Caveat to #3 - I'm a security nerd, so the system is fully capable of running EVERYTHING locally ***(including the voice assistant)***. So if you have access to local DeepSeek v4.1 *(or equivalent)* MoE, Flash, or better you'll find it to be competitive to frontier models for tasks like coding and security work ***(especially offensive security work - point this stock KB at an abliterated model and prompt "Hack this <ip/host>" and it will do a pretty damn good job)***.

**Personal Note (my opinion):**

AI just sucks. It does. No matter how good it gets technically speaking, it's just annoying. It's here now though - so make it work for you. Make it cut out all the crap you don't want to do in a repeatable, dependable way you can trust.

This project was designed with Hackers and Software Engineers in mind so it includes my base set of skills/wiki articles for Offensive Security, Defensive Security, and Engineering. These are skills I actually use and trust and if you elect to use the harness you'll be using a workflow I use and trust. And the reason I trust it is it's based on validated knowledge that was human reviewed (by me, so if you don't trust me go read it yourself!).

(Relevant as of 2026) - I built this partially to see how much damage I could do as a hacker with the right set up, at the lowest cost. Local models are expensive to run due to prohibitively expensive hardware costs, and qwen models can barely run an Nmap scan correctly sometimes. So what was the cheapest way to build a mini-cyber nuke? Turns out if you pay $20 for Claude Pro, $20 for Gemini Pro and hook it up to my harness - you get that for $40 a month. Using cloud colab GPUs to run Abliterated MoE models works great, granted it's no multi clustered agentic abomination of swarming 1mil+ context agents, but it does work and will help researchers, individual testers, and those learning about AI attacks/defense ***(especially college students check out Google's free plans for you all - not a sponsor just trying to make this shit accessible)***.

Oh yeah, and you basically get Jarvis included for free just set it up, it's fun and actually works really well. Or use your own harness idc this thing is meant to make my life easier. I figured if it helps me it might help others.

### Point is:
**THIS IS AI SLOP - IT'S REALLY COOL AI SLOP - IT'S REALLY USEFUL - SOFTWARE COMES AS IS - FIX BUGS YOURSELF IDC - SOFTWARE MIGHT SELF LEARN AND IMPROVE - USE AT YOUR OWN RISK BUT IT'S KINDA DOPE - THE DAY LOCAL MODELS BECOME MORE ACCESSIBLE THIS WILL CONTINUE TO BE MORE USEFUL (ESPECIALLY AS YOU BUILD IT UP)**

-- 3ndG4me
<!-- MAINTAINER_INTRO_END -->

---

## ⚡ Why This Exists

Every new AI chat starts from zero. You re-explain how you write code, how you scope an engagement, how you structure a YARA rule, or how you run a blue-team triage — and the model re-researches the same basics every time.

This repository separates the two halves cleanly:

<table>
<tr>
<td width="33%" valign="top">

### 📋 `skills/` — *The Order*
Short, imperative checklists: **how to do the job**, rules, gates, and decisions. Loaded on demand by following one router link at a time instead of stuffing megabytes into context.

</td>
<td width="33%" valign="top">

### 📚 `wiki/` — *The Menu*
Readable, **source-cited explanations**: what is true, how it works, and why. Written for humans first and paired directly with the matching skills.

</td>
<td width="33%" valign="top">

### ⚙️ `core/` — *The Engine*
Conventions, sensitivity labels, integrity/lint gates, cross-platform PDF/image/SVG tools, **KB// Wiki** (`core/site/`), and the optional **KB// Harness** (`core/harness/`).

</td>
</tr>
</table>

> [!TIP]
> **How the three pieces fit together:**
> 1. **The Knowledgebase (`skills/`, `wiki/`, `core/`)** is the main product — plain Markdown that works with *any* LLM or coding agent via [`AGENTS.md`](AGENTS.md) with zero lock-in.
> 2. **KB// Wiki (`core/site/`)** is the main human-facing component — a standalone, searchable, human-readable wiki built directly from the Markdown.
> 3. **KB// Harness (`core/harness/`)** is an optional human web app to drive and manage it all (multi-CLI chats, routing combos, voice, authenticated wiki viewer) if you want one.

*If AI tools disappeared tomorrow, this would still be a clean, grep-able, source-cited technical reference.*

---

## 🧬 Architecture at a Glance

```mermaid
flowchart TB
    KB["<b>1. PLAIN-MARKDOWN KNOWLEDGEBASE</b><br/>AGENTS.md · core/conventions/ · core/skills/ · skills/ · wiki/<br/><i>engineering · offensive_security · defensive_security</i>"]

    CLI["<b>Any CLI / IDE Agent</b><br/>Claude Code · Gemini CLI<br/>Antigravity · Pi · OpenCode<br/><i>(Zero lock-in — works standalone)</i>"]

    SITE["<b>2. KB// Wiki</b><br/><code>core/site/</code><br/>Searchable human-readable wiki<br/><i>(Standalone — no harness required)</i>"]

    HARNESS["<b>3. KB// Harness (Optional)</b><br/><code>core/harness/</code><br/>Multi-CLI web UI &amp; orchestrator<br/>• Routing combos &amp; cost tracking<br/>• Parallel chat file claims<br/>• Authenticated /wiki-site/ viewer<br/>• Optional: Voice / LiveKit / Cloning<br/>• Optional: Colab GPU / Local LLMs"]

    KB -- "Point any LLM at AGENTS.md" --> CLI
    KB -- "Main human component" --> SITE
    KB -- "Optional management app" --> HARNESS
```

---

<a id="demos"></a>

## 🎬 See It in Action

> [!NOTE]
> All demos below are **condensed & sped up** from real workflows so you can see the end-to-end flow quickly. Actual execution times vary depending on your model and compute.

Recorded directly inside **KB// Harness** — watch the UI automatically recolor per task domain (`kb-theme`), stream work logs, filter noisy output, and run post-write integrity gates:

### 🔴 Offensive Security — `Hack 10.10.11.42` (`DeepSeek-V4-Flash Abliterated`)
> Single prompt `Hack 10.10.11.42` → UI flips live from **Core Cyan** to **Offensive Red** (`kb-theme offensive_security`), runs KB recon/privesc skills (`nmap` → Flask SSTI foothold → `sudo -l` → `sudo /usr/bin/vi` root shell), and finishes at `$0.00` metered cost on Colab A100.

![Offensive Security Demo — Hack 10.10.11.42](assets/demo_offsec.gif)

### 🔵 Defensive Security — Incident Triage, Containment & Sigma Rule
> Flips live to **Defensive Blue** (`kb-theme defensive_security`), investigates an outbound C2 beacon on `prod-api-02`, traces the initial Flask SSTI entry vector, blocks egress & suspends the malicious process (`kill -STOP`) to preserve memory, and writes a validated Sigma detection rule.

![Defensive Security Demo — IR Triage and Sigma Rule](assets/demo_defsec.gif)

### 🟢 Engineering — Building & Shipping [Sigilwright](https://3ndg4me.github.io/sigilwright/)
> Flips live to **Engineering Green** (`kb-theme engineering`), builds the vanilla ES-module + Three.js engine (`js/engine/trace_rose.js`, `js/app/view3d.js`, `node --test`, `tools/release.mjs`), compacts verbose logs via `tool_filter.py`, and walks through the live finished app (live `HERMES` Rose Cross sigil drawing, isolated Sigil view, interactive 3D orbit, and Hebrew Rose).

![Engineering Demo — Building Sigilwright](assets/demo_sigilwright.gif)

### 📚 Knowledgebase Research — Add Any New Domain in One Prompt
> Adding a brand-new domain to your Knowledgebase & **KB// Wiki** is as easy as prompting **`"Hey, add the domain of <X> to the KB"`** — works in **any** harness or model hooked up to the KB (`add_domain` → `research` → `write_wiki` → `write_skill` → `cite_review` → `integrity_check`).

![Add Domain Demo — Embedded Systems](assets/demo_add_domain.gif)

### 🔷 General Workflow — Live Process Tree, Split Panes, Voice Assistant & Settings
> Tour of `Chat | Command` live subagent & process-tree inspection (with 1-click turn stop), `Chat | Files` split workspace, `Voice | Chat` (local/cloud Jarvis HUD), and Settings (`Appearance`, `Models & Routing`, `Services & GPU`).

![General Workflow Demo — Process Tree, Split Panes, Voice, and Settings](assets/demo_workflow.gif)

---

<a id="domains"></a>

## 🧠 1. Explore the Knowledgebase

| Domain | Scope | Included |
|---|---|---|
| 🟢 **[`engineering`](skills/engineering/SKILL.md)** | Full-stack software engineering: Go, Python, C, TypeScript, shell, architecture, backends, databases, web & desktop apps, AI/LLM engineering, infrastructure, build & release, secure coding, debugging, testing, and code review. | **116 skills** · **196 wiki articles** |
| 🔴 **[`offensive_security`](skills/offensive_security/SKILL.md)** | Red-team operations: methodology & scoping, physical & social engineering, recon, initial access, exploitation, credentials, C2 & infrastructure, post-exploitation, offensive tooling development, labs/ranges, and reporting. | **65 skills** · **99 wiki articles** |
| 🔵 **[`defensive_security`](skills/defensive_security/SKILL.md)** | Blue team & DevSecOps: CI/CD and supply-chain security, tool selection, host/container/Kubernetes/cloud hardening, IAM & Active Directory, network/WAF/DNS/email defense, data protection, SIEM & threat hunting, DFIR, vulnerability management, threat intel, AI defense, and compliance. | **61 skills** · **60 wiki articles** |
| 🟣 **[`core/skills/`](core/SKILL.md)** | Meta-skills & deterministic tooling: `install.py` (installer & clean uninstaller), `grill`, `delegate`, `efficiency`, `read_pdf`, `trace_image`, `svg_diagrams`, `integrity_check.py`, `skill_lint.py`, `kb_health.py`, `cite_review.py`, `code_check.py`, and `share.py`. | **26 core skills** |

> [!TIP]
> **Make it yours — add any domain in one prompt:** The three domains above are just a starter baseline. Because `core/skills/` teaches any connected agent how to interview you (`grill`), research primary sources (`research`), write cited wiki pages (`write_wiki`), distill lean checklists (`write_skill`), and verify links & citations (`cite_review` + `integrity_check`), adding a brand-new domain (music production, embedded hardware, finance, DevOps, game dev, whatever you do) is as simple as prompting **`"Hey, add the domain of <X> to the KB"`** — regardless of which CLI, IDE, or model you use. See [`docs/KB_WIKI.md`](docs/KB_WIKI.md#researching--adding-new-domains-works-with-any-harness-or-model) for the full pipeline.

<a id="kb-quickstart"></a>

### Using the KB directly with any agent CLI *(no web app required)*

```bash
# 1. Clone the repository
git clone <repo-url> agent-knowledgebase
cd agent-knowledgebase

# 2. Wire Claude Code / Antigravity / Gemini CLI / Pi + create .venv (Linux & macOS, Python 3.10+)
python3 core/skills/setup/install.py --venv

# Optional extras during install:
#   --with-pdf     Cross-platform PDF rendering & image tracing (pypdf, pypdfium2, Pillow)
#   --with-voice   Optional LiveKit / Whisper / ElevenLabs voice integration
```

After installing, open **Claude Code**, **Gemini CLI**, **Antigravity**, or **Pi** — your domain routers are linked automatically. For any other AI tool (Cursor, Windsurf, Codex, local LLMs, etc.), simply point it at [`AGENTS.md`](AGENTS.md).

> [!NOTE]
> On macOS, `install.py --venv` automatically locates Python 3.10+ even if `/usr/bin/python3` is Apple's Python 3.9. Native Windows without Docker/WSL2 is not officially supported — use Docker below or WSL2.

---

<a id="kb-wiki"></a>

## 📚 2. KB// Wiki *(Standalone Human-Readable Wiki)*

**KB// Wiki** (`core/site/`) compiles the entire `wiki/` and `skills/` tree into a fast, searchable, human-readable static website. It runs **completely standalone** with zero dependency on KB// Harness:

```bash
# Build _site/ from Markdown
.venv/bin/python core/site/kbsite.py build

# Serve locally on http://localhost:8000 (add --port N to change port)
.venv/bin/python core/site/kbsite.py serve
```

You can also open `_site/index.html` directly or host `_site/` with any static file server. *(If you use KB// Harness below, you can also toggle KB// Wiki directly inside the Harness at `/wiki-site/` behind your Harness login instead of running a separate port.)*

👉 **Full guide:** [`docs/KB_WIKI.md`](docs/KB_WIKI.md) — CLI flags, search, themes, Mermaid & SVG diagrams, authoring, and static hosting.

---

<a id="kb-harness"></a>

## 🎙️ 3. KB// Harness *(Optional Web App to Drive & Manage It All)*

If you want a self-hosted web UI to run multiple coding CLIs side by side, track costs & quotas, manage parallel chats safely, browse KB// Wiki behind auth at `/wiki-site/`, or talk to your agent by voice, launch **KB// Harness**.

### 🐳 Option A: Docker *(Recommended for Windows, or zero-install on macOS / Linux — ARM64 & x86_64)*

Docker is the **officially supported way to run KB// Harness on Windows** (and works identically on Apple Silicon, ARM64 Linux, and x86_64). The image includes Python 3.12, Node.js/npm, git, curl, and audio/OpenMP libraries so one-click agent CLI and local voice installs work out of the box:

```bash
git clone <repo-url> agent-knowledgebase
cd agent-knowledgebase
python3 core/skills/setup/install.py --docker --build
```

`install.py --docker` automatically detects your host LAN IP and passes `KB_LIVEKIT_NODE_IP` to Docker Compose so local auth-free LiveKit voice works in **Firefox, Chrome, Safari, and Edge** with zero manual config. *(Prefer manual Compose? Run `docker compose up -d --build`; Chrome/Edge/Safari work directly, and Firefox users can set their Host LAN IP right in the Voice tab if needed.)*

Then open **[http://127.0.0.1:8787](http://127.0.0.1:8787)** to run the guided Setup Wizard.

### 🖥️ Option B: Native Linux or macOS

After running `python3 core/skills/setup/install.py --venv` above:

```bash
.venv/bin/python -m core.harness.server setup
```

The guided 5-step browser wizard at `http://127.0.0.1:8787` *(with Back and Skip on every optional step)* walks through:
1. **Password** — or one-click **Import KB Backup (`.tar.gz`)** if migrating from another machine.
2. **Offline TOTP 2FA** — scannable QR code *(skippable)*.
3. **Agent CLIs & Identity** — detected & one-click installable adapters (`opencode`, `claude`, `gemini`, `pi`, `agy`), inline per-provider API-key sign-in, plus your KB identity (`core/identity.md`), default workspace (`core/state.md`), and assistant name.
4. **Tailscale & Host Service** *(skippable)* — private HTTPS and background startup.
5. **Voice & Cloud Keys** *(skippable)* — one-click local LiveKit/Whisper + local zero-shot voice cloning install and optional Gemini/ElevenLabs/LiveKit Cloud API keys.

<details>
<summary><b>⚙️ Where to configure optional Harness features later (click to expand)</b></summary>

All optional integrations can be skipped during initial setup and enabled anytime from the UI:
- **KB// Wiki (authenticated)** → **Settings → Background Jobs** (Start, Rebuild, Stop — served behind Harness auth at `/wiki-site/`).
- **Agent CLIs, OAuth & API Keys** → **Settings → Agents** (one-click Install, provider-scoped API keys saved mode `0600`, or **Open Terminal to Sign In** for OAuth CLIs like `pi` / GitHub Copilot, `claude login`, `gemini`, `opencode auth login`).
- **Voice / LiveKit / Wake Word** → **Voice** tab (one-click **Install Voice Components**, editable check-in greetings, in-UI Gemini/LiveKit/ElevenLabs API keys, and local zero-shot voice cloning on Apple Silicon MLX or Linux/Windows PyTorch).
- **Colab GPU / Local LLMs** → **Settings → Colab GPU** (optional remote/local OpenAI-compatible models).
- **Full KB Export / Migration** → **Settings → Backup & Migration** (download a portable `.tar.gz` of auth, sessions DB, wiki, skills, and keys to import onto any new install).

</details>

👉 **Full guide:** [`docs/KB_HARNESS.md`](docs/KB_HARNESS.md) — adapters, routing combos, parallel file claims, Voice/LiveKit/local cloning, Colab GPU, Tailscale Serve HTTPS, backups, and plugins.

---

<a id="documentation"></a>

## 📖 Documentation

| Guide | What it covers |
|---|---|
| **[Quickstart Guide](docs/QUICKSTART.md)** | Step-by-step setup for the KB, standalone KB// Wiki, optional KB// Harness (Docker & native), and clean uninstall. |
| **[KB// Wiki Guide](docs/KB_WIKI.md)** | Full application docs for `core/site/kbsite.py`: CLI flags, full-text search, themes, diagrams, authoring, and static hosting. |
| **[KB// Harness Guide](docs/KB_HARNESS.md)** | Full application docs for `core/harness/`: Setup Wizard, CLI adapters, combos/quotas, parallel claims, `/wiki-site/`, Voice/LiveKit/cloning, Colab GPU, Tailscale, and backups. |
| **[Architecture](docs/ARCHITECTURE.md)** | System design across the 3 layers: follow-links discovery, sensitivity & `share.py` export pipeline, quality gates, static site builder, and Harness control plane. |
| **[Contributing](CONTRIBUTING.md)** | Ground rules, skill/wiki conventions, citation standards, and local verification suite. |
| **[Security Policy](SECURITY.md)** | Threat model, Tailscale-only remote access stance, and vulnerability reporting. |

---

<a id="security-model"></a>

## 🛡️ Security & Threat Model (Read This Honestly)

> [!IMPORTANT]
> **Tailscale-only remote access.** KB// Harness binds to `127.0.0.1` only. For multi-device / phone access, **Tailscale Serve** (private tailnet HTTPS — never Tailscale Funnel) is the **only** supported remote access setup. We intentionally do not ship a public-internet hosting wizard; exposing this behind a reverse proxy is strictly on you.

- **Agents execute commands on your host:** KB// Harness drives real coding CLIs (`claude`, `gemini`, `pi`, `opencode`, `agy`) that can read files and run shell commands. See [`SECURITY.md`](SECURITY.md) for vulnerability reporting.

---

<a id="uninstall"></a>

## 🗑️ Uninstall

Want a completely clean removal? `install.py --uninstall` reverses every edit made to other harnesses **without breaking their own configs, skills, or notes**, removes `~/.config/kb-harness/` and any OS background service (`launchd` / `systemd`), and deletes the KB repo:

```bash
# 1. Preview everything that will be modified or deleted (touches nothing)
python3 core/skills/setup/install.py --uninstall --dry-run

# 2. Run the interactive uninstall (prompts for confirmation)
python3 core/skills/setup/install.py --uninstall

# Optional: remove harness links & dotfiles, but keep the repository folder
python3 core/skills/setup/install.py --uninstall --keep-repo
```

---

<details>
<summary><b>🧪 Verification & Contributing (click to expand)</b></summary>

Before opening a PR, run the repo checks:

```bash
.venv/bin/python core/skills/integrity/integrity_check.py --quick
.venv/bin/python core/skills/integrity/skill_lint.py
.venv/bin/python -m unittest core/harness/guard_and_journal_tests.py core/harness/efficiency_and_recall_tests.py core/harness/routing_and_costs_tests.py core/harness/colab_gpu_tests.py core/harness/wiki_server_tests.py core/harness/commit_own_tests.py
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for skill/wiki conventions and citation standards.

</details>

---

<div align="center">

**MIT License** — Copyright © 2026 `3ndG4me` · See [`LICENSE`](LICENSE)

</div>
