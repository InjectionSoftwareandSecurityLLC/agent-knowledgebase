---
title: "Hash Cracking"
summary: "Recovering a plaintext password from a captured hash offline: hash types and salting, dictionary vs mask vs rule-based attacks, and why GPUs change what's crackable — with no real hashes shown."
sensitivity: public
skills:
  - ../../../skills/offensive_security/credentials/crack_hashes/SKILL.md
external:
  - path: ../../engineering/secure_coding/password_storage_and_login.md
    by: author
    summary: >
      Defensive guidance on storing credentials (slow hashing with Argon2id
      and its alternatives, salting, NIST rules), for the builder's side of
      the hash-strength finding this article covers from the attacker's side.
last_verified: "2026-12-12"
---

# Hash Cracking

> **In short:** Password cracking recovers a plaintext password from a hash that's already been obtained (by [dumping](credential_dumping.md) or elsewhere), by hashing candidate passwords with the same algorithm and comparing. Nothing is logged in to, so there's no lockout; the limit is compute. The method — dictionary, mask (brute-force by character set), rule-mutated dictionary, or a trained model over likely candidates — depends on what's known about the password policy and how the hashes were produced.

ATT&CK frames cracking as the step that follows dumping: "Adversaries may use password cracking to attempt to recover usable credentials, such as plaintext passwords, when credential material such as password hashes are obtained."[^t1110-002] And: "Techniques to systematically guess the passwords used to compute hashes are available, or the adversary may use a pre-computed rainbow table to crack hashes. Cracking hashes is usually done on adversary-controlled systems outside of the target network."[^t1110-002] That's the key operational difference from every other attack in this subdomain: there's no live endpoint, so there's no account lockout to manage, only time and compute.

## What a cracking tool is actually doing

A tool like hashcat — "the world's fastest and most advanced password recovery tool"[^hashcat-desc] — takes candidate passwords from an input source, hashes each one with the target's algorithm, and compares the result to the stored hash. Its documented attack modes are the input sources, not different cracking engines:

| Mode | Candidates come from |
|---|---|
| Dictionary attack (`-a 0`) | A wordlist, tried as-is |
| Combinator attack (`-a 1`) | Two wordlists concatenated word-by-word |
| Brute-force / Mask attack (`-a 3`) | Every combination of a defined character set and length |
| PCFG attack (`-a 4`) | "a trained grammar makes the candidates, most likely first" |
| Hybrid attack (`-a 6`/`-a 7`/`-a 12`) | A wordlist combined with a mask |
| Rule-based attack (`-r`) | Any of the above, with each candidate mutated by a rule set first — "works with every attack mode" |

(Quoted descriptions from hashcat's own wiki.[^hashcat-modes])

**Rules** turn one wordlist into many effective candidates without writing them all out: a rule might capitalize the first letter, append a digit, or substitute `a`→`4`, and hashcat or John the Ripper applies the whole rule set to every word in the list during the run. John the Ripper's own documentation shows the same idea from its side: "[t]o run John, you need to supply it with some password files and optionally specify a cracking mode, like this, using the default order of modes."[^jtr-readme] And: "to restrict it to the wordlist mode only, but permitting the use of word mangling rules: `john --wordlist=password.lst --rules passwd`."[^jtr-readme] This is also why [wordlists and rules](wordlists_and_rules.md) treats rule generation as the leverage point, not list size alone — a modest wordlist plus a good rule set often beats a huge unmutated one.

## Hash types and why they change the cost

Not all hashes cost the same to crack, and the difference isn't abstract:

- **Unsalted, fast hashes** (a bare MD5 or SHA-1 of a password with nothing else mixed in) let an attacker precompute candidates once and reuse the table against any dump using the same algorithm — the premise behind a rainbow table, which ATT&CK's cracking page names directly as an option alongside systematic guessing.[^t1110-002]
- **Salted hashes** (a per-account random value mixed in before hashing) defeat precomputation: the same password produces a different hash per account, so each one has to be attacked on its own.
- **Deliberately slow hashes** (bcrypt, scrypt, Argon2, PBKDF2 with a high iteration count) are designed to make each guess expensive, which is the actual lever against brute-forcing a hash — not the hash's bit length.

A GPU cracking rig's advantage is throughput on cheap, parallelizable hash functions; it buys comparatively little against a well-tuned slow hash, because the algorithm itself, not the hardware, sets the per-guess cost. This is why a finding about weak hashing in a web application belongs with [password storage and login](../../engineering/secure_coding/password_storage_and_login.md) on the defensive side, while *this* article covers only the offensive technique of cracking whatever was recovered.

## What never goes in this article

No real hash values, no cracked plaintexts, no excerpt of a real breach corpus. Everything above is method: the attack modes, the mutation idea, and the cost model. A lab demonstration uses hashes generated from throwaway test strings created for that purpose, never anything resembling a real credential.

## References

[^t1110-002]: MITRE ATT&CK, *Brute Force: Password Cracking*, Sub-technique T1110.002, Enterprise. https://attack.mitre.org/techniques/T1110/002/ (accessed 2026-12-12).
[^hashcat-desc]: hashcat project, *hashcat*, hashcat wiki, section Description. https://hashcat.net/wiki/doku.php?id=hashcat (accessed 2026-12-12).
[^hashcat-modes]: hashcat project, *hashcat*, hashcat wiki, section Supported attack modes. https://hashcat.net/wiki/doku.php?id=hashcat (accessed 2026-12-12).
[^jtr-readme]: Openwall, *John the Ripper* (jumbo), README, section "How to use.". https://github.com/openwall/john/blob/bleeding-jumbo/README.md (accessed 2026-12-12).
