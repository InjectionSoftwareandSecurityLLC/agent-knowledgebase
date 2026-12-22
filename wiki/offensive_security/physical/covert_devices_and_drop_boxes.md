---
title: Covert Devices and Drop Boxes
summary: Leaving a small implant on-site during a physical assessment to bridge a covert foothold back to the testing team's infrastructure, and how it's built, concealed and accessed.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/deploy_drop_device/SKILL.md
external:
  - path: ../../../wiki/offensive_security/c2_and_infrastructure/README.md
    by: author
    summary: >
      The callback side of a drop box: the C2 or tunneling infrastructure the implant
      phones home to once it has network access, and the opsec that protects that channel.
last_verified: 2026-12-12
---

# Covert Devices and Drop Boxes

> **In short:** A drop box is a small, cheap, often single-board computer planted inside a target's network during a physical visit, left to quietly call back to the testing team's infrastructure so the engagement can continue without anyone needing to be on-site again. It converts a one-time physical access into a standing network foothold.

## Purpose

A SANS white paper on remote physical testing frames the problem directly: "remote penetration testing can have significant advantages over on-site tests but some types of testing require a physical presence," and the practical answer is a device that "can provide the physical connectivity needed while allowing the testing team to work off-site."[^sans] An LRQA Cyber Labs write-up on building one states the same goal from the practitioner side: "a common objective of physical assessments is placement of a drop box to establish communication out of the network environment."[^lrqa] The maintainer's own book, *Red Team Engineering* (No Starch Press, 2026), devotes its own chapter to the technique — "Chapter 9: Deploying a Dropbox" — as one of the end-to-end scenarios it walks through.[^rte]

## Hardware

Drop boxes are built from small, inexpensive, readily available boards rather than custom hardware. SANS notes "these drop boxes can be built with readily available hardware such as Raspberry Pi," and that "a pen tester can build their own in less than a day that connects to a cloud server for maximum flexibility."[^sans] LRQA's write-up describes choosing between devices like a NUC or a Raspberry Pi-class board, trading off size and concealability against CPU, memory and storage.[^lrqa] A board with dual network interfaces lets the device sit in-line between a legitimate host and its switch port, concealed on the wire rather than visibly plugged into an extra port.

A second class of covert device is the **HID keystroke-injection tool** — a small USB device that a workstation trusts as a keyboard and that types a pre-loaded payload the moment it is plugged into an unattended, unlocked machine, needing no network foothold first. The maintainer's [`Quack`](https://github.com/3ndG4me/Quack) converts DuckyScript (the scripting language of "rubber ducky"-class HID tools) into Arduino-compatible firmware for this purpose. It pairs naturally with a cloned badge ([badge and RFID cloning](badge_and_rfid_cloning.md)): the badge gets the operator past the door, and the HID device gets code running once inside.

## Concealment and access

A drop box is only useful if it survives discovery long enough to do its job, and if the team can reach it once it's live:

- **Physical concealment** matters as much as technical capability — a device chosen for small form factor over raw power is often the better trade for a desk, a server-room rack gap, or a wall-jack enclosure.
- **A self-wipe trigger** (checking for a removable storage medium at boot, for instance) can protect the callback infrastructure if the device itself is found and examined, by destroying local configuration before it reveals anything about the engagement's remote side.[^lrqa]
- **Remote access** is typically a reverse tunnel rather than an inbound connection, since the device is behind the target's own firewall. LRQA describes using autossh for a robust reverse SSH session and stunnel to wrap it in TLS: "For remote connections, I use autossh with the public keys of the engagement consultant... STUNNEL using PKI authentication protects against MiTM attacks and further conceals SSH reverse shell traffic."[^lrqa]
- **Discipline about scope.** LRQA is explicit that the device's role stops at the foothold: "for physical engagements, the drop box is an initial foothold to only be used to access the target by other means" — it establishes a path, it isn't where the rest of the assessment's technical work happens.[^lrqa]

## Where this fits the engagement

A drop box is the physical subdomain's handoff point to the `c2_and_infrastructure` subdomain: once the device is calling back, the engagement's redirectors, tunneling tools and C2 framework take over, and the physical operator's job is largely done. Treat the handoff itself — credentials, access method, and when the box is considered "live" — as something the engagement's communication plan names explicitly, the same way [physical_recon_and_surveillance](physical_recon_and_surveillance.md#phase-3-analysis-and-planning) calls for a communication plan before any breach attempt.

## Rules

Deploying anything that persists on a client's network, after the assessment ends, is a liability if it isn't accounted for. [deploy_drop_device](../../../skills/offensive_security/physical/deploy_drop_device/SKILL.md) requires the device, its planned retrieval or remote-wipe method, and the point of contact who knows it's there, to be named in the written scope before deployment — not improvised afterward.

## References

[^sans]: Jeremy Druin, *Remote Penetration Testing with Ninja Pi*, SANS Institute White Paper, published 28 September 2020. https://www.sans.org/white-papers/39835 (accessed 2026-12-12).
[^lrqa]: LRQA Cyber Labs, *Creating an IR Nightmare Drop Box*, 21 April 2023. https://lrqa.com/en/cyber-labs/creating-an-ir-nightmare-drop-box (accessed 2026-12-12).
[^rte]: *Red Team Engineering*, No Starch Press, 2026, Chapter 9. https://nostarch.com/red-team (accessed 2026-12-12).
