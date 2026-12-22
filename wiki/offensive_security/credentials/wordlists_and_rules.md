---
title: "Wordlists and Rules"
summary: "How a credential-attack wordlist is built and tuned — generated for the target, assembled from reference lists, or mutated with rules — rather than a dump of real breach data."
sensitivity: public
skills:
  - ../../../skills/offensive_security/credentials/generate_wordlist/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Wordlists and Rules

> **In short:** Every credential attack in this subdomain except pure hash cracking by mask needs a list of candidate passwords (or username/password pairs). A good list is built, not scraped: generated patterns tuned to the target (seasons, years, the client's branding), reference lists of already-known weak passwords, and rules that multiply either one. This article covers generation, never ships a real list.

Guessing, spraying, dictionary-mode cracking and the dictionary half of credential stuffing all consume a wordlist. What differs between them is the *shape* of the list each one needs — see [credential attacks overview](credential_attacks_overview.md) for which attack wants which shape.

## Three ways a list gets built

**1. Generated, targeted lists.** For [password spraying](password_spraying.md) especially, a small list tuned to what's likely at *this* target beats a huge generic one, because spraying only gets a handful of tries per account. `3ndG4me`'s [`spraygen`](https://github.com/3ndG4me/spraygen) is built for exactly this: "Generates permutations of Months, Seasons, Years, Sports Teams (NFL, NBA, MLB, NHL), Sports Scores, "Password", and even Iterable Keyspaces of a specified size."[^spraygen-readme] "All permutations are generated with common attributes appended/prepended (such as "!" or "#"), or custom separators (such as "." or "_")."[^spraygen-readme] It also has a "[c]ommon letter replacement option (change all A -> 4/@ for example)"[^spraygen-readme] and "also accepts single words or external wordlists that allow you to generate tuned custom wordlists in addition to what is already provided."[^spraygen-readme] Its own pitch for existing is pace: "You could use tools like crunch, a fancy bash loop over SecLists, or whatever have you but that takes time"[^spraygen-readme] — "this one is made for spraying, so get to it!"[^spraygen-readme]

<!-- check: skip: illustrative, needs spraygen's dependencies installed -->
```text
python3 spraygen.py --type seasons,password --year_start 2023 --year_end 2026 -a '!,#' -s '.,_' -p
```

A representative slice of spraygen's own CLI: `--type` picks which generators run (seasons, sports teams and scores, months, an iterable keyspace, or a custom seed word/wordlist); `--year_start`/`--year_end` bound a year range; `-a`/`-s` add comma-delimited attributes and separators; `--mode` can restrict generation to `plain`, `nosep`, `noattr` or `quick`; and `-o`/`-p` control output.[^spraygen-help]

**2. Reference lists.** For cracking or brute-force work where exhaustiveness matters more than targeting, the standard reference sets are already-public, already-known-weak-password collections. `3ndG4me`'s [`KaliLists`](https://github.com/3ndG4me/KaliLists) packages exactly the wordlists Kali Linux ships by default — "Default kali wordlists. Convenient if you're using it somewhere else other than Kali."[^kalilists-readme] — covering tool-specific lists (`dirb`, `dirbuster`, `nmap.lst`, `sqlmap.txt`, `fasttrack.txt`, Metasploit's lists, `fern-wifi`, `dnsmap.txt`) alongside the well-known `rockyou.txt`.[^kalilists-contents]

**3. Assembled mega-lists.** When a job calls for one very large combined list rather than several targeted ones, `3ndG4me`'s [`MegaList`](https://github.com/3ndG4me/MegaList) build script shows the pattern: fetch a set of named public password-dump collections, clone reference wordlist repositories (SecLists, KaliLists), decompress everything, and `cat` the results together into one file.[^megalist-build] The script is useful precisely as a pattern to adapt — which named sources to pull from, in what order, how to merge — not as something to run against a live download list that will have moved or changed.

## Rules: multiplying a list without writing it out

A rule set (hashcat `-r`, John the Ripper `--rules`) takes every word already in a list and produces mutated variants of it — capitalized, with digits appended, with letters substituted — without storing each variant. [Hash cracking](hash_cracking.md#what-a-cracking-tool-is-actually-doing) covers this from the cracking tool's side; the same mutation idea is why `spraygen`'s attributes and separators matter as much as its base word list for spraying.

## What this subdomain never does

No real breach corpus, no excerpt of `rockyou.txt` or any other list's actual contents, and no generated output committed anywhere. The tools above are named and described by what they do and how they're invoked; running one produces a list on the operator's own disk, inside the engagement's scope, and nowhere in this knowledgebase.

## References

[^spraygen-readme]: `3ndG4me`, *spraygen*, README, GitHub. https://github.com/3ndG4me/spraygen (accessed 2026-12-12).
[^spraygen-help]: `3ndG4me`, *spraygen*, README, `python3 spraygen.py -h` usage block, GitHub. https://github.com/3ndG4me/spraygen (accessed 2026-12-12).
[^kalilists-readme]: `3ndG4me`, *KaliLists*, README, GitHub. https://github.com/3ndG4me/KaliLists (accessed 2026-12-12).
[^kalilists-contents]: `3ndG4me`, *KaliLists*, repository file listing, GitHub. https://github.com/3ndG4me/KaliLists (accessed 2026-12-12).
[^megalist-build]: `3ndG4me`, *MegaList*, `build_list.sh`, GitHub. https://github.com/3ndG4me/MegaList/blob/master/build_list.sh (accessed 2026-12-12).
