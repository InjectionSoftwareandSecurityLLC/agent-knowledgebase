---
title: "Emulation Tooling: Safe Test Artifacts for Authorized Exercises"
summary: "How to build and handle SAFE stand-ins for destructive threats, using ransomware emulation as the example: ATT&CK's description of data encryption for impact, what the detections look for, and the safety design that separates an emulator from the real thing."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/emulate_ransomware/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Emulation Tooling: Safe Test Artifacts for Authorized Exercises

> **In short:** Clients want to know whether they would detect and survive ransomware without suffering any. An emulator reproduces the *observable behaviour* defenders should catch while being reversible, bounded and clearly marked. It exists to test detection and response. It is never real ransomware, and it never runs outside a written scope.

## The threat being emulated

ATT&CK's *Data Encrypted for Impact* (T1486) states: "Adversaries may encrypt data on target systems or on large numbers of systems in a network to interrupt availability to system and network resources."[^t1486] The effect is described as rendering "stored data inaccessible by encrypting files or data on local and remote drives and withholding access to a decryption key."[^t1486] Emulation planning starts from the matching adversary profile ([threat intel and adversary emulation](../methodology/threat_intel_and_adversary_emulation.md)).

## What defenders should catch

The ATT&CK analytic for this technique describes "High-frequency file write operations using uncommon extensions, followed by ransom note creation, registry tampering, or shadow copy deletion."[^t1486] Its mitigation is recovery: tested backups stored off system.[^t1486] Good emulation therefore tests three things: whether the *behaviour* is detected, whether response procedures run, and whether backups restore. It does not need to destroy anything to do so.

## What makes an emulator safe

| Property | Why |
|---|---|
| Acts only on a designated test directory with dummy files | No client data is ever touched |
| Fully reversible, with the key held by the operator | Recovery is guaranteed, not hoped for |
| Visible marking: ransom-note text that states it is a test | Responders and staff are not misled into paying or panicking |
| No spreading and no persistence of its own | It cannot escape the scope |
| Refuses to run outside approved hosts | A guard against accidental execution elsewhere |
| Does not touch backups or shadow copies | The client's recovery must stay intact |
| Safe default: dry-run mode first | Behaviour is previewed before anything changes |

Mark deployed artifacts with a build identifier the white cell can recognise, and agree stop conditions in the rules of engagement ([deconfliction and safety](../methodology/deconfliction_and_safety.md)).

## The maintainer's tools, by purpose

`3ndG4me`'s course includes a ransomware *emulator* exercise in its binary toolkits, with the file-encryption topic beside it.[^tree] The point of such an artifact in engagement work is a test payload that is plainly "not real ransomware" — it demonstrates the behaviour a detection stack should catch while being useless as an attack tool. The design principle is that emulation is demonstrated safely: a visible test marker, a scoped test directory, an operator-held key, and no capability to spread or to destroy data it was not pointed at.

## What this page does not do

It does not describe how to build encryption-for-impact tooling, how to avoid protections, or how to deploy anything outside a lab or an authorized exercise. Real ransomware is out of scope for the knowledgebase in every case.

## References

[^t1486]: MITRE ATT&CK, *Data Encrypted for Impact*, Technique T1486, Enterprise. https://attack.mitre.org/techniques/T1486/ (accessed 2026-12-12).
[^tree]: `3ndG4me`, *Offensive Security Programming*, `Binary_Toolkits` directory listing (folder names only), GitHub. https://github.com/3ndG4me/Offensive-Security-Programming/tree/main/Binary_Toolkits (accessed 2026-12-12).
