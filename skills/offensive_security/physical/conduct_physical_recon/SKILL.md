---
name: conduct_physical_recon
description: >
  Case a physical site before any entry attempt: open-source research, then
  on-site pattern-of-life observation, feeding an entry plan. Use after a
  physical assessment's scope is authorized and before any breach or badge
  cloning is attempted.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/physical/physical_recon_and_surveillance.md
external:
  - path: ../../../../wiki/offensive_security/recon/README.md
    by: author
    summary: >
      The technical/OSINT recon subdomain this skill's Phase 1 overlaps with.
---

# Conduct Physical Recon

**Use this when:** a physical assessment's scope is authorized ([plan_physical_assessment](../plan_physical_assessment/SKILL.md) is done) and you're building the site picture an entry attempt depends on.

## Rules
- **Authorization gate.** Act only within the premises and dates the engagement's written scope covers. Recon of a location not in scope — even passively, even from public sources — is out of bounds.
- **OSINT first, on-site second.** Collect from public sources before going near the site; use the site visit to validate what OSINT found, not to discover it from scratch.
- **Carry no breach tools during recon.** A tester stopped during pattern-of-life observation with no lockpicks, cloning hardware or drop devices on them is in a materially safer position than one stopped holding any of it.
- **Multiple sources, cross-checked.** A single source (one job posting, one photo) is a lead, not a fact, until corroborated.

## Steps
1. **OSINT pass:** map the target's location, every visible access point (doors, gates, windows), CCTV placement, and visible access-control hardware (badge readers) from satellite/street imagery, public filings, and the target's own public presence.
2. **People and schedule pass:** mine job postings for shift patterns and guard presence, and social media/employee reviews for badge designs, layout leaks, and routine (lunch, smoke breaks, deliveries).
3. **On-site validation:** observe the site in person to confirm OSINT (parking patterns, patrol timing, lighting, camera coverage) without carrying any breach equipment. Take notes and photos; bring a printed map.
4. **Synthesize a plan:** from the confirmed picture, plot multiple candidate ingress points and time windows, an exit/rendezvous plan if the team splits, and a communication plan reaching the project manager and the client's point of contact.
5. **Rehearse and check equipment** before handing the plan to [attempt_covert_entry](../attempt_covert_entry/SKILL.md).

## Decisions
- If OSINT and on-site observation disagree → trust on-site observation, and note the discrepancy (stale job posting, renovated entrance) in the plan.
- If a lead can't be corroborated by a second source → flag it as unverified rather than building the plan on it alone.
- If the site visit reveals something materially out of scope (e.g. a third-party tenant not covered by the authorization) → stop and return to [plan_physical_assessment](../plan_physical_assessment/SKILL.md) before proceeding.
- If unsure → grill the maintainer.
