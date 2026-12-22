---
title: Threat Intelligence and Adversary Emulation
summary: "How threat intelligence turns a red team test into an emulation of a specific adversary: choosing the actor, mapping its behavior to MITRE ATT&CK, writing scenarios with room to improvise, and the limits of the method."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/emulate_adversary/SKILL.md
external: []
last_verified: 2026-12-12
---

# Threat Intelligence and Adversary Emulation

> **In short:** Adversary emulation runs a test in the style of a specific, relevant threat actor, using published intelligence about how that actor behaves, so defenders learn whether they would detect *that* behavior. MITRE ATT&CK supplies the shared vocabulary. The scenario is a plan with room to improvise, not a script, and no emulation covers every technique.

A generic attack tells a client whether *an* attacker could succeed. Emulation asks whether the attacker most likely to come for them would. [Engagement types](engagement_types.md) places it among the other kinds of test; this article covers how it is built.

## Why start from intelligence

MITRE's ATT&CK paper defines adversary emulation as applying "cyber threat intelligence about specific adversaries and how they operate to emulate that threat", and says it focuses on whether an organization can verify detection or mitigation of the activity at all applicable points in its lifecycle.[^philo] TIBER-EU makes the same step a separate role: a threat-intelligence provider produces a targeted report on the entity with attack scenarios, which the red team provider develops and executes.[^tiberphases] PTES puts it earlier, in threat modeling, which it says enables the tester to emulate the "tools, techniques, capabilities, accessibility and general profile of the attacker", and says the model should be built with the organization whenever possible, and from the attacker's view plus open-source information even in a black-box test.[^ptestm]

## ATT&CK as the shared language

ATT&CK is a knowledge base of adversary behavior based on real-world observation. It models tactics (the reason for an action), techniques and sub-techniques (how it is done) and procedures (a specific implementation seen in the wild).[^start] Its Enterprise matrix currently lists 15 tactics, from Reconnaissance and Resource Development through Credential Access, Lateral Movement and Command and Control to Exfiltration and Impact.[^tactics] MITRE says ATT&CK "provides a common language and framework that red teams can use to emulate specific threats and plan their operations."[^start]

Intelligence enters through **Groups**: "activity clusters that are tracked by a common name in the security community." The catalogue warns that one group may carry several names, that organizations' definitions overlap and disagree, and that it records only a subset of each group's technique use; it says "We do not represent these names as exact overlaps and encourage analysts to do additional research."[^groups] Treat a group page as a starting point to verify against the original reports it cites.

## From reports to a plan

MITRE built prototype emulation plans from public threat reports. Its APT3 plan comes with a field manual that breaks out, command by command, what the group is known to do, and MITRE wrote that "We wanted operators to behave generally like a specific adversary (sticking to that adversary's known TTPs and behaviors), but having some latitude in actual implementation."[^plans] It also notes that many threat reports say little about how attackers chain techniques together or operate on the keyboard, so the plan strings the tactics together from general red teaming experience.[^plans]

TIBER-EU says the same about scenarios: they "are not a prescriptive playbook which must be followed precisely during the test"; if blocked, the red team uses creativity as advanced attackers would. It also asks the red team not to copy past incidents but to combine the techniques of several relevant actors.[^tiberscen] Where a test stalls because of time limits or because the defenders did well, the white team can grant a *leg-up* (access to continue to the next target), and the leg-up is logged.[^tiberscen]

*AI synthesis of the sources above; not yet verified by the maintainer.*

1. **Pick the actor** from the client's sector, assets and known threats; record why.
2. **Collect public reporting** on the actor and note what each report says about initial access, movement, tooling and objectives.
3. **Map behavior to ATT&CK** tactics and techniques; mark each as reported, inferred or assumed.
4. **Set objectives** (the flags): the systems, data or processes the actor would want.
5. **Write scenarios** with alternatives per phase, and decide which steps use the actor's own tools and which equivalents.
6. **Agree safety limits** (for example, ransomware is *emulated*: reversible, non-destructive and on agreed systems only; see [deconfliction and safety](deconfliction_and_safety.md)).
7. **Run, log with timestamps, and map results back** to techniques for the defenders' detection review.

## Intelligence-led red team programs

Several financial and government bodies publish their own programs for threat-led testing. They are public programs from different owners, each with its own scope and rules; none is *the* standard, and entering one is a matter for the owner's rules, not for this article. Each shares the pattern above: intelligence first, then a red team test of live systems under governance.

