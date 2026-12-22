---
name: evade_edr
description: >
  Choose and justify how a tool dodges a specific EDR's instrumentation, by
  reasoning about the layers an EDR hooks (userland API, ETW, kernel
  callbacks, minifilter, memory scan) and picking the syscall/unhook/stack
  path that changes what the target detection layer sees. Use when a loader
  or implant must reach a test objective past a specific endpoint product.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/offensive_development/evasion_and_edr.md
  - ../../../../wiki/offensive_security/offensive_development/in_code_evasion.md
  - ../../../../wiki/offensive_security/offensive_development/loaders_and_injection.md
external: []
---

# Evade an EDR

**Use this when:** a loader or implant must run on hosts with a specific endpoint product, and you must decide whether and how to dodge its instrumentation to reach a stated test objective — rather than adding techniques on the assumption that "more is better."

## The gate
**Only against systems you are authorized in writing to test, within scope and rules of engagement** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Confirm the chosen technique in a lab that mirrors the target EDR and OS build before any client host.

## Rules
- **State the objective first.** Evasion is a means to a test outcome (does the client's EDR catch our loader?), not a goal in itself. Say which detection layer the exercise is meant to exercise before choosing a technique.
- **Know what the target EDR hooks.** The bypass must match the instrumentation: userland API hooks are defeated by syscalls/unhooking, but ETW and kernel callbacks are separate layers those techniques don't touch ([evasion_and_edr](../../../../wiki/offensive_security/offensive_development/evasion_and_edr.md)).
- **Match the technique to the layer.** Direct syscalls avoid a hook but leave no `ntdll` stack frame (a tell); indirect syscalls restore the frame. Choose the story you want a given EDR to see, not "syscalls beat everything."
- **Don't stack blindly.** Each technique adds complexity and its own fingerprint. Add only what the target detection layer actually reads.
- **Resolve syscalls at runtime.** Syscall numbers change across Windows builds; hardcoding breaks on another build ([evasion_and_edr](../../../../wiki/offensive_security/offensive_development/evasion_and_edr.md)).
- **Test what survives.** Confirm in the lab what still fires (ETW for .NET, kernel callbacks, memory scans) and record it, so the blue team can build a detection in the debrief.

## Steps
1. Name the test objective and the client's EDR and OS build.
2. Enumerate which instrumentation points that EDR actually uses (userland hooks, ETW, kernel callbacks, minifilter, memory scanning).
3. Pick the layer the objective exercises and the technique that changes it (syscall, indirect syscall, unhooking, call-stack spoofing, ETW suppression).
4. Implement the technique in the loader/implant, resolving syscalls at runtime.
5. Test in a lab mirror against the target EDR; confirm the chosen layer's view changed and note what survives.
6. Record the change for the debrief and tie it to the detection objective.

## Decisions
- If the objective is behavioural detection (does the blue team notice us at all) → don't over-engineer; a simple, predictable tool is the better test.
- If the EDR is userland-hook-based and the objective is call visibility → direct/indirect syscalls or unhooking is the fit.
- If the implant is .NET/CLR and the objective is managed-activity visibility → target ETW, which syscalls don't affect.
- If unsure → grill the maintainer.
