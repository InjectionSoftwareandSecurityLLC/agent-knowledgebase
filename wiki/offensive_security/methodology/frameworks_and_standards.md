---
title: Frameworks and Standards
summary: "What MITRE ATT&CK, PTES, the Kill Chain models, NIST SP 800-115, OSSTMM, the OWASP Web Security Testing Guide, MITRE D3FEND and TIBER-EU each are, what question each answers, and which to use at which point of an engagement."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/plan_engagement/SKILL.md
  - ../../../skills/offensive_security/methodology/emulate_adversary/SKILL.md
external: []
last_verified: 2026-12-12
---

# Frameworks and Standards

> **In short:** These are public programs and standards from different owners, not rivals and not a single "the standard". ATT&CK describes *what adversaries do*, the Kill Chain describes *the order of an intrusion*, PTES and NIST SP 800-115 describe *how to run a test*, and TIBER-EU describes *how to run an intelligence-led red team test under governance*; OSSTMM and the OWASP guide give test-case detail, and D3FEND covers the defensive side. Pick by the question, and use ATT&CK as the common vocabulary when you report.

## MITRE ATT&CK

ATT&CK is a knowledge base of adversary behavior based on real-world observation. It organizes behavior as tactics (why), techniques and sub-techniques (how), and procedures (specific implementations), across Enterprise, Mobile and ICS domains.[^start] The Enterprise matrix currently lists 15 tactics.[^tactics] MITRE lists adversary emulation and red teaming as one of ATT&CK's use cases, saying it provides "a common language and framework that red teams can use to emulate specific threats and plan their operations."[^start]

**Use it** to describe, plan and report technique-level behavior, and to scope an emulation of a named group ([threat intelligence and emulation](threat_intel_and_adversary_emulation.md)). ATT&CK Navigator, a web tool for annotating the matrices, can be used for red/blue team planning among other things.[^tools] **Limits:** MITRE says coverage of every technique is unrealistic and ATT&CK is not a checklist,[^philo] and group pages record a subset of what each group does.[^groups]

## Lockheed Martin Cyber Kill Chain

Developed at Lockheed Martin, it is part of the company's Intelligence Driven Defense model and "identifies what the adversaries must complete in order to achieve their objective."[^lm] The model's founding paper defines the intrusion kill chain as "reconnaissance, weaponization, delivery, exploitation, installation, command and control (C2), and actions on objectives."[^hutchins] It was written for defenders: each phase maps to courses of action for detection, mitigation and response.[^hutchins]

**Use it** as a coarse sequence for storyboarding an operation and for explaining progress to non-technical readers. MITRE's FAQ says ATT&CK and the Kill Chain are complementary: ATT&CK is lower-level, and its tactics are unordered and need not all occur in one intrusion, while the Kill Chain uses ordered phases for high-level objectives.[^faq] **Limits:** it is a model of an intrusion, not a testing methodology; it says nothing about authorization, scope or reporting.

## PTES

The Penetration Testing Execution Standard has seven sections: pre-engagement interactions, intelligence gathering, threat modeling, vulnerability analysis, exploitation, post exploitation and reporting. It says it provides no technical guidelines for executing a test, and a separate technical guide accompanies it.[^ptes] Its pre-engagement section is the most detailed public description of scoping, rules of engagement, contacts and permission ([rules of engagement and scoping](rules_of_engagement_and_scoping.md)). PTES describes its own text as a v1.0 whose core elements were road tested for over a year, with a v2.0 planned to add intensity levels from routine web or network tests up to a full red team engagement.[^ptes] **Use it** as the checklist for a commercial penetration test and for the pre-engagement work of any test. **Note:** the version read here is an unofficial fork of the standard; the official site could not be fetched when this was written.

## NIST SP 800-115

*Technical Guide to Information Security Testing and Assessment* (Scarfone, Souppaya, Cody and Orebaugh, September 2008) covers review, target identification and analysis, and target vulnerability validation techniques, then planning and conducting an assessment. Its four-phase penetration test model (planning, discovery, attack, reporting), its assessment-plan guidance and its ROE template in Appendix B are the parts most used here.[^nist115] It is a US federal publication, but its method does not depend on any one jurisdiction's statutes. The document predates current cloud, identity and red team practice and does not cover physical or social engineering in depth; it says additional information on those lies outside its scope.[^nistphys] **Use it** for assessment planning, ROE templates and data-handling requirements, and when a client asks for a recognized standard to cite.

## TIBER-EU

The European Central Bank's framework for threat-intelligence-based ethical red teaming is a governance model for an intelligence-led red team test of live critical systems, run in three phases with named roles and risk controls ([engagement lifecycle](engagement_lifecycle.md), [team roles](team_roles_red_blue_purple.md)).[^tiber] **Use it** as a worked example of process controls for a high-risk red team test, even when no financial regulator is involved; its structure (white team, halt authority, leg-ups, replay) transfers.

## Unified Kill Chain

Paul Pols developed it in a master's thesis at Leiden University; his site says it "extends and combines existing models, such as Lockheed Martin's Cyber Kill Chain® and MITRE's ATT&CK™."[^ukc] It describes attacks as "phased progressions towards strategic objectives" and groups the phases into getting in, hacking through and taking it out.[^ukc] **Use it** when the single Kill Chain is too coarse and ATT&CK too unordered: it gives an ordered, longer-form model of a whole attack for planning and defensive discussion.

