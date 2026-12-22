---
title: Infrastructure Automation for Operations
summary: "Why red teams script disposable operator infrastructure instead of building it by hand, where it maps in MITRE ATT&CK Resource Development, and how automation changes both clean-up and the artifacts a defender can hunt."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/automate_infrastructure/SKILL.md
external:
  - path: ../../engineering/infrastructure/README.md
    by: author
    summary: >
      The engineering domain's infrastructure wiki, covering infrastructure-as-code,
      provisioning and configuration management as general method. This page relies
      on it for the "how" and keeps only the offensive framing here.
last_verified: 2026-12-12
---

# Infrastructure Automation for Operations

> **In short:** Operators script their infrastructure — servers, redirectors, domains, listeners — so a full set can be stood up and destroyed on command rather than clicked together by hand. In MITRE ATT&CK terms this is Resource Development: acquiring (T1583) or compromising (T1584) infrastructure and staging capabilities on it (T1608). Automation makes clean-up a command and keeps builds consistent, but consistency cuts both ways: scripted infrastructure is *repeatable*, and repeatable things are fingerprintable. The engineering method for the automation itself lives in the engineering domain; this page keeps the offensive and defensive framing.

Manual server setup does not survive a real engagement. Infrastructure gets burned and must be replaced mid-operation; a tier of redirectors has to match a tier of servers; everything has to come down cleanly at the end so nothing of the client's is left exposed. Scripting it — infrastructure as code plus configuration management — turns each of those from a careful manual chore into a reproducible operation. The maintainer's book *Red Team Engineering* makes the point directly, telling readers to "Abandon manual server setups for reproducible, disposable infrastructure."[^book]

## Where it maps in ATT&CK

Automation serves the Resource Development tactic (TA0042): building the resources an operation runs on before and during the engagement.[^ta0042]

- **Acquire Infrastructure (T1583):** buying or renting servers, domains and web services. ATT&CK notes cloud infrastructure makes it "easier for adversaries to rapidly provision, modify, and shut down their infrastructure" — the exact property automation exploits.[^t1583vps]
- **Compromise Infrastructure (T1584):** using third-party infrastructure the adversary does not own. Red teams generally stay in the acquire lane; compromise is noted for completeness and because emulation of a specific threat actor may call for it under scope.[^t1584]
- **Stage Capabilities (T1608):** once built, the operator stages payloads and tools "on infrastructure under their control," ready for the implant to fetch ([staging and delivery servers](staging_and_delivery_servers.md)).[^t1608]

## The tools, by purpose

- **`terraform-offsec`** holds Terraform configurations for offensive security tooling.[^terraform] Infrastructure-as-code defines servers, networks and their relationships in files that can be applied to build a whole operation and destroyed to remove it — which is what makes disposability real rather than aspirational.
- **`BadSalt`** provides stagers and setup scripts that configure SaltStack as C2.[^badsalt] Here configuration management plays two roles at once: it is the *method* for pushing a consistent build onto many hosts, and in this repurposed form it is itself the C2 channel ([C2 frameworks](c2_frameworks.md)). The management-tool-as-C2 pattern is why defenders treat an unexpected configuration-management master as a serious finding.

The general engineering practice behind both — writing, applying and tearing down infrastructure as code, and managing configuration at scale — is not security-specific. It is documented under the engineering domain's [infrastructure](../../engineering/infrastructure/README.md) area, and the paired skill [automate infrastructure](../../../skills/offensive_security/c2_and_infrastructure/automate_infrastructure/SKILL.md) points there for the mechanics rather than repeating them.

## What automation gives a defender

Automation is an opsec win and an opsec risk at once:

- **Consistency is a fingerprint.** A script that provisions every server the same way produces servers that answer the same way — the same TLS stack (hence the same JARM hash), the same open ports, the same default pages. ATT&CK's detection note for acquired infrastructure is built on this: internet scans can discover adversary infrastructure by "looking for identifiable patterns such as services listening, certificates in use, SSL/TLS negotiation features, or other response artifacts."[^t1583det] A fleet built from one template is a fleet with one fingerprint.
- **Reuse across engagements leaks linkage.** The same template, certificate source or naming scheme reused job-to-job lets a defender or threat-intel team tie infrastructure together. Per-engagement variation is the countermeasure ([c2 opsec](c2_opsec.md)).
- **Disposability aids the client, too.** Clean, scripted teardown means the engagement can hand the client an exact inventory of what existed and when — which supports deconfliction and the detections the client is meant to take away ([operational security](../methodology/operational_security.md)).

The engagement value is to document the template: what every scripted host had in common, so the client can turn that commonality into a detection rule rather than chasing each host separately.

## Further reading

- MITRE ATT&CK, *Resource Development* (TA0042) and *Acquire Infrastructure* (T1583): the tactic and technique this automation serves.
- Engineering domain, [infrastructure](../../engineering/infrastructure/README.md): the general infrastructure-as-code and configuration-management method.

## References

[^book]: Casey Erdmann, *Red Team Engineering: The Art of Building Offensive Tools and Infrastructure*, No Starch Press, March 2026 (publisher's description). https://nostarch.com/red-team (accessed 2026-12-12).
[^ta0042]: MITRE, *Resource Development*, MITRE ATT&CK, Tactic TA0042. https://attack.mitre.org/tactics/TA0042/ (accessed 2026-12-12).
[^t1583vps]: MITRE, *Acquire Infrastructure: Virtual Private Server*, MITRE ATT&CK, T1583.003. https://attack.mitre.org/techniques/T1583/003/ (accessed 2026-12-12).
[^t1584]: MITRE, *Compromise Infrastructure*, MITRE ATT&CK, T1584. https://attack.mitre.org/techniques/T1584/ (accessed 2026-12-12).
[^t1608]: MITRE, *Stage Capabilities*, MITRE ATT&CK, T1608. https://attack.mitre.org/techniques/T1608/ (accessed 2026-12-12).
[^terraform]: Injection Software and Security LLC, *terraform-offsec* ("Terraform Configurations for Offensive Security tooling"), GitHub (repository description). https://github.com/InjectionSoftwareandSecurityLLC/terraform-offsec (accessed 2026-12-12).
[^badsalt]: 3ndG4me, *BadSalt* ("A repo containing some stagers and setup scripts for configuring Salt Stack to be a "bad"-ass C2"), GitHub (repository description). https://github.com/3ndG4me/BadSalt (accessed 2026-12-12).
[^t1583det]: MITRE, *Acquire Infrastructure*, MITRE ATT&CK, T1583, Detection. https://attack.mitre.org/techniques/T1583/ (accessed 2026-12-12).
