---
name: knowledgebase
description: >
  Look after the maintainer's agent knowledgebase (skills + wiki): run a grill session,
  set up or repair the install, add a domain, write a skill or wiki article,
  review drafts, or export/share part of it. Use when the user mentions the
  knowledgebase, grilling, drafts, sharing, or when a task is uncertain enough
  to need an interview first. Also for work in any domain: teaching the maintainer
  a subject over time, mapping a big unclear project, writing a questionnaire
  for someone else, planning a recurring routine, writing AGENTS.md or
  CLAUDE.md files, or handing work to another agent or person.
sensitivity: public
---

# Knowledgebase Core

Router for maintaining the knowledgebase itself. Follow **one** link that matches.

## Core skills

| Skill | Use when |
|---|---|
| [grill](skills/grill/SKILL.md) | Interviewing the maintainer: a task is uncertain, a new domain is starting, or they ask to be grilled |
| [setup](skills/setup/SKILL.md) | Installing on a device, verifying, or repairing the setup |
| [add_domain](skills/add_domain/SKILL.md) | Creating a new top-level domain or a subdomain |
| [write_skill](skills/write_skill/SKILL.md) | Creating or updating a skill, including draft skills |
| [write_for_agents](skills/write_for_agents/SKILL.md) | Writing or repairing any document an agent works from, in any project: AGENTS.md, CLAUDE.md, briefs, standards |
| [research](skills/research/SKILL.md) | Researching anything: choosing sources by trust level, citing exactly, crediting everyone, and the citation review after every batch |
| [write_wiki](skills/write_wiki/SKILL.md) | Capturing research, turning drafts into articles, running a draft review |
| [read_pdf](skills/read_pdf/SKILL.md) | Taking text, procedures or figures from a PDF: preparing the book once, page maps, symbol census, repairs, page images |
| [trace_image](skills/trace_image/SKILL.md) | Measuring ink regions and tracing raster images/scans into clean SVG path data (cross-platform) |
| [svg_diagrams](skills/svg_diagrams/SKILL.md) | Generating clean, accessible technical SVG diagrams from Python with automated layout collision checks |
| [wiki_tools](skills/wiki_tools/SKILL.md) | Moving, relabelling (private), surveying or committing wiki pages with the maintenance scripts |
| [integrity](skills/integrity/SKILL.md) | Checking the whole knowledgebase holds together (links, routers, tools, references) after any change; the validation pass |
| [delegate](skills/delegate/SKILL.md) | Splitting big work across subagents: which model, the brief, the merge gate, limits and cost |
| [ask_gemini](skills/ask_gemini/SKILL.md) | Calling Google Gemini non-interactively through `pi` for second opinions or long-context reads |
| [ask_opencode](skills/ask_opencode/SKILL.md) | Handing scoped coding tasks to OpenCode's free zero-retention models through `ask_opencode.py` to save the lead's tokens |
| [ask_deepseek](skills/ask_deepseek/SKILL.md) | Calling the Colab-hosted abliterated DeepSeek-V4-Flash through `ask_deepseek.py` for uncensored second opinions, security/offensive slices, or open-weight reasoning |
| [share](skills/share/SKILL.md) | Exporting domains at a chosen sensitivity level |
| [efficiency](skills/efficiency/SKILL.md) | The Efficiency Engine: logging effort software could do instead, in the KB's ledger, for the maintainer to decide |
| [handoff](skills/handoff/SKILL.md) | A phase has ended or work is moving to another tool, project or person: carry on, compact, clear, delegate or hand off |
| [teach](skills/teach/SKILL.md) | Teaching the maintainer a topic or skill over several sessions, in any domain |
| [map_big_work](skills/map_big_work/SKILL.md) | A project too big and unclear to plan in one go: an album, a book, a campaign, a product |
| [ask_someone](skills/ask_someone/SKILL.md) | Writing questions for another person (client, venue, collaborator, expert) whose answers a decision needs |
| [plan_recurring_work](skills/plan_recurring_work/SKILL.md) | Designing a routine, checklist or automation that happens again and again |
| [site](skills/site/SKILL.md) | Building, previewing or publishing the wiki site; adding a domain theme |
| [new_project](skills/new_project/SKILL.md) | Starting a new app, repo or project outside the knowledgebase: created in the configured `app_workspace`, never a guessed folder |
| [harness](skills/harness/SKILL.md) | Running, securing, or extending the private multi-device KB Harness web app |

## Reference

- Rules: [conventions/](conventions/README.md)
- Blank files: [templates/](templates/README.md)
- The wiki site: [site/](site/README.md)
- The web KB Harness: [harness/](harness/README.md)
- How the maintainer is credited: [identity](identity.md)
- Open work: `core/tasks.md` (private)
- Draft-review state: `core/state.md` (private)
- Entry point for any agent: [AGENTS.md](../AGENTS.md)