## OSSTMM

The Open Source Security Testing Methodology Manual is published by ISECOM. Its text describes "a methodology to test the operational security of physical locations, human interactions, and all forms of communication."[^osstmm] ISECOM presents it as a metrics-oriented methodology (it describes RAV scoring and a Security Test Audit Report) and a version 4 is described on its site as in progress.[^isecom] **Use it** where physical, human and wireless channels sit beside network testing, or where a client wants quantified results. The version read here is OSSTMM 3.

## OWASP Web Security Testing Guide

OWASP's project page describes the WSTG as producing "the premier cybersecurity testing resource for web application developers and security professionals." It is an OWASP flagship documentation project; v4.2 is the current release and a v5.0 is in development.[^wstg] **Use it** as the test-case catalogue for a web application assessment, alongside PTES or NIST SP 800-115 for the surrounding process.

## MITRE D3FEND

D3FEND is MITRE's countermeasure counterpart to ATT&CK. Its project page says "we created D3FEND, a framework in which we encode a countermeasure knowledge base, but more specifically, a knowledge graph," and that the graph can map countermeasures to offensive techniques.[^d3fend] It is funded by the US NSA Cybersecurity Directorate and managed by MITRE.[^d3fend] **Use it** in a purple-team or reporting step to turn an ATT&CK technique into the defensive measures a client could apply.

MITRE also publishes Engage, a framework for adversary engagement and deception; its pages could not be fetched when this was written, so it is only named here.

## Which to use when

| Question | Reach for |
|---|---|
| What is the process of a pen test, start to finish? | PTES, NIST SP 800-115 |
| What should the ROE and assessment plan contain? | NIST SP 800-115 Appendix B and section 6.5; PTES pre-engagement |
| Which adversary behaviors will we emulate and how will we label them? | ATT&CK |
| How do we explain the stages of an intrusion to a board? | Cyber Kill Chain |
| How do we explain a whole attack as ordered phases, beyond the Kill Chain? | Unified Kill Chain |
| Which tests cover physical, human and wireless channels, with metrics? | OSSTMM |
| What are the detailed test cases for a web application? | OWASP Web Security Testing Guide |
| Which defensive measures answer an ATT&CK technique? | MITRE D3FEND |
| How do we govern a high-risk, covert, intelligence-led test? | TIBER-EU, and the national programs in [threat intelligence and emulation](threat_intel_and_adversary_emulation.md) |

## References

[^start]: MITRE, *Get Started*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/ (accessed 2026-12-12).
[^tactics]: MITRE, *Enterprise tactics*, MITRE ATT&CK. https://attack.mitre.org/tactics/enterprise/ (accessed 2026-12-12).
[^tools]: MITRE, *ATT&CK Data & Tools*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/attack-data-and-tools/ (accessed 2026-12-12).
[^philo]: MITRE, *MITRE ATT&CK: Design and Philosophy*, March 2020, section 2.1 ATT&CK Coverage. https://attack.mitre.org/docs/ATTACK_Design_and_Philosophy_March_2020.pdf (accessed 2026-12-12).
[^groups]: MITRE, *Groups*, MITRE ATT&CK. https://attack.mitre.org/groups/ (accessed 2026-12-12).
[^lm]: Lockheed Martin, *Cyber Kill Chain*. https://www.lockheedmartin.com/en-us/capabilities/cyber/cyber-kill-chain.html (accessed 2026-12-12).
[^hutchins]: Eric M. Hutchins, Michael J. Cloppert and Rohan M. Amin, *Intelligence-Driven Computer Network Defense Informed by Analysis of Adversary Campaigns and Intrusion Kill Chains*, Lockheed Martin Corporation, section 3.2 Intrusion Kill Chain. https://www.lockheedmartin.com/content/dam/lockheed-martin/rms/documents/cyber/LM-White-Paper-Intel-Driven-Defense.pdf (accessed 2026-12-12).
[^faq]: MITRE, *FAQ*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/faq/ (accessed 2026-12-12).
[^ptes]: The PTES Team, *The Penetration Testing Execution Standard*, High Level Organization of the Standard, 2016 (an unofficial fork; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/ (accessed 2026-12-12).
[^nist115]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistphys]: NIST SP 800-115 (as above), section 5.2 Penetration Testing. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiber]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, sections 1.1 and 1.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ukc]: Paul Pols, *The Unified Kill Chain*. https://www.unifiedkillchain.com/ (accessed 2026-12-12).
[^osstmm]: ISECOM, *OSSTMM 3: The Open Source Security Testing Methodology Manual*, Instructions. https://www.isecom.org/OSSTMM.3.pdf (accessed 2026-12-12).
[^isecom]: ISECOM, *Research*. https://www.isecom.org/research.html (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Web Security Testing Guide*, project page. https://owasp.org/projects/web-security-testing-guide (accessed 2026-12-12).
[^d3fend]: MITRE, *About the D3FEND Knowledge Graph Project*, MITRE D3FEND. https://d3fend.mitre.org/about/ (accessed 2026-12-12).
