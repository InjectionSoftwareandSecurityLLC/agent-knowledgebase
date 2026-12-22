---
name: emulate_ransomware
description: >
  Decide, document and operate safely when an authorized exercise needs a
  ransomware EMULATOR to test detection, response and backups. Never real
  ransomware. Use when planning or running such an exercise.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/offensive_development/emulation_tooling.md
  - ../../../../wiki/offensive_security/offensive_development/payload_encoding_and_encryption.md
external: []
---

# Emulate Ransomware

**Use this when:** a client has asked in writing to test detection and response to ransomware-style behaviour. The tool is an emulator — a test artifact plainly marked "not real ransomware", like the ransomware-emulation exercise in the *Offensive Security Programming* course's binary toolkits. Real ransomware is never built, held or run.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). The rules of engagement name this exercise explicitly.
- Act only on a designated test directory of dummy files, on approved hosts.
- Reversible, key held by the operator, visibly marked as a test, no spreading, no persistence, backups untouched.
- Dry-run first; agreed stop conditions and a named white-cell contact.

## Steps
1. Confirm the written approval and the exact hosts and directories.
2. Match the behaviour to the adversary profile being emulated ([emulate_adversary](../../methodology/emulate_adversary/SKILL.md)).
3. Run a dry run in the lab, then in scope, with the white cell watching.
4. Record what was detected, what response ran and whether backups restored.
5. Restore every file, remove the emulator and destroy keys; report with evidence.

## Decisions
- If scope, hosts or approval are unclear → do not run.
- If anything outside the test directory is touched → stop, restore, notify the white cell.
- If asked for real encryption of real data → refuse and say so plainly.
- If unsure → grill the maintainer.
