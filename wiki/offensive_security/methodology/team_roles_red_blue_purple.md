---
title: "Team Roles: Red, Blue, White and Purple"
summary: "What each team does in an engagement, how the white team (control group) differs from red and blue, how purple works as a collaboration rather than a fourth team, and the roles TIBER-EU adds."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/plan_engagement/SKILL.md
external: []
last_verified: 2026-12-12
---

# Team Roles: Red, Blue, White and Purple

> **In short:** Red attacks, blue defends, and a small white team (the control group) knows the test is happening, sets and enforces the rules, and can stop it. Purple is red and blue working together, usually at the end. Every engagement needs a named person in each seat, including who can halt the test.

The colours come from exercise practice. NIST's glossary gives the definitions below, taken from CNSSI 4009; this article stays with them and adds the extra roles in TIBER-EU.

## The core teams

**Red team.** NIST: "A group of people authorized and organized to emulate a potential adversary's attack or exploitation capabilities against an enterprise's security posture." Its objective is to improve security by demonstrating the impact of successful attacks and showing what works for the defenders.[^red] The word *authorized* is part of the definition.

**Blue team.** NIST gives two senses. In an exercise it is the group defending the enterprise's systems against mock attackers, over a significant time, in a representative operational context, under rules "established and monitored with the help of a neutral group refereeing the simulation or exercise". In the second sense it is a group that performs operational vulnerability evaluations and provides mitigation advice, often used before a red team so the network is as secure as possible before testing.[^blue]

**White team.** Two NIST definitions: a small group with prior knowledge of unannounced red team activity that observes and "ensures the scope of testing does not exceed a pre-defined threshold"; and the group refereeing an engagement between red and blue, which enforces rules, observes, resolves problems, ensures the exercise does not cause operational problems for the defender's mission, helps set the rules of engagement, metrics and operational security procedures, and normally owns lessons learned and the post-engagement assessment.[^white] In practice the control group of the client is the white team.

## Purple

Purple is a way of working, not a separate kind of attacker. TIBER-EU adds a purple teaming element to the replay workshop after the test: the blue team and the red team provider work together to see which other steps the red team could have taken and how the blue team could have responded.[^purple] Some organizations run purple continuously, with red executing a technique and blue tuning detection immediately; the sources reviewed here describe only the replay form, so treat other forms as local practice.

## TIBER-EU's additional roles

For intelligence-led tests TIBER-EU lists the main stakeholders as the test control team (TCT) and its Team Test Manager (TTM), the white team and its lead (WTL), the blue team, the threat-intelligence provider, the red team provider, and a government intelligence agency or national cyber security centre where relevant.[^tiberroles]

- The **WTL** coordinates all test activity and engagement with the providers, and finalises scope, scenarios and risk management controls.[^tiberwtl]
- The **TTM** makes sure the test runs uniformly, under control and according to the framework, and agrees the scope and scenarios.[^tiberwtl]
- The **threat-intelligence provider** produces the targeted report, helps develop the attack scenarios, and handles new intelligence requirements as the test progresses.[^tiberti]
- The **red team provider** turns the scenarios into a plan and executes it, keeps the white team informed, and consults it at critical points.[^tiberrt]

The entity, not the provider, is responsible for the test and stays in control of the process.[^tibercontrol]

## Roles to fill on any engagement

*AI synthesis; not yet verified by the maintainer.*

| Role | Holds |
|---|---|
| Authorizing owner | Signs the scope and rules; accepts the risk |
| White team lead | Knows about the test; halt authority; escalation decisions |
| Red team lead | Plans, keeps within scope, approves each phase of activity |
| Operators | Execute; log; stop on the lead's or white team's word |
| Blue team | Defend as normal and, in a covert test, do not know |
| Emergency contacts | Reachable 24/7 on both sides ([deconfliction](deconfliction_and_safety.md)) |

## References

[^red]: NIST, *red team*, Computer Security Resource Center Glossary (source CNSSI 4009-2022). https://csrc.nist.gov/glossary/term/red_team (accessed 2026-12-12).
[^blue]: NIST, *blue team*, Computer Security Resource Center Glossary (source CNSSI 4009-2022). https://csrc.nist.gov/glossary/term/blue_team (accessed 2026-12-12).
[^white]: NIST, *white team*, Computer Security Resource Center Glossary (source CNSSI 4009-2022). https://csrc.nist.gov/glossary/term/white_team (accessed 2026-12-12).
[^purple]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, section 10.3 Red Team and Blue Team replay. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberroles]: TIBER-EU Framework (as above), section 5.2. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberwtl]: TIBER-EU Framework (as above), section 5.3 Test management. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberti]: TIBER-EU Framework (as above), section 5 (the TI provider). https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberrt]: TIBER-EU Framework (as above), sections 5 (the RT provider) and 9. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tibercontrol]: TIBER-EU Framework (as above), section 6.7. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
