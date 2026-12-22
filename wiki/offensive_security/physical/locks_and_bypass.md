---
title: Locks and Bypass
summary: How locks fail — picking, bypass and bumping, at the concept level a tester needs to assess a control and report on it — plus what defeats each attack, and the jurisdiction-neutral legal picture for carrying the tools.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md
external: []
last_verified: 2026-12-12
---

# Locks and Bypass

> **In short:** A lock is a simple device asked to do a hard job: keep unauthorized people out while still letting authorized people in.[^ollam] That tension is where every attack lives. Picking manipulates the lock's own mechanism; bypass skips the mechanism and attacks the latch, the shim, or the installation around it; bumping exploits momentum rather than skill. Each has a known, named defense. None of it is legal or appropriate to attempt outside a written, authorized engagement.

Deviant Ollam, in a widely cited Black Hat briefing on physical security, opens from exactly this tension: locks are "very simplistic devices that are employed to address very a straightforward problem," but the ideal solution — a structure with no openings at all — is "impractical in the real world" because security also has to allow "occasionally allowing authorized people in."[^ollam] Every lock on every door is a compromise between those two goals, and a physical assessment's job is to find where a given compromise actually sits.

## Picking vs. bypass: a real but blurry line

Locksmith technique is commonly sorted into three categories: picking (manipulating the pins or wafers by hand or with a tool that simulates the key), bypassing (exploiting a weakness to get past the locking mechanism without operating it), and destructive entry.[^wikibooks] Wikipedia's article on the second category defines a lock bypass as "a technique in lockpicking, of defeating a lock through unlatching the underlying locking mechanism without operating the lock at all," noting that because the mechanism itself is never manipulated, "this could technically not be considered lockpicking at all" even though it belongs to the same toolkit.[^bypass]

Common bypass families, named at the concept level:

- **Latch bypass ("loiding"/shimming):** a thin, stiff tool slipped between a door and its frame operates a self-closing latch directly, never touching the lock cylinder. Padlocks have their own version: "Padlocks may be bypassed by shimming, where one inserts a sprung steel device to retract the spring-loaded catch that restrains the shackle."[^bypass]
- **Decoding/impressioning:** a soft or malleable blank is worked in the keyway until the pins mark it, revealing the key's cuts without picking the pins directly.
- **Installation bypass:** attacking the door, frame or hardware around the lock rather than the lock itself — a weak strike plate, a hollow door, a hinge on the wrong side.

Bumping sits in its own category, because it depends on physics rather than skill: "Bump keying requires little more than a specialized key. Skill and training are rather immaterial to successful execution of this attack."[^ollam] A specially cut key, struck sharply while inserted, transfers kinetic energy up through the pin stack the way a cue ball transfers it through touching billiard balls, briefly clearing the shear line.[^ollam]

## What actually stops each attack

A report on a lock finding is only useful if it names the control that would have closed the gap, not just the gap:

| Attack | What defeats it |
|---|---|
| Latch/shim bypass | A true deadbolt, where "the locking mechanism and bolt are operated by the key," prevents the device from being opened "without the locking mechanism itself being properly operated."[^bypass] |
| Bumping | Sidebar mechanisms that don't respond to simple pin manipulation (cited by Ollam as resisting bumping entirely in some product lines[^ollam]), or "trap pins" that seize the lock when bumped or picked, at the cost of needing to be drilled out afterward.[^ollam] |
| Picking | High-security pin profiles and dimple/sidebar designs raise the skill and time required; none of them make picking impossible, only slower and noisier. |
| Any of the above | Installation quality — solid-core doors, deep-set hardware, round bar stock in the bolt to resist cutting[^ollam] — matters as much as the lock itself. |

## Legality of carrying the tools

Framed jurisdiction-neutral, because the specifics vary by country and even by state or province: most jurisdictions that restrict lockpicking or bypass tools tie the restriction to *intent* — possessing the tools with intent to commit burglary or trespass — rather than banning possession outright, and several carve out an exemption for licensed locksmiths and similar professionals. A handful of jurisdictions restrict possession more broadly regardless of intent. None of this is a substitute for written authorization: on an engagement, the thing that actually removes any question of criminal intent is the client's signed authorization and the tester's ability to produce it on demand, not a claim of professional status. See [physical safety and legal](physical_safety_and_legal.md) for what that document needs to say and who needs to sign it.

## Further reading

- Deviant Ollam, *Ten Things Everyone Should Know About Lockpicking & Physical Security* — the full ten-point structure behind this page, with product-specific detail on high-security mechanisms.

## References

[^ollam]: Deviant Ollam, *Ten Things Everyone Should Know About Lockpicking & Physical Security*, Black Hat Europe, 2008, pp. 1, 10–11. https://www.blackhat.com/presentations/bh-europe-08/Deviant_Ollam/Whitepaper/bh-eu-08-deviant_ollam-WP.pdf (accessed 2026-12-12).
[^bypass]: Wikipedia contributors, *Lock bypass*, Wikipedia, accessed 2026-12-12. https://en.wikipedia.org/wiki/Lock_bypass (accessed 2026-12-12).
[^wikibooks]: Wikibooks contributors, *Locksmithing/Techniques*, Wikibooks. https://en.wikibooks.org/wiki/Locksmithing/Techniques (accessed 2026-12-12).