| Program | Owner | What the source says |
|---|---|---|
| TIBER-EU | European Central Bank | Governance framework for threat-intelligence-based ethical red teaming; see above.[^tiberphases] |
| CBEST | Bank of England, PRA and FCA (UK) | "CBEST is an intelligence-led security testing framework." Run since 2014 for firms and financial market infrastructures.[^cbest] |
| STAR-FS / CREST STAR | CREST, with the Bank of England, PRA and FCA (UK) | CREST's STAR is intelligence-led penetration testing; STAR-FS is the financial-sector framework, and its guide says "STAR-FS is more than a penetration test."[^starfs] |
| GBEST | UK Cabinet Office, with NCSC validation | "GBEST is a new scheme based on the CBEST model and is being rolled out across UK Government Departments." Each department owns its exercise.[^gbest] |
| CORIE | Council of Financial Regulators (Australia) | "CORIE is a program of exercises aiming to assess a financial institution's cyber resilience."[^corie] |
| iCAST | Hong Kong Monetary Authority | The third stage of its Cyber Resilience Assessment Framework, a test of the institution's resilience by simulating real-life cyber attacks using relevant cyber intelligence.[^hkma] |
| AASE | Association of Banks in Singapore (ABS) | The ABS guidelines describe Adversarial Attack Simulation Exercises as sanctioned, planned, risk-managed, objective-driven assessments that simulate highly sophisticated targeted attacks.[^aase] |
| TLPT under DORA | EU supervisory authorities (ESAs, with the ECB) | DORA Article 26(11) tasks the ESAs to write regulatory technical standards for threat-led penetration testing "in accordance with the TIBER-EU framework."[^dora] |

The ABS guidelines also list other national frameworks beside these, including the G-7 fundamental elements for threat-led penetration testing.[^aase] Check the owner's current document before relying on any row; versions change.

## Limits

- MITRE's paper says coverage of every ATT&CK technique is unrealistic, and that ATT&CK is not a checklist.[^philo]
- ATT&CK separates itself from the Cyber Kill Chain: they are complementary, ATT&CK describes behavior at a lower level, and its tactics are unordered while the kill chain is an ordered sequence.[^faq] See [frameworks and standards](frameworks_and_standards.md).
- The same paper says red teaming without known threat intelligence aims at the end objective without being detected; emulation is the intelligence-led variant, so the two give different evidence.[^philo]

## References

[^philo]: MITRE, *MITRE ATT&CK: Design and Philosophy*, March 2020, ATT&CK Use Cases and section 2.1 ATT&CK Coverage. https://attack.mitre.org/docs/ATTACK_Design_and_Philosophy_March_2020.pdf (accessed 2026-12-12).
[^tiberphases]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, section 1.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptestm]: The PTES Team, *Threat Modeling*, in *The Penetration Testing Execution Standard*, 2016 (an unofficial fork; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/threat_modeling.html (accessed 2026-12-12).
[^start]: MITRE, *Get Started*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/ (accessed 2026-12-12).
[^tactics]: MITRE, *Enterprise tactics*, MITRE ATT&CK. https://attack.mitre.org/tactics/enterprise/ (accessed 2026-12-12).
[^groups]: MITRE, *Groups*, MITRE ATT&CK. https://attack.mitre.org/groups/ (accessed 2026-12-12).
[^plans]: MITRE, *Adversary Emulation Plans*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/adversary-emulation-plans/ (accessed 2026-12-12).
[^tiberscen]: TIBER-EU Framework (as above), sections 5 (the RT provider) and 9 (red team testing). https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^faq]: MITRE, *FAQ*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/faq/ (accessed 2026-12-12).
[^cbest]: Bank of England, *CBEST Threat Intelligence-Led Assessments: Implementation Guide*. https://www.bankofengland.co.uk/financial-stability/operational-resilience-of-the-financial-sector/cbest-threat-intelligence-led-assessments-implementation-guide (accessed 2026-12-12).
[^starfs]: Bank of England, PRA, FCA and CREST, *STAR-FS Implementation Guide*, March 2024. https://www.bankofengland.co.uk/-/media/boe/files/financial-stability/star-fs-implementation-guide-march-2024.pdf (accessed 2026-12-12); CREST, *Red Teaming*. https://www.crest-approved.org/discipline/red-teaming (accessed 2026-12-12).
[^gbest]: CREST, *GBEST*. https://www.crest-approved.org/membership/gbest/ (accessed 2026-12-12). A secondary source: no official Cabinet Office page could be fetched.
[^corie]: Council of Financial Regulators, *Cyber Operational Resilience Intelligence-led Exercises (CORIE) Framework*, July 2022. https://cfr.gov.au/publications/policy-statements-and-other-reports/2022/revised-corie-framework-rollout/cyber-operational-resilience-intelligence-led-exercises-corie-framework.html (accessed 2026-12-12).
[^hkma]: Hong Kong Monetary Authority, *Cybersecurity Fortification Initiative*, circular of 21 December 2016. https://brdr.hkma.gov.hk/chi/doc-ldg/docId/getPdf/20161221-1-EN/20161221-1-EN.pdf (accessed 2026-12-12).
[^aase]: Association of Banks in Singapore, *Red Team: Adversarial Attack Simulation Exercises Guidelines*, September 2024. https://www.abs.org.sg/docs/library/abs-red-team-adversarial-attack-simulation-exercises-guidelines----september-2024.pdf (accessed 2026-12-12).
[^dora]: European Supervisory Authorities, *Final Report: Draft RTS specifying elements related to threat led penetration tests under Article 26(11) of Regulation (EU) 2022/2554*, JC 2024 29. https://www.eba.europa.eu/sites/default/files/2024-07/427a52cf-5772-4b69-8eb5-d121c90c470a/JC%202024-29%20-%20Final%20report_DORA%20RTS%20on%20TLPT.pdf (accessed 2026-12-12).
