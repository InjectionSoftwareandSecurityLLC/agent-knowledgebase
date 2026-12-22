---
title: C2 Frameworks
summary: "What a C2 framework is, the common shape every framework shares, a purpose-level look at several public examples, and the detection each kind invites — TLS/JARM fingerprinting, known default profiles and traffic analysis."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/stand_up_c2/SKILL.md
  - ../../../skills/offensive_security/c2_and_infrastructure/harden_c2_opsec/SKILL.md
external: []
last_verified: 2026-12-12
---

# C2 Frameworks

> **In short:** A C2 framework is the operator software that ties implants, listeners and tasking together. Whatever the brand, they share a shape — a server, one or more listeners speaking common protocols, and implants that beacon back — and that shared shape is exactly what makes them detectable. Defenders fingerprint the server's TLS stack (JARM), recognise a framework's default traffic profile, and watch for the beacon rhythm underneath the protocol. This page describes the landscape by purpose and pairs each kind with the detection it invites; it is not a guide to running or tuning any of them.

A framework exists so an operator does not rebuild a team-server, a tasking queue and half a dozen protocol handlers on every job. ATT&CK groups the relevant behaviors under the Command and Control tactic, and MITRE lists adversary emulation and red teaming as a use case of ATT&CK itself.[^attack] The point of knowing frameworks as a red teamer is not to collect tools; it is to know what each one looks like to a defender, so the engagement can prove whether the client would have seen it.

## The common shape

Strip the branding away and nearly every framework has the same parts:

- **A server / team-server** the operators drive, often multi-operator.
- **Listeners** that accept implant check-ins over common protocols — most often HTTP/HTTPS, sometimes DNS or raw TCP. ATT&CK's Application Layer Protocol technique notes adversaries abuse protocols such as HTTP/S to communicate while "mimicking normal, expected traffic."[^t1071web]
- **Implants / beacons** that call back on a schedule ([beacons and implant comms](beacons_and_implant_comms.md)).
- **Profiles** that shape how the traffic looks — URIs, headers, certificates, jitter.

Because the parts are standard, so are the *defaults*. A framework shipped with a default TLS certificate, default HTTP headers or a default malleable profile is one every defender's tooling has already seen. The single most important opsec fact about frameworks is that their out-of-the-box configuration is a signature.

## A purpose-level landscape

The examples below are named by purpose only. Several are the maintainer's own public tools; naming them is not an endorsement to run them unmodified, and none of their code is reproduced here.

| Tool (by purpose) | What it is | Detection it invites |
|---|---|---|
| `lupo` | A modular C2 server with HTTP/HTTPS/TCP/DNS listeners and multi-operator support.[^lupo] | Listener fingerprinting (JARM on the TLS listeners; DNS-tunnel heuristics on the DNS listener); default profile recognition; beacon-rhythm analysis. |
| `sliver` | A fork of a widely used open-source implant framework.[^sliver] | Public frameworks have published JARM/JA3S signatures and default certificates; a fork inherits them unless deliberately changed, so known-signature matching is the first catch. |
| `AgentSmith` | A Go C2 proof-of-concept that issues tasking over web and social-media platforms and pastes results to a paste site.[^agentsmith] | Web-service C2 analysis: traffic to a legitimate platform that is unusual *for this host*, plus the paste-site egress as an exfiltration tell ([staging and delivery servers](staging_and_delivery_servers.md)). |
| `BadSalt` | A configuration-management platform (SaltStack) repurposed as C2.[^badsalt] | Its own management protocol on its own ports is loud where SaltStack is not expected; where it is expected, it looks like administration — so the tell is a Salt master in an unexpected place or talking to unexpected minions ([infrastructure automation](infrastructure_automation.md)). |

