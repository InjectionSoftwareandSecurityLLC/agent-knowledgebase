---
name: emulate_adversary
description: >
  Build and run a threat-intelligence-led test that emulates a named adversary:
  pick the actor, map its published behavior to MITRE ATT&CK, write scenarios,
  and report results by technique. Use when a client wants to know whether they
  would detect a specific threat actor.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/methodology/threat_intel_and_adversary_emulation.md
  - ../../../../wiki/offensive_security/methodology/frameworks_and_standards.md
external: []
---

# Emulate an Adversary

**Use this when:** the test is an adversary emulation or an intelligence-led red team test. Needs an approved scope and plan ([plan_engagement](../plan_engagement/SKILL.md)).

## Rules
- **Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement.** Emulation never widens scope: behaviors the scope does not allow are documented, not run.
- Emulate behavior, not just tools. The scenario states what the actor does and why; tool choice has latitude.
- Treat every group page as a lead. Verify against the original reports it cites; record what is reported, what is inferred and what is assumed.
- Destructive actions (ransomware, wipers, mass encryption) are emulated, never real: reversible, on named test systems only, with the halt authority informed.
- Scenarios are not a script. Plan alternatives per phase; use a logged leg-up from the white team when blocked by time instead of forcing a risky route.

## Steps
1. **Select the actor** from the client's sector, assets and threat reports. Record the reason and the sources.
2. **Gather reporting.** Read the public reports and the ATT&CK group page; list reported behavior per phase.
3. **Map to ATT&CK.** One row per technique: tactic, technique or sub-technique ID, evidence, confidence (reported, inferred, assumed).
4. **Set objectives** (flags) that the actor would plausibly pursue and that sit inside scope.
5. **Write scenarios.** Each phase has a primary path and at least one alternate. Mark which steps use the actor's own tooling and which use equivalents (check each tool and target against [work_within_scope](../work_within_scope/SKILL.md)).
6. **Agree safety limits.** Halt criteria, backups, test systems for destructive steps, deconfliction assets registered.
7. **Run.** Keep a timestamped log: technique, time, source asset, target, outcome (success, blocked, detected if known).
8. **Map back.** After the run, turn the log into a table of techniques tried and what the defenders saw and did. Hand it to the blue team in the replay.
9. **Update intelligence** if the engagement reveals behavior the actor model missed.

## Decisions
- If no relevant actor is clear → run a goal-based red team test without emulation and say so in the report.
- If a technique cannot be done safely → document it as not tested and why.
- If reports conflict on how the actor works → test each variant that is safe and label the evidence.
- If unsure → grill the maintainer.
