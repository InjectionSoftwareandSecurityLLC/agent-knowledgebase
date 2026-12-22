---
title: C2 Transport Protocols
summary: "The concrete wire protocols a beacon can ride — HTTPS, DNS, SMB/TCP named pipes, and QUIC — what each is for, its traffic shape, and the distinct detection tell each produces. Protocol choice as a fit-for-purpose decision, not a preference."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/design_c2_profile/SKILL.md
  - ../../../skills/offensive_security/c2_and_infrastructure/stand_up_c2/SKILL.md
external:
  - path: ../../offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md
    by: author
    summary: Callback cadence, jitter and general protocol levers; this page is the protocol-by-protocol shape and detection story.
  - path: ../../offensive_security/c2_and_infrastructure/domain_fronting_and_cdn.md
    by: author
    summary: How HTTPS beacon traffic is hidden inside a CDN's reputation.
last_verified: "2026-12-12"
---

# C2 Transport Protocols

> **In short:** A beacon's "protocol" is the concrete wire mechanism it rides on, and each has a characteristic traffic shape and a distinct detection tell. HTTPS is the flexible, hard-to-block default but is the most visible to egress analysis; DNS rides a port that is almost never closed but leaks in plaintext and is caught by odd query patterns; SMB/TCP is fast and lateral but confined to one network; QUIC is fast and evades some middleboxes but is young and itself a tell. Picking a protocol is a fit-for-purpose decision against the target's egress, not a preference.

## HTTPS beacons

The default for most operations. The implant makes TLS-encrypted HTTP(S) requests that are indistinguishable from ordinary web traffic at the packet level, and it rides port 443 which is essentially always allowed outbound. MITRE ATT&CK files this under *Application Layer Protocol: Web Protocols* (T1071.001), where the channel uses "standard web application protocols" over port 443.[^t1071web]

**Detection tells:** the beacon's *rhythm* (regular intervals, low jitter), its *lone destination* (one host the beacon always talks to), and its *request shape* (a narrow set of URIs and headers) — the traffic-analysis signals from [beacons and implant comms](beacons_and_implant_comms.md). HTTPS is hard to block but easy to spot once the pattern is known, and egress filtering that allows only specific hosts can cut it off.

## DNS beacons

The implant encodes data in DNS queries and responses, typically using TXT records to exfiltrate and querying a domain it controls. ATT&CK lists DNS under *Application Layer Protocol: DNS* (T1071.004).[^t1071dns] Its strengths are that DNS is almost never filtered and that it works from nearly any network posture.

**Detection tells:** DNS is plaintext, so a packet capture shows the beacon's data directly; odd query patterns (a single host making many lookups to one domain, unusual subdomain entropy, queries at regular intervals) are the signal. DNS is slow (small per-query payloads, latency per lookup) and can be noisy, so it is often a *fallback* channel rather than the primary one.

## SMB / TCP named pipes

The beacon communicates over SMB named pipes or direct TCP inside the already-compromised network, often between hosts that are not directly internet-reachable. ATT&CK covers this under *Application Layer Protocol* and, for the relayed case, the internal-proxy pattern in [redirectors](redirectors.md) (T1090.001).

**Detection tells:** SMB C2 is fast and blends with the SMB traffic a Windows network already produces, but it is confined to hosts that share a path — so it is a *lateral* channel, not a primary external one. A defender watching internal SMB sees named-pipe traffic to a non-standard pipe name or to a host that is also beaconing out externally.

## QUIC

QUIC (UDP/443) is fast and multiplexed, and it hides inside the growing share of UDP 443 traffic that ordinary web clients now generate, which can defeat middleboxes and some egress rules that treat UDP 443 as DNS or drop it.

**Detection tells:** QUIC is still uncommon enough in many environments that its presence is itself a signal, and it is UDP, so lossy networks and middleboxes that mishandle UDP can break it. It is a niche, newer choice, best when speed and middlebox evasion outweigh broad compatibility.

## Choosing a protocol

The choice is against the target, not a preference:

- **HTTPS** — flexible, hard to block, but the most visible to egress/beacon analysis; the sensible default for a primary external channel.
- **DNS** — best as a fallback or for networks where only DNS and 443 are allowed; plaintext and noisy.
- **SMB/TCP** — best for lateral movement between hosts on one network, not as the external primary.
- **QUIC** — speed and middlebox evasion when the environment tolerates UDP 443; young and itself a tell.

Record the protocol choice and the fallback order in the engagement notes per [c2 opsec](c2_opsec.md), and test the fallback in the lab so a blocked primary channel does not strand the operation.

## References

[^t1071web]: MITRE ATT&CK, *Application Layer Protocol: Web Protocols*, Sub-technique T1071.001, Enterprise. https://attack.mitre.org/techniques/T1071/001/ (accessed 2026-12-12).
[^t1071dns]: MITRE ATT&CK, *Application Layer Protocol: DNS*, Sub-technique T1071.004, Enterprise. https://attack.mitre.org/techniques/T1071/004/ (accessed 2026-12-12).
