---
title: Entry Techniques and Bypass
summary: Tailgating and piggybacking as distinct techniques, the social norms that make them work, door/latch bypass at the professional concept level, and the controls that defeat each.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md
external:
  - path: ../../../wiki/offensive_security/social_engineering/README.md
    by: author
    summary: >
      The pretexting and influence techniques (uniforms, props, confidence) that make
      piggybacking and tailgating work on a human guard or receptionist rather than a lock.
last_verified: 2026-12-12
---

# Entry Techniques and Bypass

> **In short:** Most unauthorized entries don't defeat a lock at all — they walk through a door someone else opened. Tailgating follows an authorized person without their knowledge; piggybacking gets that person to open the door on purpose, usually by triggering an ordinary social reflex like holding a door for someone carrying boxes. Door and latch bypass are the mechanical equivalent: skip the lock's own mechanism and attack the gap around it.

## Tailgating vs. piggybacking

The two terms are often used loosely, but professional usage draws a consent line. Piggybacking "refers to when a person tags along with another person who is authorized to gain entry into a restricted area," and that act is piggybacking specifically when it carries the authorized person's knowledge or consent; the same act without consent is tailgating.[^wiki] As Wikipedia's entry puts it: "'Tailgating' implies no consent (similar to a car tailgating another vehicle on a road), while 'piggybacking' usually implies consent of the authorized person, similar to a person giving another person a piggyback on their shoulders."[^wiki]

Other sources draw the line differently — some reserve "piggybacking" for the unknowing case and "tailgating" for the deliberate follow — so a report should state which definition it is using rather than assume the reader shares it.

The technique reached public attention in 1999 when an airport security study "showed that the majority of undercover agents attempting to pass through checkpoints, bring banned items on planes, or board planes without tickets were successful," with piggybacking identified as one of the methods used to enter off-limits areas.[^wiki]

## Why it works: social engineering at a door

Piggybacking's reliability comes from exploiting ordinary courtesy rather than any technical weakness: "piggybacking is commonly enabled through the exploitation of social norms, such as an employee politely holding the door open for an attacker who is holding a large package, and is dressed in a reflective work vest."[^wiki] A believable prop (a package, a coffee tray, a toolbox), a plausible costume (a delivery or maintenance uniform), and simple confidence are usually enough — the door-holder's own politeness does the rest. This overlaps directly with the `social_engineering` subdomain: pretexting supplies the story, physical tradecraft supplies the doorway.

## Door and latch bypass (concept level)

Separate from picking a lock's internal mechanism (see [locks and bypass](locks_and_bypass.md)), a door assembly can be bypassed at the installation level:

- **Latch manipulation ("loiding"):** a thin, stiff tool worked into the gap between a door and its frame can directly push back a spring-loaded latch on a self-closing door, bypassing the lock cylinder entirely rather than operating it.
- **Gap and hardware exploitation:** door gaps large enough to reach a lever handle, exposed hinge pins on the unsecured side, or a crash bar or electronic strike that releases from a signal reachable through a gap, all bypass the lock without touching it.
- **Request-to-exit and motion sensors:** interior sensors meant to release a door for people leaving can sometimes be triggered from outside the controlled space (a straw or wire reaching a PIR sensor through a door gap is the commonly cited example in professional write-ups), defeating the access control without defeating the lock or the badge reader.

## What defeats each technique

| Technique | Control that actually stops it |
|---|---|
| Tailgating / piggybacking | A "challenge culture" where staff are trained and empowered to question an unfamiliar person following them in, plus physical controls — turnstiles, speed gates, mantraps — that only let one credential through per read. Wikipedia notes such devices "rely on magstripes, infrared, or lidar detection systems to discourage unauthorized access."[^wiki] |
| Latch/gap bypass | Door and frame hardware that closes the physical gap (astragals, door sweeps), and door-position/forced-entry sensors that alarm on a latch opening without a valid credential read (see [alarms and sensors](alarms_and_sensors.md)). |
| Request-to-exit abuse | Sensor placement that can't be reached from outside the controlled space, and interlocking the request-to-exit signal with the door position sensor so a bypass still triggers an alarm. |

A finding is only actionable when it's written against this table: which technique worked, and which specific control in the second column was missing or misconfigured — never just that the door wasn't secure.

## Further reading

- [Locks and Bypass](locks_and_bypass.md): the cylinder-level techniques (picking, shimming, bumping) this page's door/latch bypass complements.
- [Physical Recon and Surveillance](physical_recon_and_surveillance.md): identifying which entry technique fits a given site before attempting one.

## References

[^wiki]: Wikipedia contributors, *Piggybacking (security)*, Wikipedia (also titled "Tailgating (security)"). https://en.wikipedia.org/wiki/Tailgating_(security) (accessed 2026-12-12).
