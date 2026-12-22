---
title: "Credential Dumping"
summary: "Gathering credential material that's already present on a compromised host — OS caches, memory, insecurely stored files, and password-store artifacts — once an engagement already has a foothold."
sensitivity: public
skills:
  - ../../../skills/offensive_security/credentials/dump_credentials/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Credential Dumping

> **In short:** Credential dumping takes credential material that already exists on a system an engagement has a foothold on, rather than guessing or cracking anything. ATT&CK splits it into three techniques by *where* the material lives: OS caches and memory structures, files or repositories where it was stored insecurely, and dedicated password stores. This article covers gathering it; what's done with it afterward (lateral movement, further harvesting at scale) is the `post_exploitation` subdomain, built in a later wave.

This technique only applies **after** initial access — it assumes a foothold already exists on the target host, which is why it sits downstream of everything else in this subdomain in an engagement's lifecycle, even though ATT&CK groups it under the same Credential Access tactic.

## OS Credential Dumping (T1003)

ATT&CK's broadest statement of the technique: "Adversaries may attempt to dump credentials to obtain account login and credential material, normally in the form of a hash or a clear text password. Credentials can be obtained from OS caches, memory, or structures."[^t1003] It explicitly flags the dual-use nature of the tooling involved: "Several of the tools mentioned in associated sub-techniques may be used by both adversaries and professional security testers. Additional custom tools likely exist as well."[^t1003] Named examples of where this material lives on a Windows host include LSASS process memory and the SAM registry hive, and on Linux/Unix `/etc/passwd` and `/etc/shadow`.[^t1003] Recovered material is often a hash rather than plaintext, which is exactly the handoff into [hash cracking](hash_cracking.md).

## Unsecured Credentials (T1552)

A narrower, lower-tech case: credentials left in plaintext somewhere a user or administrator put them, not in a structured credential store at all. "Adversaries may search compromised systems to find and obtain insecurely stored credentials. These credentials can be stored and/or misplaced in many locations on a system, including plaintext files (e.g. Shell History), operating system or application-specific repositories (e.g. Credentials in Registry), or other specialized files/artifacts (e.g. Private Keys)."[^t1552] This is the shell-history password, the API key committed to a config file, or the private key left in a home directory — opportunistic finds rather than a targeted extraction from a known store.

## Credentials from Password Stores (T1555)

The structured case: applications built specifically to hold credentials. "Adversaries may search for common password storage locations to obtain user credentials. Passwords are stored in several places on a system, depending on the operating system or application holding the credentials. There are also specific applications and services that store passwords to make them easier for users to manage and maintain, such as password managers and cloud secrets vaults."[^t1555] Browser-saved passwords are their own named sub-technique within this group, reflecting how common that single source is in practice.[^t1555-003]

## Why this feeds the rest of the subdomain

Credential dumping is a source, not an endpoint. What comes out of it routes directly into the other articles here:

- A hash → [hash cracking](hash_cracking.md), to recover a usable plaintext.
- A valid plaintext credential for one service → tested for reuse elsewhere, which is [credential stuffing](credential_stuffing.md)'s premise if the reuse crosses a service boundary the engagement is also scoped to test.
- A username pattern or password-policy hint found in a dump → feeds back into tuning a [spray](password_spraying.md) list for other accounts on the same system or domain.

## Scope and handling

Gathering credentials this way only happens within the engagement's written authorization and scope — see [work_within_scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md) — and whatever is recovered is handled as the client's sensitive data under the engagement's data-handling terms, the same rule that governs captured phishing credentials. Deeper post-compromise work with dumped material — using it to move laterally, harvesting it at scale across many hosts, or persisting access with it — is out of this article's scope and lives in the `post_exploitation` subdomain, not yet built as of this wave.

## References

[^t1003]: MITRE ATT&CK, *OS Credential Dumping*, Technique T1003, Enterprise. https://attack.mitre.org/techniques/T1003/ (accessed 2026-12-12).
[^t1552]: MITRE ATT&CK, *Unsecured Credentials*, Technique T1552, Enterprise. https://attack.mitre.org/techniques/T1552/ (accessed 2026-12-12).
[^t1555]: MITRE ATT&CK, *Credentials from Password Stores*, Technique T1555, Enterprise. https://attack.mitre.org/techniques/T1555/ (accessed 2026-12-12).
[^t1555-003]: MITRE ATT&CK, *Credentials from Password Stores: Credentials from Web Browsers*, Sub-technique T1555.003, Enterprise. https://attack.mitre.org/techniques/T1555/003/ (accessed 2026-12-12).
