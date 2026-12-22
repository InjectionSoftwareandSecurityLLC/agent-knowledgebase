---
title: Badge and RFID Cloning
summary: How proximity and RFID access badges get cloned, why legacy low-frequency systems are still the common case, and the covert-entry kit a physical operator carries alongside a cloned badge.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/clone_access_badge/SKILL.md
external: []
last_verified: 2026-12-12
---

# Badge and RFID Cloning

> **In short:** Most building access badges still use a frequency and protocol designed decades ago with no encryption: the card answers any reader that asks, in the clear. A handheld reader-writer can capture that answer and reproduce it on a blank card, which is why badge cloning remains one of the most reliable findings in a physical assessment.

## Why cloning works at all

Access badges are, for most installations, "the single factor of security that stands between us and the inside of a building, a server room or an office," and the security the underlying RFID systems provide is often lacking.[^nviso] The most common deployment, even years after the weakness became public knowledge, is the low-frequency 125kHz proximity card. Bishop Fox's Francis Brown, who has researched and demonstrated this repeatedly at Black Hat and DEF CON, put it directly: "the large majority of physical access control systems out there are still legacy 125KHz proximity card deployments."[^eweek] The core flaw is that these cards broadcast their identifier unauthenticated to any reader in range — in Brown's words, "if the card gets close enough to a card reader, it just starts yelling out its ones and zeroes."[^eweek]

## The cloning process (concept level)

A documented walkthrough from NVISO Labs, performed during an authorized red-teaming assignment, shows the shape of the technique: "Specialised hardware is required to clone existing RFID cards, this hardware can easily be obtained and is relatively inexpensive."[^nviso] Using a Proxmark3 — the de facto standard tool for this work — the process is: scan an unknown card to identify its frequency and protocol, read back its stored identifier, then write that identifier onto a blank, rewritable card. NVISO's own example used a "T55x7" blank, described as "a type of card that is extremely versatile and supports multiple encoding formats of the majority of 125 Khz RFID tag transponders," which let their cloned card emulate the original badge.[^nviso] High-frequency systems (13.56MHz, including some MIFARE and iCLASS deployments) use the same low-frequency-style unauthenticated response in many installations, which is why Bishop Fox's research extended the same style of attack from legacy 125KHz systems to newer iCLASS readers.[^eweek]

The read itself doesn't require touching the card. Capturing a badge's signal from a short distance — a reader built into a bag, a jacket or a courier's clipboard, read as someone walks past — is the step that makes cloning a covert-entry technique rather than a lab exercise; writing the captured ID to a blank card is the fast, mechanical part that follows.

## Where this sits in a covert-entry kit

A badge clone rarely stands alone. On an authorized engagement, an operator's kit built around badge capture typically pairs with:

- **A drop device for persistence.** See [covert devices and drop boxes](covert_devices_and_drop_boxes.md) for leaving something behind that keeps working after the operator leaves.

## Defenses

- **Encrypted, mutually authenticated credentials** (modern smartcard standards that challenge-response rather than broadcast an ID) remove the core weakness that makes cloning trivial. Migrating off legacy 125KHz deployments is the single highest-value fix a report can recommend.
- **Reader placement and shielding** reduce the read range an attacker can exploit covertly, though this is a mitigation, not a fix, for an unauthenticated protocol.
- **Anomaly detection on badge use** (same badge used at two doors in a window too short to have walked between them, a badge used far outside its normal pattern) can catch a cloned credential in use even when the clone itself succeeded.

## Rules

Badge capture and cloning touch another person's property (the badge, its signal) and another organization's access-control system. This subdomain's skill — [clone_access_badge](../../../skills/offensive_security/physical/clone_access_badge/SKILL.md) — gates every step behind written authorization naming the specific badge population and reader systems in scope; captured credential data is handled as client data (see [physical safety and legal](physical_safety_and_legal.md)) and never kept beyond what the report needs.

## References

[^nviso]: NVISO Labs, *A Practical Guide to RFID Badge Copying*, 11 January 2017. https://blog.nviso.eu/2017/01/11/a-practical-guide-to-rfid-badge-copying/ (accessed 2026-12-12).
[^eweek]: eWeek, *Hacking RFID Tags Is Easier Than You Think: Black Hat*, interview with Francis Brown, Bishop Fox, updated 28 September 2016. https://www.eweek.com/security/hacking-rfid-tags-is-easier-than-you-think-black-hat (accessed 2026-12-12).
