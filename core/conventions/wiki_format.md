---
sensitivity: public
---

# Wiki Format

A wiki article should read like a **well-organized research document**: accurate, cited, and easy to follow. It should also be laid out well enough that reading it is a pleasure. Template: [templates/wiki_article.md](../templates/wiki_article.md).

## Header

```yaml
---
title: Building Go Binaries
summary: How Go compiles to standalone binaries, and every lever for controlling it.
sensitivity: public
skills:                       # paired skills, see linking.md
  - ../../../../skills/engineering/languages/go/build_release/SKILL.md
external: []                  # declared cross-domain links
last_verified: 2026-12-06     # when the facts were last checked (information only)
---
```

## Body, in order

1. **Title.**
2. **"In short" box.** A blockquote of 1–3 sentences. Often a reader, human or agent, can stop here.
3. **Lead.** 2–4 sentences: what this is and why it matters.
4. **Teaching sections**, in the order a reader needs them. Short paragraphs.
5. **Perspectives**, *only* where real disagreement exists. Each view, who holds it, its source. No editorializing.
6. **Further reading.** Hand-picked next steps, each with a note on why it's worth reading.
7. **References.** Footnotes.

## Citations

Footnotes, placed where the claim is made:

```markdown
Go binaries are statically linked by default.[^1]

[^1]: Author, *Title*, Publisher/Site, Year. URL (accessed YYYY-MM-DD).
```

