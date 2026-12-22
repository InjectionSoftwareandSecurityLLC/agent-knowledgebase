---
sensitivity: public
---

# Sensitivity

This knowledgebase is mostly private but **built to be shared safely**. Two habits make that work: abstracting by default, and labeling every file.

## Abstract by default

- Keep what is needed to **repeat or learn from** something, and leave out the specifics of where it came from.
- Never store raw sensitive material: credentials, client names, engagement data, personal records of other people. Store the **reusable lesson** instead. For example: never a spreadsheet of passwords, but possibly a skill for enumerating credentials in that kind of spreadsheet.
- Sensitive work (e.g. client security engagements) happens **in a separate workspace**. That workspace can read this knowledgebase, but only abstracted lessons come back into it.
- Some things can't be abstracted, or need the maintainer's personal take or attribution. That's allowed. Label the file accordingly. If you're unsure, grill.

## The four labels

Every file has exactly one `sensitivity:` in its header.

| Label | Meaning | When sharing |
|---|---|---|
| `public` | Abstracted, nothing personal | The only level exported by default |
| `attributed` | The maintainer's own insight, credited to them, nothing private | Only if the maintainer declares it for that export |
| `personal` | Personal details that were necessary | Only if the maintainer declares it for that export |
| `private` | Meant to stay home | Only after the maintainer confirms three times, file by file |

`grill_sessions/`, `learning/`, `core/state.md` and `core/tasks.md` are always `private`.

Labels govern **export only**, not who may work on a file (maintainer, 2026-12-07). Agents read, edit and add to `private` files like any others; the label exists so an export never carries secrets, personal information or private material. Keep a private file's assets inside its own folder, and never link to it from a public page.


## Whole files only

A label covers the **whole file**. If a mostly public article needs a personal section, that section goes in **its own file**, with its own label, linked from the public one. Mixed files are where leaks happen, because someone has to remember to strip a paragraph out.

## Templates and working files (maintainer, 2026-12-08)

- **Templates** in `core/templates/` are blank forms: their `sensitivity:` line is the label for files *made from* them, and the template itself is public and exportable. So a template holds placeholders and, at most, abstract examples, never personal details. The merge gate and the export (`share.py`) both apply this rule.
- **`core/state.md` and `core/tasks.md`** are private, but public pages may link to them: they're where every agent starts. An export keeps those links, and setup creates fresh, empty copies for whoever installs it.

## Who "the maintainer" is

In `public` files, "the maintainer" means whoever runs this knowledgebase. After an export that's the recipient, so `public` files never say who the maintainer is: no name or titles *as the maintainer*. **The maintainer's published works are the exception: they are public and are cited like any other source** (maintainer, 2026-12-07: "any reference to my name as it relates to *Fundamental Magick* [is] already public and open access"). So a page documenting a ritual from *Fundamental Magick* is `public`, names its author in the title and citations like any other author, and may be listed in public indexes. The maintainer's own unpublished points, revisions and corrections stay `attributed`. In `attributed` files it means the maintainer specifically, named in footnotes from [identity](../identity.md) ([sources](sources.md#crediting-the-maintainer)).

Sharing is then mechanical: *public, plus exactly what the maintainer declared.* See [share](../skills/share/SKILL.md).
