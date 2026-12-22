---
name: stand_up_c2
description: >
  Choose, document and operate a command-and-control framework on an authorized
  engagement so the test produces detections the client can use. Use when setting
  up operator C2 for a red-team engagement: picking a framework, listeners and
  beacon profile, and recording how each could be caught.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/c2_and_infrastructure/command_and_control_concepts.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/c2_frameworks.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md
external:
  - path: ../../../engineering/infrastructure/README.md
    by: author
    summary: >
      Engineering infrastructure skills (provisioning, servers, configuration
      management). This skill points there for how to build and run the C2
      server rather than restating it.
---

# Stand Up C2

**Use this when:** standing up operator command and control for an authorized engagement, and you need to choose a framework, configure listeners and a beacon profile, and document how the whole channel could be detected.

**Gate — work within scope.** Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement. Read the engagement scope file first ([work_within_scope](../../methodology/work_within_scope/SKILL.md)); with no scope file, stand up nothing against a target.

## Rules
- **The deliverable is detections, not just access.** Operate so the engagement hands the client a record of how the C2 could have been caught: framework fingerprint, listener protocols, beacon interval and jitter, destinations.
- **Never ship a framework's defaults.** Default TLS certificates, default profiles, default URIs and headers are published signatures. Change them before the channel touches a target ([c2_frameworks](../../../../wiki/offensive_security/c2_and_infrastructure/c2_frameworks.md) explains why).
- **Pick the framework by purpose and fit**, named here by purpose only: `lupo` for a modular server with HTTP/HTTPS/TCP/DNS listeners and multi-operator use; `sliver` as a public implant framework (a fork inherits known signatures unless changed).
- **Match channel to tier.** Decide interactive vs. short-haul vs. long-haul per the task, and set jitter accordingly; a low-jitter fixed beacon is the easiest thing a defender finds.
- **Register every C2 asset with the deconfliction contact** before use — opsec against the client's SOC never extends to the white team.
- **Building or running the server itself** is engineering: use the [engineering infrastructure](../../../engineering/infrastructure/README.md) methods for provisioning and operation, not this skill.

## Steps
1. Confirm scope: targets, allowed test types, dates, and that C2 is permitted in the ROE.
2. Choose the framework and listeners to fit the environment's expected traffic; note what each listener will look like on the wire.
3. Replace all defaults — certificate, traffic profile, listener paths — and record what you changed and the resulting TLS/JARM fingerprint.
4. Set beacon cadence and jitter for the chosen tier; record the exact values.
5. Register each asset (server, listener, domain) with the deconfliction contact and in the engagement log.
6. Operate; keep a timestamped log of activity and source assets so the client can separate the test from a real attack.
7. For the report, write the detection record: framework fingerprint, listener protocols, beacon interval/jitter, destinations, and which the client's tooling could have flagged.

## Decisions
- If the framework's defaults cannot be fully changed in time → treat the channel as burned-on-arrival and document it as a guaranteed detection, do not rely on it for stealth.
- If a listener protocol is uncommon in the environment (DNS, ICMP) → expect it to stand out; use it only when the ROE wants that detection exercised.
- If standing up or operating the server needs engineering work → hand that part to the [engineering infrastructure](../../../engineering/infrastructure/README.md) methods.
- If unsure → grill the maintainer.
