---
title: Engagement Types
summary: "How a vulnerability assessment, a penetration test, a red team operation, adversary emulation and a purple team exercise differ in goal, realism and who knows about them, and how to choose between them."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/plan_engagement/SKILL.md
  - ../../../skills/offensive_security/methodology/emulate_adversary/SKILL.md
external: []
last_verified: 2026-12-12
---

# Engagement Types

> **In short:** The names describe different questions. A vulnerability assessment asks *what is weak*, a penetration test asks *what can an attacker do with those weaknesses*, a red team operation asks *can the organization detect and stop a goal-driven attack*, adversary emulation asks the same about *one specific threat actor*, and a purple team exercise does it with defenders watching and learning. Pick the type from the question the client needs answered.

"Red team" is used loosely, and sources disagree on the edges. This article gives each source's own wording, then a practical way to choose. It covers all three layers of an organization (people, process and technology): none of the types below is limited to networks, and physical entry and social engineering are normal parts of the harder ones.

## The types

| Type | Question it answers | Typical shape |
|---|---|---|
| Vulnerability assessment | Where are the weaknesses? | Broad, mostly automated, no exploitation |
| Penetration test | What can an attacker actually do with them? | Bounded scope, exploitation allowed, defenders usually told |
| Red team operation | Can we detect and stop an attack aimed at a real objective? | Goal-driven, long, defenders mostly unaware |
| Adversary emulation | Can we detect and stop *this* actor's known behavior? | A red team operation driven by threat intelligence |
| Purple team exercise | How do offense and defense improve together? | Red and blue work side by side, step by step |

### Vulnerability assessment

NIST defines it as a "Systematic examination of an information system or product to determine the adequacy of security measures, identify security deficiencies" and the glossary definition goes on to cover predicting and confirming the effect of changes.[^va] NIST SP 800-115 places vulnerability scanning among its target identification and analysis techniques, a step *before* validation by exploitation.[^nist115] The output is a list, not a proof of impact.

### Penetration test

NIST SP 800-115 says "Penetration testing is security testing in which assessors mimic real-world attacks to identify methods for circumventing the security features of an application, system, or network."[^pen] It chains weaknesses together to gain more access than one flaw gives, and can also measure how well defenders detect and respond. The same section warns that systems can be damaged during the work and that the test should be performed "only after careful consideration, notification, and planning."[^pen]

### Red team operation

NIST's glossary (from CNSSI 4009) defines the red team as "A group of people authorized and organized to emulate a potential adversary's attack or exploitation capabilities against an enterprise's security posture."[^redteam] The aim it gives is to improve security by demonstrating the impact of successful attacks and showing what works for the defenders. The defining difference from a penetration test, in the TIBER-EU framework's words, is breadth: penetration tests "do not assess the full scenario of a targeted attack against an entire entity", meaning its people, processes and technologies together.[^tiber]

### Adversary emulation

MITRE's ATT&CK design paper defines adversary emulation as "The process of assessing the security of a technology domain by applying cyber threat intelligence about specific adversaries and how they operate to emulate that threat."[^philo] Its focus is verifying detection and mitigation of that actor's behavior across its lifecycle. [Threat intelligence and adversary emulation](threat_intel_and_adversary_emulation.md) covers how it is run.

### Purple team exercise

TIBER-EU describes the purple element as an add-on to the closing replay: the blue team and the red team provider work together to see which other steps the red team could have taken and how the blue team could have responded.[^tiberpurple] Used this way, purple is a collaboration mode rather than a separate kind of attacker. [Team roles](team_roles_red_blue_purple.md) covers who sits where.

## Perspectives

**Is red teaming intelligence-led?** Sources draw the line in different places.

- MITRE's ATT&CK paper separates the two: it defines red teaming as "Applying an adversarial mindset without use of known threat intelligence for the purpose of conducting an exercise", with the end objective pursued without being detected.[^philo] Intelligence-led work is the separate adversary-emulation use case.
- TIBER-EU defines its red team test as intelligence-led from the start: the testers mimic the techniques of real threat actors that threat intelligence says pose a genuine threat to the entity.[^tiber]
- NIST's definition names no intelligence requirement and speaks of emulating a *potential* adversary.[^redteam]

When a client says red team, ask which of these they mean and write the answer into the scope.

## Choosing

*AI interpretation, not yet verified by the maintainer.*

- Need an inventory of weaknesses, or the defenders have never been tested: **vulnerability assessment**, then penetration test.
- Need proof of impact on a defined system, and defenders may be told: **penetration test**.
- Need to know whether the security team notices a realistic attack on an objective that matters: **red team operation**, with a small group (the control group) knowing about it.
- Have a named threat actor on the risk register, or a regulator or board that asks for one: **adversary emulation**.
- Have a security team that is already detecting and wants to tune faster: **purple team exercise**.

Whatever the type, the permission, scope and stop conditions are written down first ([authorization](authorization_and_legal_basis.md), [rules of engagement and scoping](rules_of_engagement_and_scoping.md)).

## References

[^va]: NIST, *vulnerability assessment*, Computer Security Resource Center Glossary (sources CNSSI 4009-2022 and NIST SP 800-30 Rev. 1). https://csrc.nist.gov/glossary/term/vulnerability_assessment (accessed 2026-12-12).
[^nist115]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, sections 4 and 5. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^pen]: NIST SP 800-115 (as above), section 5.2 Penetration Testing. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^redteam]: NIST, *red team*, Computer Security Resource Center Glossary (source CNSSI 4009-2022). https://csrc.nist.gov/glossary/term/red_team (accessed 2026-12-12).
[^tiber]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, sections 1.1 and 2.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberpurple]: TIBER-EU Framework (as above), section 10.3 Red Team and Blue Team replay. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^philo]: MITRE, *MITRE ATT&CK: Design and Philosophy*, March 2020, ATT&CK Use Cases. https://attack.mitre.org/docs/ATTACK_Design_and_Philosophy_March_2020.pdf (accessed 2026-12-12).
