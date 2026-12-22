---
sensitivity: public
---

# Skill Format

A skill is a folder containing a `SKILL.md`, plus any scripts or files it needs. Template: [templates/skill.md](../templates/skill.md).

## Header

```yaml
---
name: build_release            # matches the folder name
description: >                 # WHAT it does + WHEN to use it. Agents decide from this alone.
  Build and release Go binaries the maintainer's way. Use when compiling,
  packaging, or tagging a release of any Go project.
sensitivity: public            # see sensitivity.md
wiki:                          # paired wiki articles: the only pointer to depth
  - ../../../../../wiki/engineering/languages/go/building_go_binaries.md
external: []                   # declared cross-domain links, see linking.md
---
```

## Body

```markdown
# <Title>

**Use this when:** one sentence.

## Rules
- Hard requirements and preferences, one line each.

## Steps
1. Numbered, concrete, copy-pasteable where possible.

## Decisions
- If X → do Y.
- If unsure → grill the maintainer.
```

## Rules for skills

- **State the scope.** "Use this when" names the context the rules hold in, e.g. *"for static sites hosted on GitHub Pages."* A preference that holds in one context is not a rule for all contexts. Universal rules (e.g. "Python projects always use a `.venv`") say so.
- **Aim for under ~150 lines (a soft guide).** Go longer only when it's needed or clearly helps, e.g. a project map of a large codebase. **Hard cap: 500 lines.** Past that, split it.
- **No background explanation.** "Why" belongs in the wiki.
- **The header is the only pointer to the wiki.** There's no "further reading" section.
- **Decisions always end with "if unsure → grill the maintainer."**
- Omit a section if it has nothing in it. Don't add sections beyond these unless the skill genuinely needs one (e.g. a short "Inputs" list).
- Domain routers use a different template: [templates/domain_router.md](../templates/domain_router.md).