Two patterns run through the table. Tools that ride **legitimate web and social-media services** (AgentSmith, and ATT&CK's Web Service technique generally) buy cover because hosts already talk to those services, and the providers use SSL/TLS, which ATT&CK notes gives "an added level of protection."[^t1102] Tools that **repurpose administrative software** (BadSalt) blend into environments where that software belongs and stand out sharply where it does not.

## The detection each kind invites

### TLS / JARM fingerprinting

A C2 server terminates TLS like any server, and its TLS stack answers handshakes in a repeatable way. JARM, an "active Transport Layer Security (TLS) server fingerprinting tool,"[^jarm] sends crafted Client Hello packets and hashes the responses; its authors note that malware C2 and malicious servers are "configured by their creators like any other server and then deployed across their fleet," and "therefore tend to produce unique JARM fingerprints."[^jarmmal] A defender (or an internet-wide scanner) can therefore flag a server by its JARM hash before any implant talks to it. ATT&CK's own detection note for acquired infrastructure says internet scans "may help proactively discover adversary acquired infrastructure" by looking for "certificates in use, SSL/TLS negotiation features, or other response artifacts associated with adversary C2 software."[^t1583det] This is the single strongest reason a framework's defaults must never survive to an engagement.

### Known default profiles

Every framework ships traffic defaults: URI paths, header orders, user-agent strings, response bodies, cookie formats. Signature-based network defenses are built from exactly these. ATT&CK notes that network intrusion detection and prevention systems "that use network signatures to identify traffic for specific adversary malware can be used to mitigate activity at the network level."[^t1071ips] A default profile is a published signature; a custom profile is the operator's work to avoid matching one.

### Traffic analysis

Even a perfectly disguised protocol leaves a *behavioral* signature. The implant still beacons — often at a regular interval, to a single destination, in small request/response pairs. Analysts find C2 by the shape of the conversation rather than its content: periodicity, byte-count regularity, a destination no other host contacts, a long-lived low-volume flow. These signals survive encryption, which is why [beacons and implant comms](beacons_and_implant_comms.md) treats jitter and traffic patterning as first-class.

## Perspectives

There is a genuine trade-off, acknowledged across the field, between *blending* and *uniqueness*. Riding a popular web service (as AgentSmith does) hides a channel in expected noise but puts the operator at the mercy of the provider's own abuse detection and logging. Running a dedicated server gives full control but creates a unique, scannable endpoint. Repurposing admin software (BadSalt) blends perfectly in the right environment and not at all in the wrong one. No choice is strictly safer; each trades one class of detection for another, and the engagement value is in documenting which class the client could actually see.

## Further reading

- MITRE ATT&CK, *Application Layer Protocol* (T1071) and *Web Service* (T1102): the techniques the listeners above implement.
- Salesforce, *jarm*: the TLS-fingerprinting method behind server-side detection.
- [C2 opsec](c2_opsec.md): how to keep a framework from giving itself away.

## References

[^attack]: MITRE, *Get Started*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/ (accessed 2026-12-12).
[^t1071web]: MITRE, *Application Layer Protocol: Web Protocols*, MITRE ATT&CK, T1071.001. https://attack.mitre.org/techniques/T1071/001/ (accessed 2026-12-12).
[^lupo]: Injection Software and Security LLC, *lupo* ("Modular C2 server to tame your pack of wolves"), GitHub (repository description). https://github.com/InjectionSoftwareandSecurityLLC/lupo (accessed 2026-12-12).
[^sliver]: 3ndG4me, *sliver* ("Implant framework"), GitHub (repository description, a fork). https://github.com/3ndG4me/sliver (accessed 2026-12-12).
[^agentsmith]: 3ndG4me, *AgentSmith* ("Golang C2 Agent PoC utilizing web and social media paltforms to issue command and control and pasting results to PasteBin"), GitHub (repository description). https://github.com/3ndG4me/AgentSmith (accessed 2026-12-12).
[^badsalt]: 3ndG4me, *BadSalt* ("A repo containing some stagers and setup scripts for configuring Salt Stack to be a "bad"-ass C2"), GitHub (repository description). https://github.com/3ndG4me/BadSalt (accessed 2026-12-12).
[^t1102]: MITRE, *Web Service*, MITRE ATT&CK, T1102. https://attack.mitre.org/techniques/T1102/ (accessed 2026-12-12).
[^jarm]: Salesforce, *jarm*, GitHub. https://github.com/salesforce/jarm (accessed 2026-12-12).
[^jarmmal]: Salesforce, *jarm*, GitHub, section How JARM Can Be Used to Identify Malicious Servers. https://github.com/salesforce/jarm (accessed 2026-12-12).
[^t1583det]: MITRE, *Acquire Infrastructure*, MITRE ATT&CK, T1583, Detection. https://attack.mitre.org/techniques/T1583/ (accessed 2026-12-12).
[^t1071ips]: MITRE, *Application Layer Protocol*, MITRE ATT&CK, T1071, Mitigation M1031 Network Intrusion Prevention. https://attack.mitre.org/techniques/T1071/ (accessed 2026-12-12).
