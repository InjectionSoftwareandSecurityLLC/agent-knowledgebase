---
title: Physical Red Teaming
summary: What a physical security assessment is, what it sets out to prove, and how it fits inside a full-spectrum red team engagement alongside the social and technical layers.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/plan_physical_assessment/SKILL.md
external:
  - path: ../../../wiki/offensive_security/social_engineering/README.md
    by: author
    summary: >
      The people layer that physical assessments overlap with: pretexting, impersonation
      and influence used to talk past a human control rather than a mechanical one.
  - path: ../../../wiki/offensive_security/methodology/README.md
    by: author
    summary: >
      Engagement lifecycle, rules of engagement, and the authorization-and-scope gate
      that every physical action in this subdomain depends on.
last_verified: 2026-12-12
---

# Physical Red Teaming

> **In short:** A physical assessment tests whether a site's doors, badges, guards and sensors actually stop an unauthorized person, the same way a technical test checks whether a firewall rule actually blocks a packet. It is one layer of a full-spectrum red team engagement, not a separate hobby, and it only happens under written authorization naming the physical premises.

A red team engagement tests three layers of a target's defenses: the technology (networks, applications, endpoints), the people (social engineering), and the physical environment. NIST's technical testing guide, SP 800-115, describes physical security testing as a non-technical technique that "confirms the existence of physical security vulnerabilities by attempting to circumvent locks, badge readers, and other physical security controls, typically to gain unauthorized access to specific hosts."[^nist] The guide groups it with social engineering as a non-technical method of attack and says both lie outside its own (technical) scope, which is why physical tradecraft has its own body of practice rather than one NIST publication.[^nist]

PCI's guidance for its own penetration-testing requirement treats physical work as one line item inside a broader test, not a separate service: a sample engagement scope in its appendix lists network, application and social-engineering tests alongside "physical security assessment as a part of the penetration test."[^pci] Physical and social testing are extensions of the same engagement, chained together rather than run as a different service line.

## What it proves

A physical assessment answers a narrow, concrete question for the client: *if an unauthorized person reached this door, this badge reader, this desk, what would actually stop them?* It is not a facilities inspection or a compliance checklist. The deliverable is evidence — a photo from inside a restricted area, a cloned badge that opened a door, a drop box that phoned home — tied to the specific control that failed and the specific control that would have caught it.

## Where it sits in an engagement

Physical work is usually one workstream inside a larger assessment, chained to the other layers rather than run in isolation:

- **Recon feeds planning.** Open-source research and on-site observation (badge types, guard shift patterns, delivery schedules) shape which entry technique and which day make sense. See [physical recon and surveillance](physical_recon_and_surveillance.md).
- **Entry feeds access.** A successful tailgate, badge clone or lock bypass gets a tester, or a device, inside. See [entry techniques and bypass](entry_techniques_and_bypass.md), [locks and bypass](locks_and_bypass.md), and [badge and RFID cloning](badge_and_rfid_cloning.md).
- **Access feeds the network.** Once inside, a drop box or implant left on a wall jack or under a desk gives the technical team a foothold without a second visit. See [covert devices and drop boxes](covert_devices_and_drop_boxes.md), which cross-links to the `c2_and_infrastructure` subdomain for the callback side.
- **Alarms and sensors are the control being tested,** not an obstacle to defeat for its own sake — see [alarms and sensors](alarms_and_sensors.md).
- **Safety and legal gate every step.** See [physical safety and legal](physical_safety_and_legal.md); this is the hard gate in [plan_physical_assessment](../../../skills/offensive_security/physical/plan_physical_assessment/SKILL.md) and [attempt_covert_entry](../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md).

## The authorization gate

Every action described in this subdomain's wiki pages and skills runs only against premises and people a client has authorized in writing, within the agreed scope, dates and rules of engagement for that specific site — the same written-authorization gate the knowledgebase's `methodology` subdomain states for every offensive action. Physical testing carries extra weight here: an authorization that covers only the tenant, not the building owner, or only the IT department, not the officer who can actually bind the company, has caused real arrests (see [physical safety and legal](physical_safety_and_legal.md#when-authorization-was-not-enough)).

## References

[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody, Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, National Institute of Standards and Technology, September 2008, pp. 5-6, 5-7. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^pci]: PCI Security Standards Council, *Penetration Testing Guidance*, March 2015, p. 32 (sample engagement scope, appendix). https://listings.pcisecuritystandards.org/documents/Penetration_Testing_Guidance_March_2015.pdf (accessed 2026-12-12).
