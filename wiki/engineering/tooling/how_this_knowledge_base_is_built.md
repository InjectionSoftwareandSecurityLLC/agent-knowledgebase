---
title: How This Knowledge Base Is Built
summary: The design of this knowledge base, covering its Markdown articles and skills, the static site generator that publishes them, procedures that build on one another, the check that work passes before it is merged, and the sensitivity labels that make sharing safe.
sensitivity: public
skills:
  - ../../../core/skills/site/SKILL.md
  - ../../../core/skills/delegate/SKILL.md
  - ../../../core/skills/share/SKILL.md
external: []
last_verified: 2026-12-07
---

# How This Knowledge Base Is Built

> **In short:** Everything is plain Markdown with a short YAML header. Articles explain things for people; skills tell an AI assistant how a task should be done; the two link to each other. A small Python program turns the Markdown into a static website, checking footnotes, links and procedure dependencies as it goes. Before new work is merged, a gate script checks headers, structure, privacy and safety. Every file carries a sensitivity label, and sharing works by exporting only what the labels allow.

This knowledge base is meant to outlast any particular tool: it reads well as a folder of text files, works with any AI assistant, and can be published as a website. This article explains how its parts fit together and why each is built the way it is.

## Two kinds of document

The knowledge base holds two kinds of writing, kept in separate folders:[^readme]

- **Wiki articles** explain: what is true, how something works, and why, with sources. They are written for people first.
- **Skills** instruct: short procedures, preferences and decision rules, written so an assistant can follow them directly.

The test for which is which is whether a statement would still be true if the maintainer's preferences changed: facts go in the wiki, choices go in a skill.[^skills-vs-wiki] A topic often has both, and then each file lists the other in its header (`skills:` in the article, `wiki:` in the skill), so a reader or an assistant can move between the choice and the reasoning behind it.[^linking] The knowledge base's own summary is that "the wiki is the menu and the skill is the order".[^readme]

Both halves are divided into the same **domains** (engineering, security, creative, esoteric), and every folder has an index listing what it contains. An assistant finds things by following those links from the top, not by searching, so a missing index shows up as something that can't be found and gets fixed.[^agents]

### Headers

Every file begins with a YAML header. An article's header gives its title, a one-sentence summary, its sensitivity label, its paired skills, any links into other domains, and the date its facts were last checked.[^wiki-format] Links into another domain must be declared with a short summary of the target, so that if one domain is shared without the other, the reader still knows what the missing link was for.[^linking]

## The site generator

A single Python program, `kbsite.py`, builds the website.[^kbsite] It parses Markdown with markdown-it-py, "a Python port of the well used markdown-it" that "follows the CommonMark spec for baseline parsing",[^markdown-it] with plugins for tables, footnotes and heading anchors, and highlights code with Pygments. It needs no web framework and no JavaScript build step; the site's own script and styles are static files, and the fonts and diagram library are stored locally so the site works offline.[^site-readme]

Some of its design choices:[^kbsite]

- **Links are rewritten, not guessed.** Links between Markdown files are converted to links between the generated pages by walking the parsed document, not by text substitution. A link to something that isn't in the build is kept but shown struck through, which is what happens normally in a partial export.
- **Every link is relative,** so the same output works on a local server, under a subfolder on a static host, or on its own domain.[^site-readme]
- **The home page is generated** from the wiki's own index: its first paragraph becomes the site's introduction, and the first paragraph of each domain's index becomes that domain's card. So the opening sentences of those pages are what a visitor reads first.
- **Builds are idempotent.** The generator renders everything in memory, compares it with what's on disk, writes only what changed and removes what's stale. `build --check` changes nothing and exits with an error if the site is out of date. A marker file stops it from writing into a folder it didn't create.
- **Accessibility is checked.** Every colour theme's text colours are tested against its backgrounds, and the build fails below a contrast ratio of 4.5:1, the WCAG level AA minimum for text.[^site-readme][^wcag]

### Content checks

The same build checks the writing. It fails on a footnote that is used but never defined, and warns about a page over 40,000 characters or one containing a table of contents' dot leaders. Both are typical signs that text copied from a source ran past where it should have stopped.[^kbsite]

## Procedures that build on each other

Some articles describe procedures (a ritual, a build, a deployment), and procedures often include other procedures. Rather than copying one procedure's steps into another, where the copies would drift apart, an article gives its own procedure a `## Steps` section, lists the procedures it builds on under `depends:` in its header, and marks the step that runs one of them with **Perform:** and a link to that procedure's steps.[^wiki-format]

The site generator checks this structure and fails the build if a **Perform:** link points to something not listed under `depends:`, if a dependency has no `## Steps` section, or if procedures depend on each other in a loop (found by a depth-first walk of the dependency graph).[^kbsite]

For a reader who wants everything in one place, each page with dependencies gets a **See full instructions** button. It leads to a generated page where every **Perform:** step has the other procedure's steps expanded in place, recursively, each labelled with its source.[^kbsite] Footnotes are left out of the expanded copies and stay on each source's own page. Where a procedure, or any procedure under it, has a corrected version (a `## Revised steps` section), the full page shows the corrected sequence first and the steps as printed after it, so a correction to a widely used building block reaches every procedure that uses it without being repeated anywhere.[^wiki-format][^kbsite]

## Versions of one procedure

When the same procedure exists in versions from several sources (a ritual as different authors teach it, say), each version is its own page, filed under the tradition of its author or book, and its header names the procedure it belongs to with `family: <id>`. One hand-written **family page** per procedure compares the versions. It holds the line `<!-- family-table -->`, which the site generator replaces with a table of every page carrying that tag (variant, tradition, source), so the list of versions can't go stale. A page left out of an export simply drops out of the table.[^wiki-format][^kbsite] The merge gate fails if a family has two or more versions (pages from one source count once) but no family page, or if a family page has no versions.[^merge-gate]