For books, add a page or chapter. For podcasts and videos, add a timestamp. See [sources](sources.md) for what needs a citation, and [crediting the maintainer](sources.md#crediting-the-maintainer) for the maintainer's footnote format.

## Procedures and dependencies

Some articles teach a procedure: a ritual, a build, a deployment. Give it a **`## Steps`** section. When one procedure builds on another, that's a **dependency**: reference it, never re-document its steps.

```yaml
depends:                      # every procedure this one builds on
  - ../../qabalistic_cross/echols_high_magick.md
```

In `## Steps`, the step that runs the other procedure is a link to its `## Steps`, marked **Perform:**:

```markdown
## Steps
1. **Perform:** [Qabalistic Cross: Damien Echols (High Magick)](../../qabalistic_cross/echols_high_magick.md#steps)
2. Face east…
```

- **Agents** follow the link; the reference is all they need.
- **The site** adds a "See full instructions" button and generates a page with every dependency's steps expanded in place, recursively, each labelled with its source.
- The build fails if a `Perform:` target isn't under `depends:`, if a dependency has no `## Steps`, or if dependencies form a loop.
- **Perform:** lines are editorial. In a verbatim passage, put the marker where the source itself says to do the other procedure, and keep the source's own words beside it.

## Variants

When the same thing has versions from different sources (a ritual as taught by different authors, say), the files are **split by tradition** and grouped for comparison by a **family** (maintainer, 2026-12-08):

- **One folder per thing within each tradition**, named for its root form, e.g. `golden_dawn/lrp/`, `thelema/lrp/`, `modern/lrp/`. Each holds a `README.md` index of the variants in that tradition. A variant sits in the tradition of its author or book, not that of the ritual's root.
- **One file per variant**, named `<author>_<book>`, shortened if long, e.g. `echols_high_magick.md`. The title gives the full credit: `LBRP: Damien Echols (High Magick)`.
- **Families.** Every variant's header carries `family: <id>` (e.g. `family: lrp`). Each family has one page, `rituals/families/<id>.md` (or `practices/families/`), with a hand-written comparison and a variant table **generated from the tags** by the build, so the comparison never goes stale. A family page is required once a family has two or more variants; the merge gate flags one that has none. Family pages replace the old per-folder `overview.md`. A family can be a top-level topic over several kinds (e.g. `blessing` over `pentagram_blessing/` and `cross_blessing/`).
- **Sub-categories only where they really exist.** If the variants divide by a real distinction (banishing and invoking forms, a different purpose, a version that builds on another), give each kind a subfolder, named for that distinction, with an index whose title is the kind's proper name. Never pre-create a sub-category a topic doesn't have. Start flat; split when the distinction appears.
- **Labels follow the source:** the maintainer's own variants are `attributed`; everyone else's are `public`. Index tables list variants in rows, so an export that leaves a file out drops its row.

## What goes where

- **rituals/**: a series of repeatable, reproducible steps, like a formula, whatever the source calls it (the Middle Pillar is a ritual even where the Golden Dawn calls it an exercise; maintainer, 2026-12-08).
- **practices/**: a simple practice without a formula of steps, such as a plain meditation (zazen, mindfulness), a mind-training habit or a test, sorted by tradition like rituals/.
- **tools/**: making, preparing or consecrating an object, organised by subject. A page that gives a ritual (a consecration with blessing instructions, say) stays in rituals/ and the tool page links to it.
- **correspondences/**: reference tables (names, colours, psalms, hours, catalogues), organised by subject and built as real tables, never as numbered "steps".
- **Not stored:** essays, stories, theory papers and Order documents that aren't a procedure or a reference. Cite or summarise them only where a ritual or other page depends on them (maintainer, 2026-12-08).

## Revisions to the maintainer's variants

The maintainer's own published versions can have gaps: a missing step, an unclear order, an error. Correct them in the wiki without touching the printed text:

- `## Steps` stays exactly as printed.
- A **`## Revised steps`** section follows it: the complete corrected procedure, every step, so it can be followed on its own. Each step that's added or changed starts with **✎ Revision:**, then says briefly why.
- **Corrections carry through dependencies.** Link dependencies to `#steps` as usual. Wherever a procedure, or anything it builds on, has revised steps, its full-instructions page shows a **Revised steps** view first, with each dependency's revised steps used wherever they exist, then the steps as printed. So fixing a building block (say, a cross that opens many rituals) needs Revised steps only on the building block. A Perform: link to `path#revised-steps` always uses the revised steps.
- **Agents follow the revised steps** of a procedure and of each dependency, where they exist, unless asked for the printed text.
- Every revision gets a row in the work's revision log (`<book>_revisions.md`, an `attributed` page beside the domain's index), so the next edition starts from a worked-out list. Wording problems and typos go in the log too, even when nothing in the wiki changes.
- The maintainer decides each correction. Until then it's listed under the log's *Open* section, not added to Revised steps.

## Verbatim text and Modern Analysis

- **Only a ritual's steps are verbatim** (maintainer, 2026-12-07). The numbered instructions are quoted exactly, with their source and pages ([sources](sources.md#reading-ethics-do-no-harm)). Everything else the author writes (teaching, anecdotes, philosophy, encouragement) is **not** copied: say what the reader needs in the wiki's own words, credited ("Echols explains that…"), with at most a short direct quote where the exact wording matters, introduced and attributed. Instructions the source gives as prose around the numbered steps ("repeat daily for a week") are kept, as a step or as a note, in the wiki's words. Words spoken in the ritual (invocations, licences to depart) are part of the steps and stay verbatim.
- **What stays in the steps** (maintainer, 2026-12-08): anything that tells the practitioner what to do, see or feel, even when phrased as explanation, and anything that describes or prescribes the ritual in direct context (what a figure looks like, what an action does). **Only digressions are cut:** anecdotes, history, general philosophy, essays between instructions. Mark a cut with "…" and retell its point in Notes, credited. A whole numbered step that is a digression stays as `N. …`, so the numbering matches the book.
- **Numbering follows the book.** Numbers the extraction added (titles, author lines, opening paragraphs, lists) are removed and the steps renumbered. Where the source doesn't number lines, a speech is one step: "Say:" and the whole speech quoted.
- **Worked examples** (an author narrating one session) aren't steps: summarise them in Notes under "A worked example", credited, with a brief quote if useful.
- **A source's own errors** in quoted text are corrected in the text, with the printed form in a footnote ("Printed: assafretida."). Scan errors are just fixed. The maintainer's own books are the exception: their errors go to the revision log.
- **The maintainer's own books** keep their steps as printed (corrections go in Revised steps and the revision log).
- **No quote without context.** Every quotation is introduced: who says it, and why it's on the page.
- Where the original is hard going (older English, dense jargon), a **`## Modern Analysis`** section follows it. The site folds it into a toggle. It has these parts, each opened with a bold lead-in, not a heading:
  - **The ritual, step by step:** the *whole* procedure restated in modern words, every step, with any dependency summarized where it's performed, so it can be followed without the original.
  - **What it's for:** its purpose, as the source states it, and what its structure and words do.
  - **In its source:** where it sits in the original work, who it was written for, and what the text assumes the reader knows.
  - **In practice:** how it relates to other rituals and to the practice as a whole, and how other versions differ.
- **Same rules as the rest of the article:** facts cite validated sources; interpretation says it's interpretation ("reads as", "in effect"). An uncited claim is cited or cut (maintainer, 2026-12-08).
- **The tag goes on all AI-written analysis**, wherever it sits (Modern Analysis, comparison sections, family pages), and never on source material.
- **Cited listings are not analysis** (maintainer, 2026-12-08): a section that only lines up what each source says, each item cited ("Where the sources differ", "For illustrators"), restates known facts and carries no tag. Because an AI still made the comparison, its accuracy must be checked against the sources; once checked, it needs only its citations. A sentence that draws its own conclusion from the listing ("so X is the older form") is AI analysis: tag that item, by putting the tag line directly after it, so it's clear which item is fully AI-generated.
- **The closing tag line**, a paragraph of its own: `Generated by AI. Not yet verified.` When the maintainer has verified it, replace that line with `Modernization and analysis by <credit>, verified <YYYY-MM-DD>.` on a Modern Analysis, or `Analysis by <credit>, verified <YYYY-MM-DD>.` on any other AI section, using the domain's credit from [identity](../identity.md#credit-on-verified-ai-text) ([sources](sources.md#crediting-the-maintainer)). Only the maintainer verifies; an agent never marks an analysis verified on its own judgment.


### Figures (maintainer, 2026-12-07)
- **A source's instructional figures** (anything showing how to do something: pentagram and hexagram forms and directions, sigils, seals, signs and postures, layouts) may be included in the page that uses them, cited with the page, in the page folder's `assets/`.
- **Recreations (maintainer, 2026-12-07, replaces "simple figures only"):** every figure the steps or guidance rely on is recreated as SVG in the site's style, coloured by its own source's correspondences. The recreation goes in the step, captioned `Recreation, not yet verified. After <source>, p. N.`; the original crop sits directly under it in a collapsed `<details class="original">` block captioned `Original: <source>, p. N`. Each pair has a row on the private figure review page. After the maintainer checks it, the caption becomes `Recreation, verified <date>.` and the maintainer decides whether the original stays. How: make_figures (not included in this export).

## Writing for people

The wiki is for people first: agents read it too, but it must make sense to someone who has never seen the knowledgebase's machinery (maintainer, 2026-12-07). Skills may speak to agents; articles don't.
- **No process notes in the prose.** How a page was made (extraction, scans, "the copy read", agent runs, review states) goes in a footnote only if a reader needs it to judge the citation.
- **Plain openings.** Indexes and domain pages say what the subject is and what you'll find, in ordinary sentences, not the knowledgebase's design.
- **Nothing cut off, nothing stray.** Every sentence ends; every section belongs on its page; a fragment from a source that lost its context is rewritten or removed.

## Presentation

- **Markdown is the source.** A browsable site may be built on these files later and add interactivity (sortable tables, footnote popups, search), so write in standard forms it can build on:
  - real Markdown tables, never ASCII art tables
  - fenced code blocks with a language tag
  - math in `$…$` or `$$…$$`
  - images with alt text and a caption, stored in an `assets/` folder next to the article
- **Tables must earn their place.** Use them for comparisons and lookups, never as decoration.
- **Images and samples** should be useful first and enjoyable second: diagrams that clarify, audio or visual samples that demonstrate.
- No tricks that only render in one viewer.
- Accuracy is never traded for readability. Some material is dry, and that's fine.
