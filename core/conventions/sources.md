---
sensitivity: public
---

# Sources, Accuracy, and Attribution

## Truth comes first

- **Accuracy and integrity outrank everything else**: convenience, style, and anyone's preference.
- **Facts stay facts.** In math, science, programming, and anything else checkable, a false claim stays false no matter who makes it. If asked to record one, say so plainly.
- **Quotation marks mean a quotation.** Never put our own wording in them; a quoted passage must be one a reader could find in the cited source.
- The maintainer's **OVERRIDE** settles questions of preference, approach, and interpretation. It doesn't settle questions of fact.

## Attribution

Every source gets credit, whatever kind it is:

| Source | Cite as |
|---|---|
| Book | Author, *Title*, Publisher, Year, page or chapter |
| Article or web page | Author, *Title*, Site, Year. URL (accessed date) |
| Podcast or video | Host or speaker, *Episode*, Show, Date, timestamp. URL |
| The maintainer's own knowledge or practice | Name and title from [identity](../identity.md), plus the date it was stated (see below). The file is then labeled `attributed`. |

### Crediting the maintainer

- **One name, one title per domain**, both from [identity](../identity.md). The title explains why the maintainer's word is relevant and the authority they speak with, e.g. `Jane Doe (author of *An Example Book*)`.
- **Footnote format** for a point that comes from the maintainer: `<Name> (<title>), <date stated>.` For example: `[^author-practice]: Jane Doe (author of *An Example Book*), 2026-12-06.` The prose may keep saying "the maintainer".
- **The maintainer's published works are cited like anyone else's** (author, title, publisher, year, page), with no extra tag.
- **A verified Modern Analysis is credited to the maintainer by name, in public files too** (maintainer, 2026-12-06). Once the maintainer has checked it, it's their research contribution to public material, and leaving their name off would be self-plagiarism. Its closing line becomes `Modernization and analysis by <credit>, verified <date>.` (`Analysis by …` on other AI sections), with the domain's credit from [identity](../identity.md#credit-on-verified-ai-text) (the esoteric credit there, maintainer, 2026-12-12). This is the one place a `public` file names the maintainer; the export's leak scan allows exactly that line.
- **"The maintainer" means two things.** In `public` files it means whoever runs this knowledgebase, which becomes the recipient after an export; those files never name the maintainer *as the maintainer*, though they cite the maintainer's published works by author and title like anyone else's (maintainer, 2026-12-07). In `attributed` files it means the maintainer specifically, credited as above.

- **Grill session notes are never cited.** They're private working records. If something learned in a grill session belongs in the wiki, write it up in abstracted form and attribute it to the maintainer directly.
- Research the agent does is cited to the **original** sources it found, never to "research by the agent."

## When sources disagree

Some subjects have real, legitimate disagreement: philosophy, history, and esoteric traditions especially. In those cases:

- Document **each position separately**, with its sources, in a **Perspectives** section.
- Describe each one fairly, **without bias or ranking** unless the evidence itself ranks them.
- Say clearly **what** the difference is.

A contradiction isn't automatically an error. It might mean old information needs updating, or that two valid views exist side by side. What must never be left in place is an **inaccuracy or unresolved conflict that would make something break or mislead**. Resolve those, by grilling the maintainer if necessary.

## Source trust levels

Every source has a trust level, and **the claim decides the level it needs**: a fact needs a high one, while a person's own view needs only to be attributed to them correctly. Domains may refine this table (esoteric (not included in this export)).

| Level | Kind | Trusted for |
|---|---|---|
| 1. Primary | The original text, data, code or documentation; the author's own work for their own views | What it says |
| 2. Scholarly | Peer-reviewed articles, academic books, standards | History, context, analysis, facts |
| 3. Established published | Books from established publishers, official documentation | Facts in the author's field, attributed teaching |
| 4. Curated reference | Archives and reference sites with named editors and stated sources | Text and facts, once checked against a level 1–3 source |
| 5. Named individuals | Blogs, essays, talks, videos by an identifiable person | That person's views and practice, named in the text; facts only if a level 1–3 source confirms them |
| 6. Anonymous or crowd | Forums, social media, anonymous wikis, search summaries, AI output | Leads only. Never cited |

**Wikipedia** (maintainer, 2026-12-06): it may be cited, but **in addition to a more original source**, to the best of our ability: follow its references, read the original (the article, book or record it cites), and cite that beside it. Wikipedia alone is acceptable only when no original can be reached; then say so in the citation.

## Only validated sources

The maintainer's rule (2026-12-06), for every domain: **an article uses only validated, certain sources that back up its content, and every citation is 100% accurate:** the right work, edition, page and words. After every batch of work, the citations are double-checked ([research](../skills/research/SKILL.md), step 6).

- Omit partial or unverified evidence (search-result summaries, unread pages, forum hearsay, paraphrases whose original can't be found). Don't keep it with an "unverified" flag.
- If a claim can't be verified, remove the claim as well, unless it's the point of the article (then verify it, or grill the maintainer).
- When solid sources already establish a point, a weak extra source adds nothing.
- **Cite the edition actually read** (maintainer, 2026-12-08): its own date (or n.d.), and the locator it really has: printed pages, or for an unpaginated e-book the section name plus the copy's page range.
- **Citations come from the source, never from memory.** Page numbers, editions, dates and quotations are copied from the source itself, or from a reference already on the page. Never estimate a page range.
- **Reread before committing** for claims that slip in without a source: generalizations ("most readers", "usually", "traditionally", "for advanced members") and statements about what an author intended. Each one gets a citation, is marked as interpretation, or comes out.

## Who verifies

The agent researches, extracts and drafts; **the maintainer is the final verifier** (maintainer, 2026-12-06: the agent is a force multiplier, not the authority). So:

- Be transparent about AI work. Interpretation that goes beyond what the sources say is labelled as AI-generated until the maintainer verifies it (e.g. a [Modern Analysis](wiki_format.md#verbatim-text-and-modern-analysis)).
- Once the maintainer has verified something, how it was produced no longer matters; it's credited like any other verified work.
- An agent never marks its own work verified.

## Extracting from a source

Most mistakes in verbatim text come from the extraction, not the reading. Use [`extract.py`](../skills/write_wiki/extract.py) (`dump`, `find`, `toc`, `images`, and `passage()` / `steps()` as a library) and these rules:

- **Dump the text to the scratchpad**, never the repository, and delete it once the articles are written.
- **Find the printed-page offset first.** PDF page numbers and printed page numbers often differ; check one page and cite printed pages.
- **Bound every passage by markers that occur exactly once in its page range.** Headings repeat in the table of contents, running heads and recaps, so the first match is often the wrong one. `passage()` refuses an ambiguous start.
- **Check the size.** A passage longer than its pages could hold has overrun. `passage()` refuses it, and the site build warns about any page over 40,000 characters or with a table of contents' dot leaders in it.
- **Start numbered steps at the number,** so the first step isn't lost. `steps()` refuses text before the first number and a sequence that doesn't start at 1.
- **Compare the first and last words** of every passage with the page it's cited to before committing.

## Reading ethics: do no harm

The maintainer's rule: **reading material to learn from it is fine as long as it causes no harm and the source is properly attributed**, as in a research paper.

- **Prefer legitimate access first:** the publisher, the author's own site, libraries, open-access copies, previews, transcripts.
- **Unofficial copies** (e.g. a scanned book on a file-sharing site) may be **read for reference** when the maintainer authorizes it for that work. Typically the maintainer owns the work and only wants the lookup to be faster.
- **Never store a copy of the work.** Don't save the file into the knowledgebase, the repo, or anywhere permanent. Delete any temporary download or extracted text as soon as the article is written.
- **Take what the article needs.** Usually that's facts, short quotes and page references. **A ritual's steps may be quoted verbatim** (maintainer, 2026-12-06, narrowed 2026-12-07), attributed and cited with pages, the way a research paper includes a full sample. **The author's teaching, anecdotes and philosophy are not copied:** restate what's needed in the wiki's words, credited, with only short attributed quotes where the wording matters ([wiki format](wiki_format.md#verbatim-text-and-modern-analysis)). Never reproduce a whole work.
- **A "Modern Analysis" may accompany a verbatim passage** where the original is hard to read (older English, dense jargon): the whole passage restated in modern words, plus analysis ([wiki format](wiki_format.md#verbatim-text-and-modern-analysis)). It never replaces the verbatim text. It's tagged "Generated by AI" until the maintainer verifies it.
- **Cite the published work** (author, title, publisher, year, pages), **never the unofficial copy's URL**.
- **If a source can't be reached** (a technical block, a refusal, or a guardrail that may be mistaken), don't work around it. At the end of the research, **list each unreached source with its link or location** and what was needed from it. The maintainer reviews each one's legitimacy case by case and provides the material separately.
- If the maintainer wants a full work in the knowledgebase, **they provide it**. Storing full works is a separate, future decision.
- If reading something could cause harm (e.g. leaked private material, someone's unpublished work, anything that hurts a person) → don't, and ask the maintainer.

## Terms of service and public data

The maintainer's rule (2026-12-06): **describe terms of service neutrally, as risks and limitations, never as moral judgments.**

- A platform's terms aren't law. Breaking them risks consequences from the platform (a blocked IP, a suspended account or key, broken tooling), and that's what to record. Don't call an approach "forbidden", "bad" or "against the rules" as a verdict.
- **Scraping public data is acceptable** for development and creative projects, e.g. a once-a-day fetch of public counts.
- **Always also record the official or better route** when one exists (an API, a documented endpoint, an export), so the maintainer can choose by use case: reliability, effort, cost, and the risk of being blocked.
- Bypassing authentication or exploiting a vulnerability (e.g. an IDOR) is different. It belongs only in the security domain, for authorized work, and never in development or creative tooling.
