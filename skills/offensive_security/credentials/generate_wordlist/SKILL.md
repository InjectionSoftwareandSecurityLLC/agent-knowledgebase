---
name: generate_wordlist
description: >
  Build a candidate password or username list for a spray, brute-force,
  stuffing or cracking task: a targeted generated list, a reference list, or
  an assembled combination. Use before any credential attack that needs a
  wordlist, and whenever an existing list isn't tuned to the target.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/credentials/wordlists_and_rules.md
external: []
---

# Generate a Wordlist

**Use this when:** a spray, brute-force, cracking or stuffing task needs a candidate list, and the generic lists on hand aren't tuned to the target or the job's constraints (small and targeted vs. large and exhaustive).

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). A generated list is harmless on its own; what it's run against is where scope applies.
- **Never store, commit, or carry forward a real breach corpus or a copy of an engagement's cracked/captured credentials** as a "wordlist" — that's client data, not tooling, and it's handled under the engagement's data-handling terms, not kept as a reusable asset.
- Match the list's **size to the attack**: a spray needs a short, high-confidence list (a handful of entries, tried once or twice per account); a brute force or offline crack can use something far larger, because there's no per-account attempt budget to protect. Don't hand a spray a cracking-sized list.
- Tune a generated list to what's actually known about the target — the client's branding, fiscal year, season, local sports teams, naming conventions seen in the engagement's recon — rather than using only the tool's defaults.
- Keep generated output on the operator's own disk, inside the engagement workspace. Never commit a generated list to this knowledgebase.

## Steps
1. Decide the attack first; it sets the list's shape. Spray → small and targeted. Brute force/offline crack → large and/or rule-expanded. Stuffing → real breached pairs are the whole premise, which this skill doesn't generate (see Decisions).
2. **Targeted/generated list** — use `spraygen` (`3ndG4me/spraygen`): pick `--type` (seasons, sports teams/scores, months, password, a custom seed via `-n`/`-w`, or an iterable keyspace), bound any year range with `--year_start`/`--year_end`, and add `-a`/`-s` for attributes/separators matching the target's likely password conventions.
3. **Reference list** — pull from `KaliLists` (`3ndG4me/KaliLists`) for the standard Kali-bundled wordlists (including `rockyou.txt`) when a job needs an established baseline rather than a generated one.
4. **Assembled combination** — adapt the pattern in `MegaList`'s `build_list.sh` (`3ndG4me/MegaList`): pull named public reference collections and concatenate, when the job genuinely needs one very large merged list rather than several targeted ones. Treat the script as a pattern to adapt (sources, order, merge), not a one-shot run against a fixed URL list that may have moved.
5. Apply rules (hashcat `-r`, John `--rules`, or spraygen's own attribute/separator permutation) to multiply a small base list rather than hand-writing variants — see [crack_hashes](../crack_hashes/SKILL.md) for the cracking-tool side of rules.
6. Deduplicate and sanity-check length/encoding before handing the list to the attack skill that needs it ([password_spray](../password_spray/SKILL.md), [crack_hashes](../crack_hashes/SKILL.md)).

## Decisions
- If the task is credential stuffing → this skill doesn't apply; stuffing needs real breached pairs, which the engagement sources from the client's own reuse-audit or synthetic test data, never a generated or reference wordlist.
- If unsure how small a spray list should be → default to a handful of entries and confirm the lockout threshold first ([password_spray](../password_spray/SKILL.md)).
- If the target's naming conventions or policy are unknown → generate broad, then narrow once reconnaissance supplies real signal (the `recon` subdomain, not yet built as of this wave).
- If unsure → grill the maintainer.
