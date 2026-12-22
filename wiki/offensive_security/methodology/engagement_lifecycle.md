---
title: Engagement Lifecycle
summary: "The phases of an authorized assessment from pre-engagement to reporting and retest, as three public standards lay them out, and a single working sequence that fits all of them."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/plan_engagement/SKILL.md
external: []
last_verified: 2026-12-12
---

# Engagement Lifecycle

> **In short:** Every standard splits an engagement into agreement before, testing during and reporting after. PTES names seven sections, NIST SP 800-115 four phases with reporting running alongside, and TIBER-EU three phases with a closing replay. The work that most often goes wrong is the first part: scope, permission and contacts agreed before anyone touches a target.

A lifecycle is a checklist of what must exist before the next step starts: no testing before the plan is approved, no report before the evidence is organized. The three sources below disagree only in how they cut the line between phases.

## PTES: seven sections

The Penetration Testing Execution Standard lists seven main sections: Pre-engagement Interactions, Intelligence Gathering, Threat Modeling, Vulnerability Analysis, Exploitation, Post Exploitation and Reporting.[^ptes] PTES describes them as running from the initial communication and reasoning behind a test, through the behind-the-scenes understanding of the organization, to the technical work and finally a report that makes sense to the customer. It says it gives no technical guidelines of its own; a separate technical guide accompanies it.[^ptes]

## NIST SP 800-115: four phases

NIST divides a penetration test into planning, discovery, attack and reporting, with the footnote that this is one of many acceptable ways to group the work.[^nistphases]

- **Planning.** "No actual testing occurs in this phase": rules are identified, management approval is finalized and documented, and goals are set.[^nistphases]
- **Discovery.** Information gathering and scanning, then vulnerability analysis against known weaknesses.[^nistdisc]
- **Attack.** Verify the suspected weaknesses by exploiting them. If an exploit gives more access, testers go back to discovery from the new position: NIST draws this as a loop between attack and discovery.[^nistattack]
- **Reporting.** It runs alongside the other three: the plan or rules of engagement come from planning, logs and periodic reports to administrators or management come from discovery and attack, and a final report gives vulnerabilities, a risk rating and mitigation guidance.[^nistrep]

## TIBER-EU: three phases for intelligence-led tests

TIBER-EU sets a mandatory three-phase process.[^tiberphases]

1. **Preparation.** Formal launch, the teams that manage the test, the scope (attested by the entity's board and validated by the authority) and procurement of the threat-intelligence and red team providers.
2. **Testing.** A threat-intelligence provider produces a targeted threat intelligence report setting out scenarios; the red team provider turns them into attack scenarios and runs the test against live systems, people and processes.
3. **Closure.** A red team test report, remediation planning, and a replay between red and blue teams.

The framework also describes an optional generic threat landscape phase before preparation.[^tiberphases]

## A working sequence

*AI synthesis of the three sources above, not yet verified by the maintainer.* A sequence that satisfies all three:

| Step | What exists when it is done | Skill |
|---|---|---|
| 1. Pre-engagement | Authorization, scope, [rules of engagement](rules_of_engagement_and_scoping.md), contacts | [scope_engagement](../../../skills/offensive_security/methodology/scope_engagement/SKILL.md) |
| 2. Threat modeling and intelligence | Who the realistic adversary is and what they would want | [emulate_adversary](../../../skills/offensive_security/methodology/emulate_adversary/SKILL.md) |
| 3. Reconnaissance and planning | A test plan approved against the scope | [plan_engagement](../../../skills/offensive_security/methodology/plan_engagement/SKILL.md) |
| 4. Execution | Logged activity, status updates, [deconfliction](deconfliction_and_safety.md) in place | [work_within_scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md) |
| 5. Reporting and replay | A report, a defender walk-through, evidence handled and destroyed per plan | (see the reporting subdomain) |
| 6. Retest | Fixes verified inside an agreed window | (see the reporting subdomain) |

PTES makes the retest a scoping matter: retesting is a common place for scope creep, so the contract should say that it happens within a set period after the final report is delivered.[^retest]

## References

[^ptes]: The PTES Team, *The Penetration Testing Execution Standard*, High Level Organization of the Standard, 2016 (an unofficial fork of the standard on Read the Docs; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/ (accessed 2026-12-12).
[^nistphases]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, section 5.2.1 Penetration Testing Phases and footnote 18. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistdisc]: NIST SP 800-115 (as above), section 5.2.1, the discovery phase. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistattack]: NIST SP 800-115 (as above), section 5.2.1, the attack phase and Figure 5-2. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistrep]: NIST SP 800-115 (as above), section 5.2.1, the reporting phase. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiberphases]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, sections 1.5 and 4. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^retest]: The PTES Team, *Pre-engagement Interactions*, section Specify Start and End Dates, in *The Penetration Testing Execution Standard*, 2016. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
