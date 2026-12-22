---
sensitivity: public
---

# Credentials

The technology-layer subdomain for attacking accounts and passwords directly: guessing them against a live login, replaying breached pairs, cracking a captured hash offline, and gathering whatever credential material is already sitting on a compromised host. Covers method and tooling only — never real breach data or an actual secret list.

| Article | What it's for |
|---|---|
| [Credential Attacks: Overview](credential_attacks_overview.md) | A map of the four Brute Force sub-techniques plus dumping, and how an engagement picks between them. |
| [Password Spraying](password_spraying.md) | One password against many accounts, pacing against lockout, and `3ndG4me`'s `spray_wrapper`. |
| [Brute Forcing](brute_forcing.md) | Many passwords against one account, and account-lockout/rate-limit awareness. |
| [Credential Stuffing](credential_stuffing.md) | Replaying breached username/password pairs against a different service. |
| [Hash Cracking](hash_cracking.md) | Recovering a plaintext from a captured hash offline: hash types, GPU throughput, and rules. |
| [Wordlists and Rules](wordlists_and_rules.md) | Generating, assembling and mutating candidate lists — `spraygen`, `MegaList`, `KaliLists`. |
| [Credential Dumping](credential_dumping.md) | Gathering credential material already on a compromised host, post-foothold. |

Practical instructions for this subdomain are in its [skills](../../../skills/offensive_security/credentials/README.md).