## The merge gate

Much of the knowledge base is drafted by AI assistants, with the maintainer as the final verifier,[^sources] sometimes several working in parallel on separate parts of a large job. Their work passes a gate script before it is merged.[^merge-gate] It reads each changed file and reports:

| Kind | Examples |
|---|---|
| Errors | The header isn't valid YAML; there isn't exactly one sensitivity label; a dependency or paired skill points at a missing file; sections are out of order; a `## Steps` section is empty; a generated analysis lacks its "not yet verified" line; control characters or missing images; a family of versions with no family page, or a family page with no versions |
| Privacy errors | A public file names the maintainer (except when citing the maintainer's published work), or links to a private file |
| Safety errors | Phrases typical of prompt injection, scripts or remote links inside SVG, strings that look like secrets |
| Warnings | Notes left for later, page numbers written inline in steps, web addresses that should be checked |

It can also run the site build and the citation review in the same pass.[^merge-gate]

The safety checks exist because text from outside sources is fed back to AI assistants. OWASP lists prompt injection first among the risks for LLM applications, and notes that "indirect prompt injections occur when an LLM accepts input from external sources, such as websites or files".[^owasp-llm01] A sentence in an imported page telling the reader to set aside its earlier instructions is therefore treated as an error for a person to look at, not as ordinary text.

One lesson is recorded in the gate's instructions: always check how many files it reports. In the zsh shell an unquoted variable holding a list of paths stays a single word, so one run checked zero files and still reported zero errors.[^delegate]

## Sensitivity labels and export

Every file carries exactly one label:[^sensitivity]

| Label | Meaning | Exported |
|---|---|---|
| `public` | Abstracted; nothing personal | By default |
| `attributed` | The maintainer's own insight, credited to them | Only when declared for that export |
| `personal` | Personal details that were necessary | Only when declared for that export |
| `private` | Meant to stay home | Only after the maintainer confirms three separate times, file by file |

A label covers the whole file. A mostly public article that needs a personal section puts that section in its own file with its own label, because a mixed file relies on someone remembering to remove a paragraph.[^sensitivity] Labels decide what may leave, not who may read or edit.

Sharing is done by an export script that copies the chosen domains into a new folder outside the repository, keeping only the files their labels allow.[^share] It rewrites the indexes to list only what was exported and marks links to anything left behind. Images and other assets have no labels of their own, so each is exported only if an exported page uses it. Finally it scans the export for possible leaks (the maintainer's name in public files, home-folder paths, email addresses, credential-like strings) and reports them without changing anything, so a person decides.[^share]

A public website is always built from such an export, never from the repository itself: the site generator never decides what is safe to publish.[^site-readme]

## Further reading

- [Reading Books from PDFs](reading_pdfs.md) and [Drawing Diagrams as Hand-Written SVG](svg_figures_from_python.md): the tools that bring source material into the knowledge base.
- [Build Automation](../build_and_release/build_automation.md): the general principles (one command, idempotence, check modes) that the site build follows.
- OWASP, *LLM01:2025 Prompt Injection*: why text from outside sources needs care when an AI reads it.

## References

[^readme]: This knowledge base, [README](../../../README.md), "What's inside" and "How to read it".
[^agents]: This knowledge base, [Instructions for AI Agents](../../../AGENTS.md), "Finding things: follow links, never search".
[^skills-vs-wiki]: This knowledge base, [Skills vs. Wiki](../../../core/conventions/skills_vs_wiki.md).
[^linking]: This knowledge base, [Linking](../../../core/conventions/linking.md).
[^wiki-format]: This knowledge base, [Wiki Format](../../../core/conventions/wiki_format.md), "Header", "Procedures and dependencies" and "Revisions to the maintainer's variants".
[^sources]: This knowledge base, [Sources, Accuracy, and Attribution](../../../core/conventions/sources.md), "Who verifies".
[^sensitivity]: This knowledge base, [Sensitivity](../../../core/conventions/sensitivity.md).
[^kbsite]: This knowledge base, [`core/site/kbsite.py`](../../../core/site/kbsite.py): `rewrite_links()`, `home_page()`, `build()`, `lint_pages()`, `check_dependencies()`, `expand_steps()` and `inject_family_tables()`.
[^site-readme]: This knowledge base, [The Wiki Site](../../../core/site/README.md), "Two uses", "Design rules" and "How it's built".
[^merge-gate]: This knowledge base, [`core/skills/delegate/merge_gate.py`](../../../core/skills/delegate/merge_gate.py), module notes, `check_md()` and `family_checks()`.
[^delegate]: This knowledge base, [*Delegate to Subagents*](../../../core/skills/delegate/SKILL.md) (skill), "Rules".
[^share]: This knowledge base, [*Share*](../../../core/skills/share/SKILL.md) (skill) and [`share.py`](../../../core/skills/share/share.py).
[^markdown-it]: markdown-it-py documentation, home page. https://markdown-it-py.readthedocs.io/en/latest/ (accessed 2026-12-07).
[^wcag]: W3C, *Web Content Accessibility Guidelines (WCAG) 2.2*, Success Criterion 1.4.3 "Contrast (Minimum)", Level AA. https://www.w3.org/TR/WCAG22/ (accessed 2026-12-07).
[^owasp-llm01]: OWASP Gen AI Security Project, *LLM01:2025 Prompt Injection*, OWASP Top 10 for LLM Applications 2025. https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (accessed 2026-12-07).
