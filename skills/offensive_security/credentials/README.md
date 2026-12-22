---
sensitivity: public
---

# Credentials

Procedures for attacking accounts and passwords directly on an authorized engagement: building a wordlist, running a paced spray, cracking a captured hash, and gathering credential material already on a compromised host.

| Skill | What it's for |
|---|---|
| [generate_wordlist](generate_wordlist/SKILL.md) | Build a candidate password or username list — generated, reference, or assembled. |
| [password_spray](password_spray/SKILL.md) | Run a lockout-paced password spray with `spray_wrapper`. |
| [crack_hashes](crack_hashes/SKILL.md) | Recover plaintext from a captured hash with hashcat or John the Ripper. |
| [dump_credentials](dump_credentials/SKILL.md) | Gather credential material already present on a compromised host. |

Background for this subdomain is in its [wiki](../../../wiki/offensive_security/credentials/README.md).
