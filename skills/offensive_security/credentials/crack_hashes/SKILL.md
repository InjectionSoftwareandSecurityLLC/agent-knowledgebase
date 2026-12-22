---
name: crack_hashes
description: >
  Recover plaintext passwords from captured hashes offline, using hashcat or
  John the Ripper in dictionary, mask, or rule-based mode. Use once password
  hashes have been obtained (by dump_credentials or otherwise) and need to
  become usable plaintext credentials.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/credentials/hash_cracking.md
  - ../../../../wiki/offensive_security/credentials/wordlists_and_rules.md
external: []
---

# Crack Hashes

**Use this when:** a password hash (or a set of them) has already been obtained — from [dump_credentials](../dump_credentials/SKILL.md) or supplied by the client — and needs to become a usable plaintext credential.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Cracking a hash has no live target to touch, but the hash itself is the client's data — handling it is still inside scope, not exempt from it.
- Crack on operator-controlled hardware (your own rig, a lab box), never on the compromised target. This is standard practice, not just a performance choice.
- **Never use or show a real hash or a real recovered plaintext anywhere outside the engagement's own report and workspace.** No example in documentation, no demo, ever uses a real credential — generate a throwaway test string and hash it fresh if a worked example is needed.
- Identify the hash algorithm and whether it's salted before picking an attack mode; the algorithm sets the per-guess cost, not the hash's bit length.
- Treat recovered plaintext as the client's sensitive data under the engagement's data-handling terms; don't test it against other services beyond what scope allows — that needs its own authorization.

## Steps
1. Identify the hash type (algorithm, iteration count if known, presence of a salt). Misidentifying the type wastes the whole run.
2. Pick an attack mode to match what's known about the password policy and the hash's cost: dictionary (`-a 0`) for a reference or generated wordlist (see [generate_wordlist](../generate_wordlist/SKILL.md)); mask/brute-force (`-a 3`) when the character set and length are known or assumed; hybrid (`-a 6`/`-a 7`) to combine a wordlist with a mask; rule-based (`-r`) layered on any of the above to multiply a small base list.
3. Run hashcat or John the Ripper against the hash file on operator-controlled hardware, matching GPU/CPU resources to the hash's cost (cheap unsalted hashes benefit heavily from GPU throughput; deliberately slow hashes much less so).
4. Track progress via the tool's own status output (hashcat: Status, Time.Estimated, Guess.Base/Guess.Mod; John: `--status`) rather than guessing completion.
5. On a crack, verify the recovered plaintext actually authenticates before reporting it as valid — a hash collision or tool error can produce a false positive.
6. Record the finding (hash source, algorithm, time/compute to crack, recovered credential) in the engagement's evidence per the engagement's data-handling terms; hand usable credentials to the next authorized step, not test them on your own initiative.

## Decisions
- If the hash type can't be identified → don't guess and burn compute; check the source (dump tool, database schema, documentation) first.
- If the hash turns out to be salted and slow (bcrypt/scrypt/Argon2/high-iteration PBKDF2) → set expectations with the client that a small number of targeted guesses, not an exhaustive run, is what's realistic; report the algorithm choice as a positive finding either way.
- If a crack would take longer than the engagement window allows → report the hash as "not cracked within the test window" rather than running past the engagement's end date.
- If unsure → grill the maintainer.
