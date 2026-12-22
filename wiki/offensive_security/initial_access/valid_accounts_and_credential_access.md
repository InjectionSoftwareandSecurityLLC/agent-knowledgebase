---
title: Valid Accounts and Credential Access
summary: Using a credential that's already valid — default, local, domain, or cloud — as an initial-access vector, and why this path is harder to detect than any exploit.
sensitivity: public
skills:
  - ../../../skills/offensive_security/initial_access/gain_external_foothold/SKILL.md
external: []
last_verified: 2026-12-12
---

# Valid Accounts and Credential Access

> **In short:** Valid Accounts is the initial-access vector that uses a credential rather than a bug: a default password never changed, a local or domain account reused across systems, or a cloud account reached from outside. MITRE ATT&CK tracks it across four tactics at once — Initial Access, Persistence, Privilege Escalation and Stealth — because the same working credential serves all four without the operator ever running an exploit.[^t1078]

Where the credential itself comes from is a separate question, covered by the *credentials* subdomain's techniques (password spraying, brute forcing, credential stuffing, hash cracking, credential dumping) once that subdomain lands in this knowledgebase. This article covers what a credential, once obtained, is worth as a way in.

## Why this vector is different

ATT&CK's description makes the operational point directly: "Compromised credentials may be used to bypass access controls placed on various resources on systems within the network and may even be used for persistent access to remote systems and externally available services, such as VPNs, Outlook Web Access, network devices, and remote desktop."[^t1078] And the detection point that follows from it: "Adversaries may choose not to use malware or tools in conjunction with the legitimate access those credentials provide to make it harder to detect their presence."[^t1078] A phishing payload or an exploit leaves an artifact — a file, a crash, a process. A login with a real username and password looks, to most logging, like a user logging in.

ATT&CK also flags a specific pattern worth checking for on any engagement: dormant accounts. "In some cases, adversaries may abuse inactive accounts: for example, those belonging to individuals who are no longer part of an organization. Using these accounts may allow the adversary to evade detection, as the original account user will not be present to identify any anomalous activity taking place on their account."[^t1078]

## Which account type, and why it matters

| Sub-technique | What it is | Where it tends to come from |
|---|---|---|
| Default accounts (T1078.001) | Built into an OS or device out of the box — Guest/Administrator on Windows, root on AWS or ESXi, a Kubernetes default service account[^t1078-001] | Never changed after setup; or newly created by an integration the operator didn't expect, such as the `vpxuser` account ESXi creates when joined to a vCenter server[^t1078-001] |
| Local accounts (T1078.003) | Configured by the organization for a single system or service[^t1078-003] | Password reuse across machines, or credential dumping on one host that yields a password good on others[^t1078-003] |
| Domain and cloud accounts (T1078.002, T1078.004) | Managed centrally (Active Directory; a cloud provider or SaaS identity) | Phishing, spraying, or a breach elsewhere that reused the same password |

The practical reason to track the type separately: a default account check is a configuration audit (did they change it?), while a domain or cloud account check is a credential-strength and reuse question — they call for different recommendations in the report.

## Default-credential and leaked-key access as an external foothold

ATT&CK notes a second route into the same category beside password guessing or dumping: "adversaries may also utilize publicly disclosed or stolen Private Keys or credential materials to legitimately connect to remote environments via Remote Services."[^t1078-001] This is the same External Remote Services door covered in [exploiting_external_services](exploiting_external_services.md), reached with a key or credential instead of an exploit — an appliance shipped with a default username and password combination is, as ATT&CK puts it, "a serious threat to organizations that do not change it post installation, as they are easy targets for an adversary."[^t1078-001]

## Handoff

A valid-account login is itself the foothold: no payload needs to call back out, because the operator already has a usable session. What's done with that session — further enumeration, lateral movement, persistence — belongs to the *post_exploitation* subdomain once it lands.

## References

[^t1078]: MITRE ATT&CK, *Valid Accounts*, Technique T1078, Enterprise. https://attack.mitre.org/techniques/T1078/ (accessed 2026-12-12).
[^t1078-001]: MITRE ATT&CK, *Valid Accounts: Default Accounts*, Sub-technique T1078.001, Enterprise. https://attack.mitre.org/techniques/T1078/001/ (accessed 2026-12-12).
[^t1078-003]: MITRE ATT&CK, *Valid Accounts: Local Accounts*, Sub-technique T1078.003, Enterprise. https://attack.mitre.org/techniques/T1078/003/ (accessed 2026-12-12).
