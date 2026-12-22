---
title: Physical Recon and Surveillance
summary: How a physical assessment casing phase moves from open-source research to on-site pattern-of-life observation before anyone attempts entry.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/conduct_physical_recon/SKILL.md
external:
  - path: ../../../wiki/offensive_security/recon/README.md
    by: author
    summary: >
      The technical/OSINT recon subdomain this page's Phase 1 overlaps with: domain,
      network and attack-surface mapping done the same way, applied to a building.
last_verified: 2026-12-12
---

# Physical Recon and Surveillance

> **In short:** Casing a site runs open-source research first, then on-site observation to confirm it, before anyone plans an entry. InGuardians' own figures put roughly 90% of a physical engagement's effort in intel gathering, pattern-of-life and planning, and only 10% in the actual breach and site exploitation.[^layer8]

Reconnaissance for a physical engagement is the same discipline as reconnaissance for a network: covertly collect everything that shapes the plan before acting. InGuardians, presenting their own field methodology, define it directly: "Reconnaissance (infosec) - gathering all of the information about the client (aka target) prior to the engagement," adding that "the main goal of recon - is to covertly collect data about the target."[^layer8] Their sources for that data are the same as any OSINT discipline: "OSINT, SE, digital or physical monitoring."[^layer8]

## Phase 1: pre-engagement OSINT

Before a tester sets foot near the site, open-source research narrows down what to expect. InGuardians call OSINT "your best friend for any physical or SE engagement," and recommend using multiple sources to cross-check results, because manual search is slow but tends to pay off.[^layer8]

What to collect, by category (after InGuardians' own list[^layer8]):

- **Location:** the target's footprint and surrounding area, every access point (doors, gates, windows), CCTV placement, and visible controls such as an RFID reader beside an entrance. Map sources: satellite and street-level imagery, government filings and records, and address-verification services.
- **People and schedule:** job postings reveal shift patterns, guard presence and open positions; employee reviews and social media (professional networking sites, photo-sharing apps, geotagged posts) leak badge designs, building layouts and daily routines. InGuardians cite real examples they found this way: blueprints posted on a company's own public page, and an employee livestreaming sensitive data from her desk.[^layer8]

Collected OSINT is not treated as fact until it is checked on-site: InGuardians' Phase 2 exists specifically to "validate the OSINT collected (maps, shift changes, etc.)."[^layer8]

## Phase 2: establishing a pattern of life

On-site observation — watching the target the way a surveillance team would — confirms what OSINT suggested and fills in what it couldn't show: whether the parking lot actually empties overnight, how security patrols move, where employees gather to smoke, how lighting and camera coverage interact after dark.[^layer8] InGuardians' practical advice: bring a printed map and a camera capable of good low-light shots, take thorough notes, and — critically — do not carry any breach tools during this phase. A tester caught during recon with no tools on them is in a different, far safer, position than one caught holding lockpicks or a cloned badge.

This phase is also where the operator practices tradecraft that belongs to the trade of surveillance itself: moving unremarkably, not lingering, varying position and timing, and reading the site's own security posture (does anyone question an unfamiliar car parked twice in a week?) without triggering it.

## Phase 3: analysis and planning

Recon output becomes a plan: multiple ingress routes plotted, multiple candidate breach points identified, a time window for each, an exit strategy and rendezvous point if the team is separated, and a communication plan reaching the project manager and the client's point of contact.[^layer8] InGuardians rate this "the most important phase," quoting the standard maxim: "Prior Planning Prevents Poor Performance."[^layer8] A rehearsal and an equipment check close out the phase before anyone moves to execution.

## Why the split matters

Recon and breach are different risk categories. Recon can usually be explained away or walked back; an attempted breach, caught mid-act, cannot. InGuardians' own effort split — roughly 90% recon/pattern-of-life/planning to 10% breach/exploitation[^layer8] — reflects that asymmetry: the fastest way to reduce risk during the physical part of the engagement is to spend most of the time before it, not during it. Carrying the signed authorization ("get out of jail card") only becomes relevant once the breach phase starts, which is also the point covered by [attempt_covert_entry](../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md)'s hard gate.

## Further reading

- [Physical Red Teaming](physical_red_teaming.md): how this recon phase fits the overall engagement.
- [Physical Safety and Legal](physical_safety_and_legal.md): what "get out of jail card" means and why it is not sufficient on its own.

## References

[^layer8]: Rob CurtinSeufert and Zlata Pavlova, *Recon Done Right: A Guide to a Successful Physical [Engagement]*, InGuardians, Layer 8 Conference, 8 October 2021, pp. 5, 6, 8, 10, 11, 13, 16. https://inguardians.com/wp-content/uploads/2021/10/Layer8_Recon_Done_Right_Physical_Edition.pdf (accessed 2026-12-12).
