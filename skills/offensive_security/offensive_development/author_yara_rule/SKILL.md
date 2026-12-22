---
name: author_yara_rule
description: >
  Write and test YARA rules that reliably detect a family of malware, a
  specific implant, or a file artifact without false positives: structure a
  rule, choose discriminating strings and hex/byte patterns, use string
  modifiers and conditions, and validate against known-good and known-bad
  samples. Use when an engagement or analysis task needs a reusable signature
  for files or memory.
sensitivity: public
external:
  - path: ../../post_exploitation/establish_persistence/SKILL.md
    by: author
    summary: Decide how an implant survives reboot; YARA rules help detect and verify that persistence mechanism in memory or on disk.
---

# Author YARA Rule

**Use this when:** you need a signature to identify a known artifact — a malware family, a custom implant, a config file, a memory region — across a corpus of files or memory, and plain string matches would be too noisy.

## The gate
**Only against systems you are authorized in writing to test, within the agreed scope and rules of engagement.** See [work_within_scope](../../methodology/work_within_scope/SKILL.md). The rule's purpose and where it will run must be in scope.

## Rules
- **A rule matches when its `condition` is true**, and only the condition block decides that — everything else (meta, tags, strings) is supporting structure. A rule with no condition is meaningless; a `condition: true` matches everything.
- **Match on discriminating evidence, not incidental strings.** A unique byte sequence, a distinctive combination, or an uncommon string beats a generic one-liner that any file could hit.
- **Prefer precise strings and hex patterns over broad regex.** A hex pattern (e.g. `{ 4D 5A [0-4] 50 45 00 }`) pins exact bytes; regex is powerful but a common failure source, so anchor it (`^`, `$`, `\b`) and escape literals.
- **Test every rule against both known-malicious and known-good samples.** A rule that doesn't fire on your own sample is broken; one that fires on every benign file is noise. Both are failures.
- **Keep the rule scoped.** A rule is a hypothesis about what is *stable* and *unique* to the family. If a string only appears in one build, it's a version marker, not a family signature.
- **Use `meta` for attribution and context** (author, description, reference, hash of the sample it was derived from) — it doesn't affect matching but makes the rule maintainable and auditable.

## Steps
1. **Understand the target artifact.** Collect a representative sample and its context: what it is, what it does, what's stable across builds, and what varies. Note its file type, headers, and any embedded unique constants (GUIDs, magic bytes, import tables, string tables).
2. **Identify candidate signatures.** Look for strings and byte sequences that are (a) present in the target and (b) unlikely in unrelated files: distinctive ASCII/UTF-16 strings, fixed headers/magic, exact function prologues, specific import hash sequences, or unique file offsets.
3. **Write the rule skeleton.**
   - `rule Name { strings: ... condition: ... }` with a descriptive rule name.
   - Declare candidate strings in `strings:` as text, `$s = "..."`, hex `$h = { ... }`, or regex `$r = /.../ `, and give them modifiers (`ascii`, `wide`, `nocase`, `fullword`) only when the evidence requires them.
   - Write a `condition:` that requires the discriminating strings, e.g. `all of them` or `2 of them` with a required anchor string, plus any structural checks (`uint32(0) == 0x4D5A` for a PE, `filesize > 100KB`).
4. **Test against the known-malicious sample** — the rule must match it. If it doesn't, the strings/hex/condition are wrong; fix before anything else.
5. **Test against a known-good corpus** — run it over benign files (the target's directory tree, `C:\Windows` equivalents, a download set) and confirm low-to-zero false positives. Refine strings and conditions until noise is gone.
6. **Test against variants and edge cases** — other builds of the family, packed vs unpacked, files that share the anchor string. Adjust modifiers (e.g. `wide` for UTF-16, `nocase` only if truly case-insensitive) to stay precise.
7. **Document and ship.** Fill in `meta` with provenance and reference, name the file `*.yar`, and note where it should be run (file scan vs memory scan changes what's reachable — e.g. some strings are only in memory after unpacking).

## Decisions
- If the family has no stable unique string/byte → prefer a *combination* condition (several weaker strings together) over one flaky string; if still nothing, say the family is not YARA-able and report why.
- If a broad regex causes false positives → anchor it (`^`/`$`/`\b`), escape regex-special literals, or replace it with a hex pattern.
- If a rule only matches one build → treat it as a version-specific rule, not a family signature; label it accordingly.
- If the sample is packed and strings only appear after unpacking → write the rule for the unpacked form and document the memory-only constraint.
- If unsure → grill the maintainer.
