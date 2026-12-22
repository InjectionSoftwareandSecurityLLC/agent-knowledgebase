---
title: "Loaders and Injection: Concept and Detection"
summary: "What a loader is, why separating it from the payload is a design choice, what process injection is per ATT&CK, and how defenders detect both. No code or procedures."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/build_loader/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Loaders and Injection: Concept and Detection

> **In short:** A loader is a small program whose only job is to get another piece of code running on a host. Splitting loader from payload lets each be changed, tested and replaced on its own. Process injection is one family of ways to run code, and ATT&CK documents it with matching detections. This page covers the idea and the detection, not the mechanics.

## What a loader does

A loader obtains a payload (embedded, fetched, or read from disk), prepares it, and starts it. ATT&CK lists *droppers* and *packers* among the components adversaries develop.[^t1587] Reasons to separate the loader:

- **Replaceability.** A new payload does not need a rebuilt loader.
- **Smaller exposure.** The loader can be minimal, with less to analyse.
- **Control.** Conditions can gate execution (only run on the intended host), which also protects out-of-scope machines from running a test tool by accident.

The cost is another artifact to build, test, track and clean up, and another place for the decode-and-start moment to be observed.

## Process injection

ATT&CK defines it plainly: "Process injection is a method of executing arbitrary code in the address space of a separate live process."[^t1055] The stated reasons are evasion and possible privilege gain: "Running code in the context of another process may allow access to the process's memory, system/network resources, and possibly elevated privileges."[^t1055] A red team weighs it against the risk that touching another process can destabilise it. A crashed production process is a safety incident, so injection into critical processes is avoided unless the rules of engagement allow it.

## How defenders detect it

ATT&CK's detection strategy for injection ties several behaviours together: memory-manipulation calls, remote thread creation and unusual library loads inside another process.[^t1055] For Linux the strategy looks at ptrace and memory-file activity, and on macOS at task-port and library-insertion patterns.[^t1055] Mitigations include behaviour-based endpoint blocking and restricting debugging privileges.[^t1055] So injection tends to raise signal rather than lower it on a monitored estate, which is a useful finding in its own right.

## Design questions for authorized use

| Question | Safe default |
|---|---|
| Does the test need injection at all? | Prefer the simplest execution that tests the objective |
| Which process, and what if it fails? | A disposable or test process; never a production-critical one |
| How will it be removed? | Plan the cleanup and a restart, not an assumption |
| Who is told? | The white cell, with the build identifier |

Method and language choices follow the [engineering](../../engineering/languages/choosing_a_language.md) material. Evasion more broadly is in [in-code evasion](in_code_evasion.md).

## References

[^t1587]: MITRE ATT&CK, *Develop Capabilities: Malware*, Sub-technique T1587.001, Enterprise. https://attack.mitre.org/techniques/T1587/001/ (accessed 2026-12-12).
[^t1055]: MITRE ATT&CK, *Process Injection*, Technique T1055, Enterprise. https://attack.mitre.org/techniques/T1055/ (accessed 2026-12-12).
