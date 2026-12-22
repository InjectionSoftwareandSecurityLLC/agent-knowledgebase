---
title: Operational Security for the Red Team
summary: "How a red team protects the engagement, the client's data and its own tooling: keeping the test confidential, separating and labelling test infrastructure, handling evidence, and cleaning up."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/plan_engagement/SKILL.md
  - ../../../skills/offensive_security/methodology/work_within_scope/SKILL.md
external: []
last_verified: 2026-12-12
---

# Operational Security for the Red Team

> **In short:** Red team opsec has four jobs: keep the test confidential so the result is realistic, keep the client's data and the report safe, make the team's own infrastructure identifiable to the client's deconfliction contacts and easy to destroy, and leave the target clean. It is not a licence to hide from the people who authorized the work.

*Opsec* here means protecting the engagement. Hiding from the client's defenders is a goal of some tests (the red team and adversary-emulation types), but it is a goal the rules of engagement grant, and it never extends to the white team or the emergency contacts.

## 1. Keep the test confidential

TIBER-EU says protecting the confidentiality of the test "is crucial to its effectiveness". The client limits awareness to a small, senior group (the white team), may have them sign non-disclosure agreements, and defines escalation procedures so that nothing triggers actions that would be mandatory in a real event, such as declaring an incident to an external response team or calling the police.[^tiberconf] If the controlling authority suspects the defenders learned of the test and manipulated it, TIBER-EU lets the lead authority invalidate it.[^tiberconf2] For the red team this means: need-to-know on plans and findings, no discussing the work on open channels, and no logos, names or hostnames that identify the client in anything stored outside the engagement workspace.

## 2. Protect the client's data and your records

- **Do not take what you do not need.** PTES says certain information should not be viewed or downloaded even when access is a goal; proof can be a screenshot of a database schema and file permissions, or a file listing that shows no personal data in the names.[^ptesdata] How cautious to be is agreed with the client, but the tester protects themselves regardless of the client's opinion.[^ptesdata]
- **Encrypt, and sanitize between jobs.** PTES: "Always use encryption and sanitize your test machine between tests." It also warns never to reuse another customer's report as a template.[^ptesevid]
- **Plan data handling up front.** NIST's plan guidance covers how organizational data is stored on assessor systems (physical security, passwords, encryption), what is retained at the end, and how data is transmitted.[^nistdata] Its template adds that results of any security test identify weaknesses an adversary could exploit and should be treated as sensitive.[^nisttemp]
- **Secure channels for contact and bulk data.** PTES's contact list asks for two forms of 24/7 immediate contact per person and one secure way to move bulk data, such as SFTP or encrypted email.[^ptescontact]
- **Content you must not hold.** PTES says that if testers find illegal material, the proper law enforcement officials are notified immediately, then the customer, and the customer's direction is not taken.[^ptesdata] Stop and escalate; do not collect it as evidence yourself.

## 3. Make your infrastructure identifiable and disposable

NIST says the addresses of the machines assessment traffic comes from should be listed in the plan so administrators can tell it from a real attack, and security tooling may be set to ignore them if the goals allow.[^nistips] The same pattern holds for domains, phone numbers, mailboxes and badges: record each asset that carries test activity, so the client's contact can answer "is this you?" quickly. See [deconfliction and safety](deconfliction_and_safety.md).

The maintainer's book *Red Team Engineering* treats infrastructure as code: it tells readers to "Abandon manual server setups for reproducible, disposable infrastructure."[^book] The maintainer's public repositories show the pattern: [terraform-offsec](https://github.com/InjectionSoftwareandSecurityLLC/terraform-offsec) holds Terraform configurations for offensive tooling, and BadSalt (a public Salt Stack setup repository) sets up Salt Stack for C2 deployment. Rebuildable and destroyable infrastructure makes clean-up a command, not a memory exercise. Tunneling tools such as [messenger](https://github.com/InjectionSoftwareandSecurityLLC/messenger) belong with the technical C2 pages of this domain and must stay inside the rules of engagement.

## 4. Leave the target clean

NIST: if tools are installed directly on a client system, the test team should make sure that the tools and any files they generate are removed when testing is done.[^nistclean] The ROE says whether files may be installed, created, modified or executed and what happens to them afterwards.[^nisttemp] Keep a ledger of every change as you make it, since reconstructing it from memory after a long operation fails. After the job, destroy infrastructure and test-machine data on the schedule the ROE set.

## Opsec failures to plan for

*AI synthesis; not yet verified by the maintainer.*

| Failure | Control |
|---|---|
| Client name or data in a chat channel or ticket outside the workspace | Engagement-only channels; codename the client |
| Reused credentials, keys or templates across clients | Per-engagement accounts and projects; fresh builds |
| Unlabelled infrastructure the client later flags as hostile | Register it with the deconfliction contact before use |
| Evidence stored on a personal device | Encrypted engagement storage; destroy at close |
| A tool that touches data outside scope | Run it on a lab copy first; limit it to scoped targets |

## References

[^tiberconf]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, section 6.5 Confidentiality and escalation procedures. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^tiberconf2]: TIBER-EU Framework (as above), section 6.7 Management of risks during the test. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptesdata]: The PTES Team, *Pre-engagement Interactions*, section Disclosure of Sensitive Information, in *The Penetration Testing Execution Standard*, 2016 (an unofficial fork; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^ptesevid]: PTES Team, *Pre-engagement Interactions*, section Evidence Handling. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistdata]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, section 6.5 Assessment Plan Development, data handling requirements. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nisttemp]: NIST SP 800-115, Appendix B, items 5.2 and 5.3. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^ptescontact]: PTES Team, *Pre-engagement Interactions*, section Emergency Contact Information. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistips]: NIST SP 800-115, section 6.5 (as above), on identifying assessment source addresses. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^book]: Casey Erdmann, *Red Team Engineering: The Art of Building Offensive Tools and Infrastructure*, No Starch Press, March 2026 (publisher's description). https://nostarch.com/red-team (accessed 2026-12-12).
[^nistclean]: NIST SP 800-115, section 6.4, on tools installed on a client system. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
