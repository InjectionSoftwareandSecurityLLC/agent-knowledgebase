---
name: design_implant_protocol
description: >
  Design the wire protocol between an implant and its server — handshake,
  check-in framing, tasking and results encoding, and failure handling — and
  decide whether to write a custom protocol or reuse a known one. Use when
  building your own implant and choosing how it talks to its server, distinct
  from the transport it rides.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/offensive_development/implant_beacon_protocol.md
  - ../../../../wiki/offensive_security/offensive_development/implant_design.md
  - ../../../../wiki/offensive_security/offensive_development/evasion_and_edr.md
external: []
---

# Design an Implant Beacon Protocol

**Use this when:** you are building your own implant and must decide how it talks to its server — the wire language, not the transport that carries it.

## The gate
**Only within written authorization and scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Test the full protocol over its transport in a lab before client hosts.

## Rules
- **Separate protocol from transport.** Keep the message layer (framing, tasking) independent of the wire ([implant_beacon_protocol](../../../../wiki/offensive_security/offensive_development/implant_beacon_protocol.md)), so you can swap transport without redesigning the protocol.
- **Make the handshake distinctive but deliberate.** The registration exchange carries identity and keying and is the most fingerprintable part; design it for your keying needs, not by accident.
- **Frame every check-in.** Define the header (session, sequence, timestamp) around the payload so both sides agree on message boundaries — a protocol without framing is unmaintainable and hard to test.
- **Correlate tasking to results.** Encode tasks and responses so the operator can tie output to the task that produced it; a protocol that loses this correlation is useless for automation.
- **Treat the protocol as a signature too.** A standard or known framework protocol is easier to fingerprint than a custom one; the customisation level is a fit-for-purpose choice ([implant design](../../../../wiki/offensive_security/offensive_development/implant_design.md)).
- **Define failure behaviour in the protocol.** Heartbeat/back-off on an unreachable server is part of the message layer, not an afterthought ([implant_design](../../../../wiki/offensive_security/offensive_development/implant_design.md)).

## Steps
1. Decide custom vs. known protocol against the objective: how hidden it must be versus how much effort/testing you can spend.
2. Define the handshake: what proves a valid client, what identity it carries, and how a session key is derived.
3. Define the check-in frame: header fields, message boundaries, and how sequence/timing works.
4. Define tasking and results encoding, with a mapping that correlates output to task.
5. Define heartbeat and failure/back-off exchanges.
6. Test the full protocol over its chosen transport in the lab, including a failed server.
7. Record the protocol and rationale for the debrief.

## Decisions
- If blending with a known framework's traffic matters and effort is tight → reuse or mirror a known protocol.
- If you need to hide the framework identity → write a custom protocol and test it hard.
- If the implant must be maintainable and automated → invest in clean framing and task correlation over cleverness.
- If unsure → grill the maintainer.
