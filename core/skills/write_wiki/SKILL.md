---
name: write_wiki
description: >
  Capture research as wiki drafts, turn drafts into finished cited articles,
  and run draft reviews. Use whenever research happens during a task, when
  the maintainer approves writing up findings, or when a draft review is due or requested.
sensitivity: public
wiki:
  - ../../../wiki/engineering/tooling/reading_pdfs.md
  - ../../../wiki/engineering/tooling/how_this_knowledge_base_is_built.md
external: []
---

# Write the Wiki

**Use this when:** something was learned that shouldn't have to be learned again.

## Rules
- Follow [wiki format](../../conventions/wiki_format.md) and [sources](../../conventions/sources.md). Accuracy and attribution come before everything else.
- **Draft during the task, ask at the end** ([drafts](../../conventions/drafts.md)).
- Before researching anything, check whether an article or draft already covers it. Use what exists first.
- Never cite grill session notes.
- **Verbatim text from books:** extract it with [`extract.py`](extract.py) under the rules in [sources](../../conventions/sources.md#extracting-from-a-source). Install its dependency once: `.venv/bin/pip install -r core/skills/write_wiki/requirements.txt`. Prepare and repair PDFs first with [read_pdf](../read_pdf/SKILL.md); recreate figures with make_figures (not included in this export); split big jobs with [delegate](../delegate/SKILL.md).

- **Moving, relabelling or committing pages:** use [wiki_tools](../wiki_tools/SKILL.md) (`move_pages.py`, `privatize.py`, `commit_list.py`). `move_pages.py` moves a file *or a folder* and fixes every link to and from it — never hand-roll a link rewriter for a restructure.

## Code samples and quotes: the slips that cost rework

Each of these recurred on nearly every authoring slice and each one fails a gate or wastes a pass. Repeat them as hard rules in any subagent brief.

- **Check markers go ABOVE the fence, never inside it.** `<!-- check: run -->` (also `output`, `fails`, `types`, `skip: reason`) sits on its own line immediately *before* the opening fence; put it inside and it becomes the code's first line and the sample won't parse. Markers are documented in [`code_check.py`](code_check.py).
- **Double quotes are for verbatim source text only.** Your own phrasing, coined terms and mnemonics go in *italics* or plain text — never in "quotes". Scare-quotes are the single most common authoring error, and `cite_review` can't tell them from a real quotation.
- **No ellipsis inside a quoted span.** Quote two contiguous runs separately rather than bridging a cut with `…`; citation review matches word-for-word.
- **Never quote from memory.** Quote only text you have fetched and can re-verify (`cite_review.py --fetch` for web sources). When a source won't fetch (JS-heavy page, 403), paraphrase it *out of quotes* or find another source.
- **Don't let the shell eat backticks.** Write code samples to files, or use a *quoted* heredoc (`<<'MD'`); an unquoted `<<MD` runs the backticked terms as shell commands.
- **Fix the check, not the symptom.** When a gate false-positives (e.g. an injection-phrase match on a legitimate demo), narrow the check — don't contort the prose.

## Steps

**Capture (during a task):**
1. Create or extend `wiki/_drafts/<topic>.md` from [the draft template](../../templates/wiki_draft.md).
2. Record each finding with its source as you go. Commit at the end of the task.
3. When the task is done, ask: *"I captured research on X. Want me to write it up as a wiki article?"*

**Write an article (from a draft or from scratch):**
1. Find its place by following `wiki/` indexes. Create subdomains per the [category rules](../../conventions/structure.md#creating-categories).
2. Create `<place>/<article_name>.md` from [the template](../../templates/wiki_article.md).
3. Write the "In short" box, the lead, then the teaching sections in reading order. Put footnotes where the claims are. Add Perspectives only if there's real disagreement.
4. Verify every claim. Remove anything that can't be verified ([only validated sources](../../conventions/sources.md#only-validated-sources)). Credit points from the maintainer with a footnote in the format in [sources](../../conventions/sources.md#crediting-the-maintainer) (name and title from [identity](../../identity.md)), and label the file `attributed`.
5. Pair it with any matching skill (headers on both sides). Declare cross-domain links.
6. Add a row to the parent index. Delete the draft.
7. **Check before committing:**
   - Build the site: it fails on undefined footnotes and broken dependencies, and warns about oversized pages ([site](../site/SKILL.md)).
   - **Code samples:** [`code_check.py`](code_check.py) on every page with code. It compiles or runs each block; markers for output, expected failures and skips are in its docstring. Run what can run, rather than leaving it to a syntax check.
   - **Citation review** ([research](../research/SKILL.md), step 6): `cite_review.py` on every page, against each source quoted, then claim by claim.
   - Open one finished page in the built site and look at it.
   - For anything `public`: run a test export and confirm 0 leaks ([share](../share/SKILL.md)).
   - `git diff --stat`: a file far larger than expected is a red flag.
8. Commit: `wiki: add <article_name>`.

**Draft review:**
1. List every file in `wiki/_drafts/` and `skills/_drafts/` with a one-line summary of each.
2. For each, the maintainer chooses: **promote** (write it up properly), **keep**, **merge** into an existing article, or **delete**.
3. Carry out the choices. Update `core/state.md` (private): `last_draft_review` = today, `declines` = 0, clear `snoozed_until`.
4. Commit: `drafts: review YYYY-MM-DD`.

## Text review app

For the maintainer's review of AI-written text (2026-12-12): `text_review_app.py` (not included in this export) (page: `text_review_app.html` (not included in this export)). Start it for the maintainer and give them the address; it serves on 127.0.0.1 only.

```
.venv/bin/python core/skills/write_wiki/text_review_app.py      # http://127.0.0.1:8002/
```

- **AI passages:** every block tagged `Generated by AI. Not yet verified.` under `wiki/esoteric/`, with the page's verbatim steps beside it and the book page they come from (found by matching the steps' words in `~/Downloads/magick`, else the page the citation names). Ranked least certain first, with the reasons shown. The maintainer verifies (the tag becomes `Modernization and analysis by <credit>, verified <date>.`, or `Analysis by …` on a comparison), edits in place, or leaves a "needs work" note.
- **Other editions:** `edition_compare.py` (not included in this export) finds a page's quoted steps in another edition of the same text (a PDF) and reports its printed pages, the chapter, every word that differs and the sentences it lacks. Use it to cite a second edition beside the one read (the Key of Solomon against Mathers 1889); it reads only, and a person or agent decides what each difference means.
- **Claim checks:** `text_check.py` (not included in this export) is the agents' side: `show`, `page`, `find` to read a passage and its book, then one JSON check per passage in `review_data/text_checks/` (format in the tool's docstring), passed through `validate`, the gate that re-finds every evidence quote in the book and checks coverage. The app sorts checked passages into "needs your decision" (wrong, unsupported or missing, each with a proposed fix) and "clean: confirm and go". Haiku does the first check (trial 2026-12-12); the lead spot-checks the strongest findings on the page. Then Sonnet re-searches every `unsupported` claim with `grep` and the linked pages (about a quarter of Haiku's were in the book after all), and settles claims about outside sources online (`web` evidence) or about other wiki pages (`wikipage` evidence). A claim is supported by a quote, by a figure (the printed one via `figure BOOK N --box`, or a recreation approved in figure_review.md via `look`, both read as images), or by reasoning from those (`derived`, with its premises as other evidence). `unsupported` means nothing supports it, and its fix removes or trims the span for the maintainer to approve; a reading that follows from the sources is `ok` with its reasoning, never a finding (maintainer's rule, 2026-12-12). **A proposed fix meets the same standard as a claim:** a rewording carries `fix_support` for every statement it keeps or adds, and when what is supported isn't worth saying alone the fix is removal. The app offers removal on every finding (key R); a passage with a removal goes to the *Agents re-check* lane, and an agent re-checks it as it now reads (`text_check.py list --recheck`, then a fresh check: new `ver`, no `resolved`) before it returns to the maintainer, only if it needs new wording. Approved additions (the maintainer's "add what the check found missing") go in with `text_check.py add SPEC.json`: an agent words each from its book quote, `--dry` gates every quote, and the command merges overlapping claims into one confirm card and re-tags a verified passage until the maintainer confirms. The aim is one review per finding (maintainer, 2026-12-12: no repeat rounds like the figure review). Never propose removing a "Substantially unique" rating: it is the maintainer's tool for deciding public or private, so it is kept as a reading and made accurate.
- **Questions:** the maintainer's open calls, kept in the private ledger `wiki/esoteric/ceremonial_magick/text_review.md` in the format its header describes. **To ask the maintainer something about esoteric text, add a question block there** instead of a long list in chat.
- **After a review sitting:** apply each answered question to the pages (then delete the block), fix each passage in "Notes on AI passages" (then delete the note), and commit the pages the app changed. A link to one item: `http://127.0.0.1:8002/#<page path>§<n>` or `#<question id>`.

## Decisions
- If sources conflict on a matter of fact → find better sources. If it's legitimately contested → use Perspectives.
- If the article would contain personal material → split it into a separately labeled file.
- If unsure → grill the maintainer.
