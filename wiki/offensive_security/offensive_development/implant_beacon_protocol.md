---
title: Implant Beacon Protocol
summary: "The wire protocol between an implant and its server — the handshake, check-in framing, tasking and response encoding, heartbeat and failure handling — how it maps onto a chosen transport, and what defenders can read from the protocol independent of the transport it rides."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/design_implant_protocol/SKILL.md
  - ../../../skills/offensive_security/offensive_development/build_implant/SKILL.md
external:
  - path: ../../offensive_security/offensive_development/implant_design.md
    by: author
    summary: The design decisions (check-in model, tasking, transport, failure behaviour); this page is the concrete protocol that implements them.
  - path: ../../offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md
    by: author
    summary: The transport cadence and C2-side shape a beacon protocol rides on.
last_verified: "2026-12-12"
---

# Implant Beacon Protocol

> **In short:** The beacon protocol is the wire language between an implant and its server — the handshake, how check-ins are framed, how tasks are carried and how the implant reports results. It is distinct from the *design decisions* in [implant design](implant_design.md) (how often, what transport, what to do on failure) because it is the concrete encoding those decisions run on. A protocol is something defenders read independently of the transport: even encrypted, its handshake shape, framing and timing reveal the framework and the operator's choices.

## What the protocol does

A beacon protocol has four jobs, and each shows up on the wire:

- **Handshake and registration.** The first time an implant contacts the server it registers: it proves it is a valid client, identifies the host, and exchanges a session key. This is the most distinctive part of a protocol, because it is the one exchange that carries identity and keying.
- **Check-in framing.** Every later contact is a framed message — a defined header (session, sequence, timestamp) around a payload. Framing is what the transport ([beacons and implant comms](../../offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md)) carries.
- **Tasking and results.** The server hands the implant a task in one direction and the implant reports output in the other. How tasks are encoded (opcodes, IDs, a command/response envelope) and how results are correlated to tasks is the protocol's business logic.
- **Heartbeat and failure.** Between tasks the protocol may carry keep-alives or a defined failure/back-off exchange when the server is unreachable ([implant design](implant_design.md)).

## Protocol vs. transport

The protocol and the transport are separate layers, and separating them is what lets a single protocol run over several application-layer transports.[^t1071] The same framing and tasking can be carried by HTTPS, DNS or a named pipe; the transport determines how the bytes get from host to server, the protocol determines what those bytes mean. [C2 transport protocols](../../offensive_security/c2_and_infrastructure/c2_transport_protocols.md) is the transport side; this page is the message layer above it.

A practical consequence: you can keep the *protocol* fixed and swap the *transport* when the target's egress changes, so the implant's behaviour (its protocol) is not coupled to the wire it rides.

## How defenders read it

Defenders analyse a protocol independently of the transport, and an encrypted protocol is still readable by its shape:

- **Handshake shape** identifies the framework even when the payload is encrypted, because the registration exchange has a distinctive structure (field ordering, key derivation, the identity it carries).
- **Framing and cadence** reveal the operator's choices: a fixed-interval check-in with a defined frame is a pattern ([implant design](implant_design.md) and [beacons and implant comms](../../offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md)).
- **Tasking correlation** lets a defender who decodes one side (server output, or a captured task) map the protocol's message types even without the key.

So a protocol is camouflage *and* a signature, exactly like a C2 profile: the more standard the framing, the easier it is to identify; the more it is customised to the operation, the harder.

## Choosing a protocol

The decision belongs in [implant design](implant_design.md); the protocol realises it as part of custom malware capability development.[^t1587] A custom protocol hides better but costs effort and testing; a known framework's protocol (or a standard one) is easier to build and operate but easier to fingerprint. Record the choice and the rationale, and test the full protocol over its transport in the lab before client hosts.

## References

[^t1071]: MITRE ATT&CK, *Application Layer Protocol*, Technique T1071, Enterprise. https://attack.mitre.org/techniques/T1071/ (accessed 2026-12-12).
[^t1587]: MITRE ATT&CK, *Develop Capabilities: Malware*, Sub-technique T1587.001, Enterprise. https://attack.mitre.org/techniques/T1587/001/ (accessed 2026-12-12).
