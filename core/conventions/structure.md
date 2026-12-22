---
sensitivity: public
---

# Structure

## Layout

```
agent_knowledgebase/
  README.md            for people: what this is and how to use it
  AGENTS.md            for any agent: entry point and rules
  CLAUDE.md            imports AGENTS.md for Claude Code
  core/                the system itself
    SKILL.md           core router
    state.md           draft-review state (private, created by setup)
    tasks.md           the open task list (private, created by setup)
    identity.md        how the maintainer is named and titled in credits (attributed)
    conventions/       these rules
    templates/         blank files to copy
    skills/            grill, setup, add_domain, write_skill, write_wiki, share, site, harness
    site/              the wiki site generator (kbsite.py), its theme and docs
    harness/           the private multi-device web KB Harness (server.py, adapters, UI)
  skills/
    README.md          index of domains
    _drafts/           unfinished skills (never listed in routers)
    <domain>/
      SKILL.md         domain router
      <subdomain>/
        README.md      subdomain index
        <skill>/SKILL.md
  wiki/
    README.md          index of domains
    _drafts/           research notes waiting to become articles
    <domain>/
      README.md        domain index
      <subdomain>/
        README.md      subdomain index
        <article>.md
        assets/        images and samples used by articles in this folder
  grill_sessions/      private interview notes
  learning/            private study records, made when the teach skill is first used
```

## Indexes and routers

- **Every folder has an index** that lists each item it contains, with a direct link and one line saying what it's for.
- **A skill domain's index is a `SKILL.md` router.** The `description` in its header is what makes an agent open it. That's the only part that is always loaded, so it must be precise.
- **Every other index is a `README.md`.** GitHub and Obsidian show it automatically when a folder is opened.
- An agent goes router → index → item and stops. Indexes exist so that nobody has to search.
- Adding, moving, or removing an item always updates the index that lists it.

## Creating categories

| Situation | Action |
|---|---|
| A topic is obviously distinct (e.g. a programming language) | Create its subdomain immediately, even for a single item |
| An item has no clear topic yet | Leave it directly in its parent folder |
| 3 or more related loose items accumulate | Group them into a subdomain |
| A subdomain grows large | A third level is allowed, as the exception |

Depth is normally **domain → subdomain → item**. Each extra level is one more file to read.

**Who decides:**

- The agent may **add** a subdomain within an existing domain on its own, and mentions it.
- **Restructuring** (moving, renaming, merging) is proposed and needs the maintainer's OK. A restructure always includes updating every link that points to the moved files.
- A **new top-level domain** always starts with a grill session. See [add_domain](../skills/add_domain/SKILL.md).

## Project skills

The `projects` domain is different from the others. Its skills map **one specific codebase**: where things live, how to extend it, its dev loop and its pitfalls. It's the deliberate exception to "abstract by default."

- **Location:** `skills/projects/<project>/`. The router's `description` names every project and its path, so it triggers when work happens in that repo.
- **No wiki side.** Depth lives in the domain wikis. Project skills link to reusable domain skills through declared `external:` links.
- **Sensitivity:** `personal` by default. Never `public`.
- **Kept current by process:** when an agent changes a project, **updating its project skill is part of finishing the task.** It goes in the same piece of work, before the commit.
- Never record secrets, answers or credentials, even in a `personal` file. Say *where* they are, never *what* they are.
- Sharing a domain never includes `projects`.

## Naming

- Files and folders use **underscore_case**: `build_release/`, `building_go_binaries.md`.
- Exceptions: names tools require (`README.md`, `AGENTS.md`, `CLAUDE.md`, `SKILL.md`) and the `_drafts/` prefix.
- A skill's `name` field matches its folder name.
- Grill notes are named `YYYY_MM_DD_topic.md`.

> **Compatibility note.** The open `SKILL.md` standard prefers hyphenated skill names. Only the routers are discovered automatically by tools, and their names are single words, so this never causes a problem here. Nested skills are reached by following links, not by tool discovery.
