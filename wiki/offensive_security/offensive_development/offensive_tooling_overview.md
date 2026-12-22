---
title: "Offensive Tooling: Why Red Teams Build Their Own"
summary: "The build, fork or buy decision for red-team tooling, how ATT&CK frames capability development, and how 3ndG4me's Offensive Security Programming course organises the topic. A conceptual map, not a build guide."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/build_implant/SKILL.md
  - ../../../skills/offensive_security/offensive_development/build_loader/SKILL.md
  - ../../../skills/offensive_security/offensive_development/encrypt_payload_data/SKILL.md
  - ../../../skills/offensive_security/offensive_development/emulate_ransomware/SKILL.md
external:
  - path: ../../engineering/languages/choosing_a_language.md
    by: author
    summary: How to pick an implementation language, which applies to tooling choices too.
last_verified: "2026-12-12"
---

# Offensive Tooling: Why Red Teams Build Their Own

> **In short:** A red team writes or modifies its own tools when public ones are too well known, too noisy, or do not fit the engagement. That is a trade-off between cost, control and detection, not a default. This page maps the decision and the course topics; it carries no code and no build steps.

MITRE ATT&CK treats tool building as its own adversary step, *Develop Capabilities: Malware* (T1587.001): "Adversaries may develop malware and malware components that can be used during targeting."[^t1587] It lists the parts as payloads, droppers, post-compromise tools, backdoors, packers and C2 protocols.[^t1587] An authorized red team does the same work to emulate that adversary step, under a written scope ([work_within_scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md)).

## Build, fork or buy

| Option | Gains | Costs |
|---|---|---|
| Use as is (public or commercial tool) | Fast, documented, tested | Widely signatured; defenders know its behaviour and network shape |
| Fork or modify | Keeps a working base; change only what matters | You inherit its design choices and its bugs; still easy to fingerprint if little changes |
| Build your own | Full control of behaviour, comms and footprint; no shared signatures | Time, testing burden, risk of unsafe bugs on a client's systems |

Decision factors, in the order they usually matter: what the client's defenders are known to detect; how long the engagement runs; whether the test objective is the tool's evasion or just access; and how much testing you can afford before using it on a real network. A tool that crashes a client server is a failed engagement, so reliability counts as much as stealth.

## Where this sits in the engagement

Tooling supports other phases rather than standing alone. Delivery is in [initial access](../initial_access/README.md); the handoff to a command-and-control framework is in [payload handoff to C2](../initial_access/payload_handoff_to_c2.md). Techniques that act on the host after access (including defense evasion) belong to the post-exploitation material and are not repeated here. Exploit code is a separate craft: see [exploit development and weaponization](../exploitation/exploit_development_and_weaponization.md).

## The course as a reference, by topic

`3ndG4me`'s *Offensive Security Programming* course supports the book *Red Team Engineering* (Casey Erdmann, No Starch Press, 2026).[^course] Its public repository groups the material into web programming, authentication attacks and binary toolkits.[^course] The binary toolkit section is organised by topic: implants and a matching server, encrypting data, file and system-command handling, a ransomware *emulator* exercise, notes on using existing tooling, and notes on AI-assisted development.[^tree] The articles in this folder follow the same topics at the level of purpose, design trade-offs and detection:

| Article | Course topic |
|---|---|
| [Implant design](implant_design.md) | Implants and the server that tasks them |
| [Payload encoding and encryption](payload_encoding_and_encryption.md) | Encrypting data |
| [In-code evasion](in_code_evasion.md) | The evasion theme across the binary toolkits |
| [Loaders and injection](loaders_and_injection.md) | Executing code on a host |
| [Tooling opsec](tooling_opsec.md) | Using existing tooling safely |
| [Emulation tooling](emulation_tooling.md) | The ransomware emulator exercise |

For the programming method itself (language choice, build, test) use the [engineering](../../engineering/languages/choosing_a_language.md) material; this folder covers only the design and operational decisions that are specific to offence.

## Safe handling

Tools built for testing are still live software. Build and run them in a lab first, keep them out of shared repositories without access control, record each build's purpose and engagement, and delete or archive them at the end of the job per the engagement's data-handling terms.

## References

[^t1587]: MITRE ATT&CK, *Develop Capabilities: Malware*, Sub-technique T1587.001, Enterprise. https://attack.mitre.org/techniques/T1587/001/ (accessed 2026-12-12).
[^course]: `3ndG4me`, *Offensive Security Programming*, README, GitHub (supporting material for *Red Team Engineering*, Casey Erdmann, No Starch Press, 2026). https://github.com/3ndG4me/Offensive-Security-Programming (accessed 2026-12-12).
[^tree]: `3ndG4me`, *Offensive Security Programming*, `Binary_Toolkits` directory listing (folder names only), GitHub. https://github.com/3ndG4me/Offensive-Security-Programming/tree/main/Binary_Toolkits (accessed 2026-12-12).
