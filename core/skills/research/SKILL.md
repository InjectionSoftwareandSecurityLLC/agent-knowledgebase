---
name: research
description: >
  Find, validate, cite and double-check sources for anything written into the
  knowledgebase: choosing sources by trust level, recording citations exactly,
  crediting the maintainer and others properly, and the citation review that
  follows every batch of work. Use for any research, and always before
  reporting a finished batch.
sensitivity: public
wiki: []
external: []
---

# Research

**Use this when:** researching anything for the wiki or a skill, and **after every batch of work** (a set of articles, one book's rituals, a round of corrections): the citation review in step 6 is not optional.

The standard: **every citation is 100% accurate, every quotation is exact, and everyone gets proper credit**, the maintainer included. Rules: [sources](../../conventions/sources.md).

## Rules
- **Accuracy and attribution outrank speed.** A batch isn't finished until its citations have been reviewed.
- **Choose sources by trust level** ([source trust levels](../../conventions/sources.md#source-trust-levels)); a domain may refine them (esoteric: source_reputation (not included in this export)). The claim decides the level it needs.
- **Wikipedia is cited beside the original**, never alone when the original can be reached: follow its references and cite the source it relies on too.
- **Cite what you actually read:** that edition, that page. Copy citation details from the copy itself (title page, copyright page, printed page numbers), never from memory or a search result.
- **Quotation marks are only for quotations.** Our own phrases, questions and scare quotes go in italics or plain text, so every quoted passage can be checked against a source.
- **Quotations are exact.** Mark every change: `[t]he` for a changed letter (a capital made lower-case to fit our sentence included), `…` for an omission, `[Figure: …]` for something skipped in the layout. Nested quotations use single marks. Section and chapter titles go in italics as titles, not in quotation marks.
- **Credit everyone.** Others by name, as [sources](../../conventions/sources.md#attribution) shows. The maintainer per [identity](../../identity.md), in `attributed` files (and in a verified analysis's credit line). Never present someone's idea as the knowledgebase's own.

## Steps
1. **Check what exists** in the wiki and drafts first.
2. **Find sources**, highest trust level first. Note each source's level as you go.
3. **Read web documentation with [`webdoc.py`](webdoc.py)**, not whole pages: `get` fetches into a scratchpad cache, `find` returns the passages that hold a phrase, `quote` confirms a quotation word for word before you use it. A `THIN` page has no readable text: use another official page.
   ```sh
   .venv/bin/python -I core/skills/research/webdoc.py --cache /scratch/web find URL "a phrase" "another"
   ```
   **Recommending videos?** Judge a YouTube series on the whole thing, never a title, with [`yt_inspect.py`](yt_inspect.py) (needs `yt-dlp`): `playlist` lists every video with views, durations, the newest and oldest upload and the channel's subscribers; `channel` lists a channel's playlists (`--counts` for sizes); `search --playlists` finds series; `video` gives chapters and description; `oembed` confirms a link and its exact title cheaply. Check the channel line: a handle can belong to someone else. Use `--cache` (YouTube rate-limits after ~30 watch pages).
   ```sh
   .venv/bin/python -I core/skills/research/yt_inspect.py --cache /scratch/yt playlist PLAYLIST_URL
   ```
4. **Read and record:** for each fact or quotation, the exact words and the exact locator (page, chapter, section, timestamp, URL with access date). Extract text from books with [`extract.py`](../write_wiki/extract.py), prepared per [read_pdf](../read_pdf/SKILL.md).
5. **Write**, with a footnote where each claim is made. Mark interpretation as interpretation.
6. **Citation review**, when the batch is done:
   1. **Automated:** `cite_review.py` on every page in the batch. Without sources it checks the footnotes (undefined, unused, missing page or access date). With `--source <dump>` (one per source the pages quote) it checks every quotation and verbatim step word for word. `--urls` checks the links. `--fetch` downloads every cited URL and checks quotations against it; add `--cache DIR` (the `webdoc.py` cache) so nothing is downloaded twice.
      Each page reports how many quotations it compared: **0 compared means nothing was checked**, not a pass. Cite the page that holds the text (an article's PDF, not only its landing page) so `--fetch` can reach it. If a site won't download, save a copy by another route and pass it with `--source`; the copy stays in the scratchpad.
      ```sh
      .venv/bin/python core/skills/research/cite_review.py --source /scratch/book.txt wiki/…/page.md
      ```
   2. **Resolve every ✗.** A sentence that cites a book and a web page together can show a book quotation as missing from the web page: check it against the book. It's either our error (fix it) or a scan error our page corrects (check the raw text by eye; the page's Source section must say scanning errors are corrected). Read every **?** by eye too.
   3. **Manual, claim by claim:** does the cited passage actually say this? Is the source's trust level high enough for this claim? Is the edition, page, chapter and access date right? Is everyone credited, and labelled correctly (`attributed` for the maintainer's material; no maintainer name in `public` files)?
   4. **Record the outcome** in the commit message: pages reviewed, problems found and fixed, anything checked by eye.
7. **Report** the batch to the maintainer with the review's outcome, then delete the source dumps.

## Decisions
- If a fact rests only on a low-trust source → find a better source, attribute it as that person's view, or remove it.
- If two good sources disagree → present both ([Perspectives](../../conventions/sources.md#when-sources-disagree)).
- If a quotation can't be matched to the source → re-extract it; never leave an unmatched quotation in place.
- If an earlier batch turns out to have an error → fix it now, and review the rest of that batch for the same mistake.
- If unsure whether a source is reputable enough → say what you know about it and ask the maintainer.
