---
title: Command and Control Concepts
summary: "What command and control is in a red-team operation, the operator-and-implant model it rests on, where it sits in MITRE ATT&CK, and why defenders treat the channel as the richest place to catch an intrusion."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/stand_up_c2/SKILL.md
external: []
last_verified: 2026-12-12
---

# Command and Control Concepts

> **In short:** Command and control (C2) is how an operator keeps talking to the systems they have compromised. MITRE ATT&CK makes it a tactic of its own (TA0011) and puts the infrastructure that supports it under Resource Development (TA0042). For a defender the channel is a gift: every compromised host has to reach back out, and that outbound conversation is the signal a blue team hunts for. This page gives the shared model and the ATT&CK coordinates the rest of this subdomain builds on.

Command and control is the part of an engagement where a foothold becomes a sustained operation. Once an implant runs on a target, the operator needs a reliable, low-signal way to send it instructions and receive results. MITRE ATT&CK defines the Command and Control tactic (TA0011) as the adversary trying "to communicate with compromised systems to control them," and notes that "Adversaries commonly attempt to mimic normal, expected traffic to avoid detection."[^ta0011] That one sentence contains both the offensive goal and the defensive opportunity, and it frames everything below.

## The operator-and-implant model

Three roles make up a C2 relationship:

- **The implant** (also called an agent, beacon or RAT) runs on the compromised host. It does not usually sit and wait for connections; it *calls back out* to the operator's infrastructure on a schedule, because outbound connections survive firewalls and NAT far better than inbound ones.
- **The listener / C2 server** is the operator-side service the implant checks in with. It queues tasks for the implant and stores results.
- **The operator** drives the server, issuing tasks and reading output, often through a team-server that several operators share.

Between the implant and the server sits the **channel**: the protocol and path the two use to talk. The channel is almost always chosen to look like something a defender expects to see leaving the network — web traffic, DNS, a popular cloud service — rather than a raw connection to an unfamiliar address. The techniques for doing that are catalogued across the ATT&CK Command and Control tactic and covered in [beacons and implant comms](beacons_and_implant_comms.md) and [C2 frameworks](c2_frameworks.md).

## Where C2 sits in ATT&CK

Two tactics bound this subdomain, and keeping them apart matters for both planning and detection:

- **Command and Control (TA0011)** is the *behavior on the wire* once hosts are compromised: the protocols, encoding, proxying and fallback that carry operator traffic. Its techniques are the ones a network defender can observe.[^ta0011]
- **Resource Development (TA0042)** is the *infrastructure and capability built beforehand*. ATT&CK describes it as the adversary trying "to establish resources they can use to support operations," including "creating, purchasing, or compromising/stealing" infrastructure, accounts and capabilities, and it explicitly names "using purchased domains to support Command and Control" as an example.[^ta0042] This is where domains, servers, redirectors, certificates and staged payloads come from.

The split is practical. A defender watching the network sees TA0011; a defender (or threat-intel team) scanning the internet, watching certificate logs and tracking domain registrations is attacking TA0042 — the operator's infrastructure — often before the implant ever runs. A red team that understands both knows which of its choices will show up in traffic and which will show up in an external scan.

## The defender's view

The reason C2 is worth a subdomain of its own is that it is the stage where offense is most exposed. A few principles recur throughout ATT&CK's Command and Control techniques and drive the detection notes on every page here:

- **Everything calls home.** A compromised host that never communicates is of no use to an operator, so there is always traffic to find. The defender's job is to separate it from legitimate noise.
- **Blending is the whole game.** Because adversaries mimic expected traffic,[^ta0011] detection rarely comes from a single malicious packet. It comes from *anomaly*: a beacon's regular rhythm, a protocol used in an unusual way, a destination no one else in the environment talks to, a TLS configuration that does not match the brand it claims.
- **Infrastructure is reusable and therefore fingerprintable.** Operators who stand up servers "like any other server" and deploy them across a fleet produce repeatable artifacts a defender can hunt — a point the TLS-fingerprinting tool JARM was built on ([C2 frameworks](c2_frameworks.md)).[^jarm]

The engagement value of this is direct: a red team that documents how its C2 could have been caught — the beacon interval, the JARM hash of its listener, the newly registered domain, the redirector that forwarded blindly — hands the client a set of concrete detections. That is the posture the paired skill [stand up C2](../../../skills/offensive_security/c2_and_infrastructure/stand_up_c2/SKILL.md) takes: operate so the test produces detections the client can use, not just access.

## Further reading

- MITRE ATT&CK, *Command and Control* (TA0011) and *Resource Development* (TA0042): the authoritative technique lists this subdomain maps to.
- [C2 frameworks](c2_frameworks.md): the landscape of operator software and the detection each kind invites.
- [C2 opsec](c2_opsec.md): the same material framed around what gives infrastructure away.

## References

[^ta0011]: MITRE, *Command and Control*, MITRE ATT&CK, Tactic TA0011. https://attack.mitre.org/tactics/TA0011/ (accessed 2026-12-12).
[^ta0042]: MITRE, *Resource Development*, MITRE ATT&CK, Tactic TA0042. https://attack.mitre.org/tactics/TA0042/ (accessed 2026-12-12).
[^jarm]: Salesforce, *jarm*, GitHub, section How JARM Can Be Used to Identify Malicious Servers. https://github.com/salesforce/jarm (accessed 2026-12-12).
