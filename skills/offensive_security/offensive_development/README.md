---
sensitivity: public
---

# Offensive Development (skills)

Design and operational decisions for tooling an authorized red team builds. All skills here are gated on written authorization and scope, and document decisions rather than code.

| Skill | What it's for |
|---|---|
| [build_implant](build_implant/SKILL.md) | Decide and document an implant's design and opsec. |
| [encrypt_payload_data](encrypt_payload_data/SKILL.md) | Decide how tool data and payloads are protected, and why. |
| [build_loader](build_loader/SKILL.md) | Decide a loader's design and plan for detection. |
| [emulate_ransomware](emulate_ransomware/SKILL.md) | Run a SAFE ransomware emulator for detection and response testing. |
| [evade_edr](evade_edr/SKILL.md) | Decide and justify how a tool dodges a specific EDR's instrumentation. |
| [design_implant_protocol](design_implant_protocol/SKILL.md) | Design the wire protocol between an implant and its server (handshake, framing, tasking), distinct from the transport. |
| [author_yara_rule](author_yara_rule/SKILL.md) | Write and test a YARA signature that reliably detects an artifact without false positives. |
