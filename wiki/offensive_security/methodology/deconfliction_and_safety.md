---
title: Deconfliction and Safety
summary: "How an engagement tells its own activity from a real attack, stops safely when something goes wrong, and avoids harm to systems, data and people: contacts, halt authority, escalation rules and pre-checks."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/write_rules_of_engagement/SKILL.md
  - ../../../skills/offensive_security/methodology/work_within_scope/SKILL.md
external: []
last_verified: 2026-12-12
---

# Deconfliction and Safety

> **In short:** Deconfliction is the ability to answer *is this the red team or a real attacker?* quickly, and to stop the test at once if it is hurting someone. It rests on named contacts reachable at any hour, a listed set of the team's own assets, a halt authority with defined stop criteria, and an escalation plan that stops a test from setting off real-world responses.

A red team test runs on live systems and people. The sources treat the risk as part of the design: NIST warns that systems may be damaged or rendered inoperable during penetration testing, and that experienced testers can reduce but never fully eliminate the risk.[^nistrisk] TIBER-EU lists the possibility of a denial of service, a system crash, damage to critical live production systems, or loss, modification or disclosure of data, and calls for active and robust risk management.[^tiberrisk]

## Contacts you can reach at 3 a.m.

PTES says an emergency contact list should cover all parties in the scope, shared with everyone on it, and that the target organization may not be the customer. For each contact: name, title and operational responsibility, authority to discuss the testing, and two forms of 24/7 immediate contact (a staffed operations centre can stand in for one). Both testers and the test group's manager should be on the list, along with two technical contacts at each target organization, two at the customer and one senior business contact; each party should name a single lead who takes responsibility for it.[^ptescontacts]

## Separating test from attack

- **Tell someone who can call off the response.** PTES gives the reason in plain terms: someone at the target must know when testing is happening "so the incident response team does not start to call every member of upper management in the middle of the night". It also observes that if a whole engagement can be completed without the target's security team noticing, a major gap has been found.[^ptesir] Both are true at once, which is why a small control group knows (the white team) and the rest do not.
- **Register your assets.** NIST: list the machines assessment activity will come from so administrators can "differentiate assessment activities such as penetration testing attacks from actual malicious attacks."[^nistips]
- **Decide in advance what happens on detection.** For covert or unannounced tests, NIST says the plan should define how activity detected by the security staff or response team is handled, including escalation, mainly so the test does not cause breaches to be reported to external parties.[^nistcovert] TIBER-EU: the white team "should also define escalation procedures to avoid the triggering of actions that would be mandatory in the case of a real event."[^tiberesc]
- **Decide about shunning.** PTES: if the test includes the response team's capability, blocking the testers is fine; if many systems are being tested in coordination with the security team, blocking may not serve the test. It also says an ISP may shun traffic it considers malicious, a risk the customer may approve but that must be communicated before the test begins.[^ptesshun]

## Stopping

NIST's ROE template says criteria for halting testing "should be provided", with the team's actions if a test procedure hurts the network or a real adversary attacks during the test, the client's incident call tree in quick-reference form, and a process to reinstate the team and resume.[^nistroetemplate] In TIBER-EU, "The WT may at any time order a temporary or complete halt if concerns are raised over damage (or potential damage) to a system."[^tiberhalt] The white team is also described as ensuring the scope of testing does not exceed a pre-defined threshold.[^whiteteam]

*AI interpretation, not yet verified by the maintainer.* Many teams add a pre-agreed **stop word** to the ROE: any authorized contact, or a team member on site, can say it by any channel to halt all activity at once, and the team confirms the halt before asking why. The ROE should name the word's holders, how it is delivered, and who may lift the halt. Sources reviewed here describe the halt authority but do not prescribe a word, so treat the word as a convention to agree per engagement.

## Preventing harm

- **Check backups and restore first.** TIBER-EU: entities "should conduct thorough due diligence of in-scope systems prior to any testing to ensure that backup and restoration capabilities are in place."[^tiberbackup]
- **Name the disallowed actions.** TIBER-EU's contract guidance lists: "destruction of equipment; uncontrolled modification of data/programs; jeopardising continuity of critical services; blackmail; threatening or bribing employees; and disclosure of results."[^tiberdisallowed]
- **Warn the people who will meet you.** NIST: for physical tests, guards should be told how to verify tester activity via a point of contact or documentation.[^nistphys] Social engineering tests that pose as help desk staff are called out by the same section as legitimate but non-technical methods.[^nistphys]
- **Treat time and data as safety limits.** Schedule around outages and major changes (PTES recommends brief daily status meetings on plans, progress and problems),[^ptesmeet] and keep sensitive data out of your hands where proof of access is enough ([operational security](operational_security.md)).
- **Escalate real findings.** Evidence that a real adversary is already in the environment is not part of the test: stop, tell the emergency contact and follow the incident procedure in the ROE. NIST's template covers this case.[^nistroetemplate]

## References

[^nistrisk]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, section 5.2 Penetration Testing. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiberrisk]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, sections 1.6 and 6.1. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptescontacts]: The PTES Team, *Pre-engagement Interactions*, section Emergency Contact Information, in *The Penetration Testing Execution Standard*, 2016 (an unofficial fork; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^ptesir]: PTES Team, *Pre-engagement Interactions*, section Incident Reporting Process. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistips]: NIST SP 800-115, section 6.5 Assessment Plan Development. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistcovert]: NIST SP 800-115, section 6.5, on covert or unannounced testing. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiberesc]: TIBER-EU Framework (as above), section 6.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptesshun]: PTES Team, *Pre-engagement Interactions*, sections Dealing with Shunning and ISP. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistroetemplate]: NIST SP 800-115, Appendix B, item 3.2 Incident Handling and Response. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiberhalt]: TIBER-EU Framework (as above), section 6.7 Management of risks during the test. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^whiteteam]: NIST, *white team*, Computer Security Resource Center Glossary (source CNSSI 4009-2022). https://csrc.nist.gov/glossary/term/white_team (accessed 2026-12-12).
[^tiberbackup]: TIBER-EU Framework (as above), section 6.6 Advance readiness check. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberdisallowed]: TIBER-EU Framework (as above), section 6.4 Contracts. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^nistphys]: NIST SP 800-115, section 5.2 Penetration Testing (as above). https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^ptesmeet]: PTES Team, *Pre-engagement Interactions*, section Regular Status Meetings. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
