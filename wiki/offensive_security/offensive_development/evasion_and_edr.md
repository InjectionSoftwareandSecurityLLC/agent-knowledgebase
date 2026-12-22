---
title: "EDR Evasion: What an EDR Hooks and What Survives"
summary: "What an endpoint detection and response product actually instrument — userland API hooks, ETW, kernel callbacks, minifilter and telemetry sources — and how the syscall path bypasses userland hooks. The specifics behind in-code evasion."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/evade_edr/SKILL.md
  - ../../../skills/offensive_security/offensive_development/build_implant/SKILL.md
external:
  - path: ../../offensive_security/offensive_development/in_code_evasion.md
    by: author
    summary: The category-level view (what defenders see); this page is the mechanism underneath it.
last_verified: "2026-12-12"
---

# EDR Evasion: What an EDR Hooks and What Survives

> **In short:** An EDR catches a process by instrumenting where it interacts with the OS. The main instrumentation points are userland API hooks (the most common), ETW providers, kernel callbacks and filesystem minifilters. Each is a place the EDR can see a call, inspect its arguments, and block or log it. "EDR evasion" is, at bottom, choosing a code path that does not cross an instrumented point — most famously by calling the syscall directly instead of through a hooked userland API. This page explains the mechanism so a team can reason about what a given bypass actually changes, and what an EDR can still see after it.

## Why an EDR can see what it sees

An EDR has to observe a process from the outside or at the boundary. It does not run inside the process's ordinary flow, so it needs hooks to intercept interesting calls. ATT&CK's *System Binary Proxy Execution* and *Process Injection*[^t1055] material describe the calls an EDR watches, but the mechanism is better understood as a set of instrumentation points the tool can place. Knowing the points tells you what a change to your tool changes.

## The instrumentation points

| Point | What it catches | Bypass consequence |
|---|---|---|
| **Userland API hooks** | IAT and/or inline trampoline hooks on DLL exports such as `NtAllocateVirtualMemory`, `NtProtectVirtualMemory`, `NtCreateThreadEx` | The most common and most defeated point; calling the syscall directly (or resolving the original bytes) skips it |
| **ETW providers** | Event tracing for Windows: `Microsoft-Windows-...` providers, incl. .NET CLR (`Microsoft-Windows-DotNETRuntime`) and kernel trace | Still fires even if API hooks are bypassed; .NET implants are visible unless ETW is suppressed |
| **Kernel callbacks** | `PsSetCreateProcessNotifyRoutine`/`PsSetCreateThreadNotifyRoutine`, `ObRegisterCallbacks`, process/thread creation, image load | Process creation is a kernel-level event most EDRs watch regardless of userland state |
| **Filesystem minifilters** | Filter driver watching file I/O, image loads, and sometimes memory-scanning on load | Image-load notifications and on-disk scans happen below userland; static hooks can't dodge them |
| **Memory scanning** | Periodic scans for injected or unpacked regions | Independent of call hooks; a clean call path still leaves a marked memory region |

The point is not to memorise the table but to see the structure: userland hooks are one layer, and ETW, kernel callbacks and minifilters are layers beneath it. A bypass that only dodges userland hooks still leaves the kernel- and ETW-level views. This is why a single technique (syscalls) is never a complete answer and why the objective should be stated per engagement.

## The syscall path

Windows exposes two layers to user code: the Win32 API (`kernel32`/`ntdll`) and the Native API (`ntdll` syscall stubs). An EDR commonly hooks the `ntdll`/`kernel32` exports, so calling `VirtualAlloc` goes through a patched stub. Bypass techniques replace that with a direct `syscall` instruction using a syscall number, skipping the hook. Variants:

- **Direct syscalls**: the tool embeds its own syscall number + instruction, never calling the hooked export.
- **Indirect syscalls**: the tool jumps into the *middle* of `ntdll`'s own stub (after the hook patch) to let the OS's syscall instruction execute, so a call-stack check that expects `ntdll` to be on the stack still passes.
- **Syscall resolution**: numbers vary by Windows build, so the tool resolves them at runtime (e.g., from `ntdll`'s export table) rather than hardcoding.

Each of these changes a different part of the story. Direct syscalls avoid the hook but leave no `ntdll` frame on the stack, which some EDRs use as a tell. Indirect syscalls restore the frame. A team choosing a bypass should know which story it wants to tell a given EDR, not just that "syscalls beat hooks."

## Call-stack spoofing and unhooking

- **Call-stack spoofing** builds a fake return-address chain so a sampled stack shows calls the EDR expects (e.g., `ntdll` → `kernel32` → your module), rather than the unusual direct-syscall stack.
- **Unhooking** restores the original bytes of a hooked `ntdll` function from a clean copy (a fresh `ntdll` on disk, or a second mapping) so the EDR's patch is overwritten and the real function runs.
- **Module stomping / DLL unhooking** loads a clean module and overwrites the hooked one's memory with it.

These target userland hooks specifically. They do nothing about ETW (which is a separate provider mechanism) or kernel callbacks. A complete evasion story stacks techniques by layer.

## What survives

The useful habit, matching [in_code_evasion](in_code_evasion.md), is to assume the EDR keeps a layer the tool cannot remove:

- **Kernel process/thread callbacks** fire on process creation and thread creation regardless of userland state.
- **ETW** (especially for .NET and CLR-based implants) records managed activity even when syscalls are used.
- **Memory scanning** finds injected or freshly-decrypted regions (even when the on-disk payload was obfuscated[^t1027]) that static hooks would have missed anyway.
- **Filesystem minifilters** see the initial image load and any file reads, independent of later call hooks.

So the question for a given engagement is not "can we be invisible" but "which detection layer is the test meant to exercise, and does the chosen technique change what that layer sees." State that in the plan, and record what was changed for the blue team's debrief, exactly as [in_code_evasion](in_code_evasion.md) and [tooling opsec](tooling_opsec.md) require.

## References

[^t1055]: MITRE ATT&CK, *Process Injection*, Technique T1055, Enterprise. https://attack.mitre.org/techniques/T1055/ (accessed 2026-12-12).
[^t1027]: MITRE ATT&CK, *Obfuscated Files or Information*, Technique T1027, Enterprise. https://attack.mitre.org/techniques/T1027/ (accessed 2026-12-12).
