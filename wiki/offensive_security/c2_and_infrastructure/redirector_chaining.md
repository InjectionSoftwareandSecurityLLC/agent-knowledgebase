---
title: Redirector Chaining
summary: "Why operators run multiple redirector hops in front of a C2 server — redundancy, resilience and separating the exposed front from the server — how a chain is built, and how a chain is different from a single redirector to defend and to operate."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/chain_redirectors/SKILL.md
  - ../../../skills/offensive_security/c2_and_infrastructure/deploy_redirector/SKILL.md
external:
  - path: ../../offensive_security/c2_and_infrastructure/redirectors.md
    by: author
    summary: What a single redirector is, dumb-pipe vs filtering, and how a defender fingerprints one.
  - path: ../../offensive_security/c2_and_infrastructure/c2_opsec.md
    by: author
    summary: The operational security posture a chain serves.
last_verified: "2026-12-12"
---

# Redirector Chaining

> **In short:** A redirector chain is two or more forwarders stacked so the implant's traffic crosses several hops before reaching the C2 server. Where a single redirector hides the server's address behind one cheap front, a chain adds redundancy and resilience: burning or losing one hop does not expose the server, and the operator can cut a burned hop without re-delivering a new front to every implant. The cost is added latency, more moving parts to keep up, and a longer chain a defender has to trace to find the server.

## Why chain

[Redirectors](redirectors.md) explains the single-hop proxy case: put a cheap, disposable front between the implant and the real C2 server so the server's address stays hidden and a takedown is absorbed by the front.[^t1090] Chaining extends that motive:

- **Redundancy.** If one hop is blocked or dies, the others still carry traffic. A single point of failure at the front is exactly what a defender would target first, so a chain spreads the risk.
- **Resilience.** The operator can add or remove a hop without reconfiguring every implant, because the implant only ever knows the first hop (or the same front) and the chain is changed server-side.
- **Separating exposure.** The hop the implant sees (and that gets burned first) can be disposable, while the hops closer to the server are more durable and less exposed. A burned front is cut without exposing the server or the rest of the chain.

## How a chain is built

The mechanics are the same forwarding primitives as a single redirector — dumb-pipe or filtering relays, per [redirectors](redirectors.md) — arranged in series:

1. The **front hop** is what the implant is told to reach (the domain/IP the beacon uses). It is the most exposed and the most disposable.
2. **Intermediate hops** relay toward the server (including internal proxy hops where traffic crosses network segments[^t1090int]), optionally applying filtering rules so only matching traffic proceeds and everything else hits a decoy.
3. The **back hop** (or the server itself, if close enough) terminates the chain at the C2 server.

The operator controls the chain server-side, so changing the chain means updating the hops, not re-delivering to implants. This is the operational advantage over a single front: a burned front can be replaced without touching the fleet.

## How it differs for defenders

For a defender, a chain is harder to trace than a single hop. [Redirectors](redirectors.md) notes that a single filtering redirector reveals itself by its conditional responses and its forwarding of a crafted probe. A chain multiplies that: the defender who reaches the front and follows it gets one more forwarder, not the server, and has to follow each hop to find the end. Each hop that is a dumb pipe or a filtering relay can be another decoy, so the chain buys the operator time even when a defender is actively tracing.

The tell is that a chain adds latency and leaves multiple hosts that all respond to the same crafted probe. A defender who sees several hosts relaying the same traffic to a common back end has found the chain's structure even if the final server address stays hidden.

## Operating a chain

- **Keep the hops simple and disposable.** Each hop is a liability once exposed; prefer cheap, easily recreated fronts over durable, expensive ones.
- **Test the full path.** A chain that works hop-by-hop can fail end-to-end on latency, filtering or a dead intermediate; test the implant's complete path in the lab per [c2 opsec](c2_opsec.md).
- **Document the chain.** Record which hops are live, what each forwards, and the fallback, so a burned hop can be cut and replaced without re-delivering to implants — and so the blue team sees what they had to trace.
- **Provision as code.** Where possible, build and tear down hops with the automation in [infrastructure automation](infrastructure_automation.md), so a burned front is replaced quickly and consistently.

## References

[^t1090]: MITRE ATT&CK, *Proxy*, Technique T1090, Enterprise. https://attack.mitre.org/techniques/T1090/ (accessed 2026-12-12).
[^t1090int]: MITRE ATT&CK, *Internal Proxy*, Sub-technique T1090.001, Enterprise. https://attack.mitre.org/techniques/T1090/001/ (accessed 2026-12-12).
