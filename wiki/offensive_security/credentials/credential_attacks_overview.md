---
title: "Credential Attacks: Overview"
summary: "A map of the four brute-force sub-techniques and the dumping/stuffing techniques MITRE ATT&CK groups under Credential Access, and how an engagement picks between them."
sensitivity: public
skills:
  - ../../../skills/offensive_security/credentials/password_spray/SKILL.md
  - ../../../skills/offensive_security/credentials/crack_hashes/SKILL.md
  - ../../../skills/offensive_security/credentials/dump_credentials/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Credential Attacks: Overview

> **In short:** Credential attacks either guess a password against a live login (brute forcing, spraying, stuffing), recover one from an already-stolen hash (cracking), or take one that's already written down somewhere on a compromised host (dumping). MITRE ATT&CK groups the first three under one technique, Brute Force, split by *how the guesses are chosen and spread*; the other two sit under separate techniques for *where the credential already exists*.

MITRE ATT&CK's Credential Access tactic covers every way an adversary gets account names and passwords: "Credential Access consists of techniques for stealing credentials like account names and passwords. Techniques used to get credentials include keylogging or credential dumping."[^ta0006] This article maps the subdomain; each named attack gets its own article.

## Brute Force and its sub-techniques

ATT&CK's Brute Force technique is the parent of password guessing, password cracking, password spraying and credential stuffing: "Adversaries may use brute force techniques to gain access to accounts when passwords are unknown or when password hashes are obtained. Without knowledge of the password for an account or set of accounts, an adversary may systematically guess the password using a repetitive or iterative mechanism. Brute forcing passwords can take place via interaction with a service that will check the validity of those credentials or offline against previously acquired credential data, such as password hashes."[^t1110]

| Sub-technique | What's being varied | Article |
|---|---|---|
| Password Guessing (T1110.001) | Many passwords, one account, no prior knowledge of the password | [Brute Forcing](brute_forcing.md) |
| Password Cracking (T1110.002) | Candidate passwords checked offline against a captured hash | [Hash Cracking](hash_cracking.md) |
| Password Spraying (T1110.003) | One password (or a small set), many accounts | [Password Spraying](password_spraying.md) |
| Credential Stuffing (T1110.004) | Breached username/password pairs, replayed against a different service | [Credential Stuffing](credential_stuffing.md) |

The split that matters operationally is *loop order*: guessing and cracking hold the account (or hash) fixed and vary the password; spraying and stuffing hold the password (or pair) fixed-ish and vary the account. That difference is why spraying and stuffing exist at all — ATT&CK's own account-lockout mitigation note applies to both T1110.001 and T1110.003, and a brute-force defense that counts failures per account does nothing to stop an attack that only ever tries one password per account.[^t1110-001]

Brute forcing isn't confined to initial access. ATT&CK notes "[b]rute forcing credentials may take place at various points during a breach."[^t1110] "Adversaries may also combine brute forcing activity with behaviors such as External Remote Services as part of Initial Access."[^t1110]

## Where the password material comes from

The other side of the subdomain doesn't guess at all — it takes a credential that's already sitting somewhere:

- **OS Credential Dumping (T1003).** "Adversaries may attempt to dump credentials to obtain account login and credential material, normally in the form of a hash or a clear text password. Credentials can be obtained from OS caches, memory, or structures."[^t1003] Covered in [credential dumping](credential_dumping.md); the deeper post-compromise harvesting workflow (what's done with the dump once a foothold exists) lives in the `post_exploitation` subdomain.
- **Unsecured Credentials (T1552)** and **Credentials from Password Stores (T1555).** "Adversaries may search compromised systems to find and obtain insecurely stored credentials,"[^t1552] in plaintext files, OS or application-specific repositories, or specialized artifacts such as private keys, and separately "Adversaries may search for common password storage locations to obtain user credentials," including password managers and cloud secrets vaults.[^t1555]

Once a hash (rather than a plaintext password) is recovered by dumping, it's either used directly (pass-the-hash, out of this subdomain's scope) or fed to [hash cracking](hash_cracking.md) to recover the plaintext.

## Wordlists feed almost everything here

Guessing, spraying, stuffing and the dictionary/rule-based modes of cracking all need a candidate list. [Wordlists and rules](wordlists_and_rules.md) covers how a list gets built and tuned, rather than shipping one.

## Further reading

- MITRE ATT&CK, *Brute Force*, T1110: the sub-technique pages themselves carry the clearest primary-source line between the four attacks.
- OWASP Cheat Sheet Series, *Authentication*: the defender's-eye view of the same controls (lockout, MFA, rate limiting) these attacks are run against.

## References

[^ta0006]: MITRE ATT&CK, *Credential Access*, Tactic TA0006, Enterprise. https://attack.mitre.org/tactics/TA0006/ (accessed 2026-12-12).
[^t1110]: MITRE ATT&CK, *Brute Force*, Technique T1110, Enterprise. https://attack.mitre.org/techniques/T1110/ (accessed 2026-12-12).
[^t1110-001]: MITRE ATT&CK, *Brute Force: Password Guessing*, Sub-technique T1110.001, Enterprise, Mitigations: Account Use Policies (M1032). https://attack.mitre.org/techniques/T1110/001/ (accessed 2026-12-12).
[^t1003]: MITRE ATT&CK, *OS Credential Dumping*, Technique T1003, Enterprise. https://attack.mitre.org/techniques/T1003/ (accessed 2026-12-12).
[^t1552]: MITRE ATT&CK, *Unsecured Credentials*, Technique T1552, Enterprise. https://attack.mitre.org/techniques/T1552/ (accessed 2026-12-12).
[^t1555]: MITRE ATT&CK, *Credentials from Password Stores*, Technique T1555, Enterprise. https://attack.mitre.org/techniques/T1555/ (accessed 2026-12-12).
