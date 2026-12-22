---
title: "In-Code Evasion: What the Category Means and How It Is Detected"
summary: "What in-code evasion refers to in an offensive tool, why red teams care, and, mainly, the defender's view: ATT&CK's obfuscation and injection detections and the telemetry that survives. Concept only, no techniques."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/build_implant/SKILL.md
  - ../../../skills/offensive_security/offensive_development/build_loader/SKILL.md
external: []
last_verified: "2026-12-12"
---

# In-Code Evasion: What the Category Means and How It Is Detected

> **In short:** In-code evasion is the set of choices inside a tool's own code that make it harder for security software and analysts to recognise or study. This page does not describe how to do it. It explains why the category exists in a red team's thinking, what defenders can still see, and why measuring a client's detection (rather than beating it) is usually the goal.

## The category

ATT&CK's *Obfuscated Files or Information* (T1027) is the umbrella for making content "difficult to discover or analyze".[^t1027] Its sub-techniques cover packing, encoding, embedded payloads and similar ideas; running code under another process is the neighbouring *Process Injection* (T1055).[^t1055] Both sit under Defense Evasion. The wider evasion work an operator does on a host is covered in the post-exploitation defense evasion material (not repeated here).

## Why it matters to a red team

Detection testing is a purpose of the engagement. If a tool is caught instantly by a stock signature, the exercise learns little about the client's behavioural detection or response. Red teams therefore adjust their own tools so the test reaches the controls the client wants measured. The adjustment should be recorded and justified, and it is bounded by the scope and safety rules.

## The defender's view

The useful principle for both sides is that evasion changes *which* evidence exists, not whether any exists.

| Area | What survives for the defender |
|---|---|
| Content hiding | The decoded content must appear in memory to run; entropy and decode-then-run sequences are visible |
| Process injection | ATT&CK's behavioural analytic correlates "memory manipulation API calls (e.g., VirtualAllocEx, WriteProcessMemory), suspicious thread creation (e.g., CreateRemoteThread), and unusual DLL loads within another process's context."[^t1055] |
| Command lines and scripts | Obfuscated command syntax and unusual parent-child process pairs |
| Network behaviour | Beacon timing, destinations and encrypted-channel metadata |
| Build artifacts | Compiler traces, metadata and reused strings across samples; see [tooling opsec](tooling_opsec.md) |

ATT&CK's own mitigation advice for injection is also behavioural, for example endpoint rules that block some injection sequences.[^t1055]

## Working rules

1. State the detection objective before changing a tool for evasion (for example, testing the client's memory-scanning coverage).
2. Test only in a lab you control before any client system.
3. Record each change so the blue team can build detections from it in the debrief (purple-team value; see [team roles](../methodology/team_roles_red_blue_purple.md)).
4. Stop at scope: evasion of a client's controls is only acceptable if the rules of engagement allow it.

## References

[^t1027]: MITRE ATT&CK, *Obfuscated Files or Information*, Technique T1027, Enterprise. https://attack.mitre.org/techniques/T1027/ (accessed 2026-12-12).
[^t1055]: MITRE ATT&CK, *Process Injection*, Technique T1055, Enterprise. https://attack.mitre.org/techniques/T1055/ (accessed 2026-12-12).
