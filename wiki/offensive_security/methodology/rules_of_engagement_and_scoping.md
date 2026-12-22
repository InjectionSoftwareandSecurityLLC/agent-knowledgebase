---
title: Rules of Engagement and Scoping
summary: "What scope and rules of engagement are, how they differ, what a good one contains according to PTES, NIST SP 800-115 and TIBER-EU, and the scoping traps (ownership, third parties, creep)."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/scope_engagement/SKILL.md
  - ../../../skills/offensive_security/methodology/write_rules_of_engagement/SKILL.md
  - ../../../skills/offensive_security/methodology/work_within_scope/SKILL.md
external: []
last_verified: 2026-12-12
---

# Rules of Engagement and Scoping

> **In short:** Scope says *what* may be tested; the rules of engagement (ROE) say *how*. Both are written down and agreed before testing begins, they list what is off limits as carefully as what is in, and they name who to call. Anything not covered is out of bounds until someone with authority adds it in writing.

PTES calls defining scope "arguably one of the most important components of a penetration test, yet it is also one of the most overlooked."[^ptescope] NIST gives the reason from the other side: the plan "provides the rules and boundaries to which assessors must adhere" and protects the organization from accidental disruption and the test team from misunderstanding.[^nistplan]

## Scope and rules are separate documents

PTES: "While the scope defines what will be tested, the rules of engagement defines how that testing is to occur."[^ptesroe] It adds that scope fixes the start and end of an engagement while the rules cover everything in between.[^ptesroe]

NIST's glossary defines the ROE as "Detailed guidelines and constraints regarding the execution of information security testing", established before the test, and as what "gives the test team authority to conduct defined activities without the need for additional permissions."[^nistroe] That sentence is the basis of the [work-within-scope rule](authorization_and_legal_basis.md): inside the ROE you act without asking again; outside it you need new permission.

## What scope contains

- **Targets, in and out.** PTES: targets come from the customer as addresses, ranges or domain names, and sometimes only an organization name; decide whether devices between tester and target (firewalls, IDS) and upstream or third-party providers are in scope.[^ptesranges] NIST requires the plan to list systems *not* authorized, at minimum by IP address and preferably by name, and calls this the exclude list.[^nisttarget]
- **Dates and times.** Start and end dates, and any limits on time of day. PTES notes some customers require testing outside business hours.[^ptestime]
- **Locations.** Where testers will travel or connect from; for on-site work NIST's template covers badges, escorts and areas the team is not given access to.[^nistroetemplate]
- **Test types.** Technical, social engineering, physical, and whether destructive or availability-affecting actions are allowed. NIST asks the plan to state prohibited activities "in a way that leaves no room for interpretation."[^nistauth]
- **Sensitive data.** What may be viewed, copied or stored; see [operational security](operational_security.md).

## What the rules contain

NIST's ROE template gives a workable outline: purpose and scope; assumptions, limitations and risks; logistics (named personnel, schedule, test site, test equipment); a communication strategy including incident handling; the target systems with the exclude list; and the execution rules (allowed and disallowed activities).[^nistroetemplate] The template says criteria for halting testing "should be provided", together with a process for reinstating the team and resuming.[^nistroetemplate] [Deconfliction and safety](deconfliction_and_safety.md) covers the stop mechanisms. The template also asks for a signature page, signed at minimum by the test team leader and the organization's senior management, and, where physical security is in scope, a form with signatures and contact information that the team can show to law enforcement or on-site security if questioned.[^nistroetemplate] TIBER-EU adds the point that rules and testing requirements are set jointly by the red team provider and the entity, and the contract lists disallowed activities such as destruction of equipment, jeopardising continuity of critical services, blackmail, and threatening or bribing employees.[^tiberroe]

## Scoping traps

- **Do not assume ownership.** PTES: "It is imperative that before you start to attack the targets you validate that they are in fact owned by the customer you are performing the test against." NIST's footnote says the same of address lists, with WHOIS as a starting check.[^ptesvalid] The check below is the minimum a tool should do before touching an address: it must be inside an allowed range *and* outside every excluded one, and the exclusion wins.
- **Third parties do not speak through the client.** PTES: "while permission may have been granted by the client, they do not speak for their third party providers." Cloud providers, ISPs, hosting providers and managed security providers may each need notice or separate permission.[^ptesthird] NIST likewise says the owner of a network the organization does not control must consent in writing.[^nisttarget]
- **Scope creep.** PTES recommends that additional work be documented as a signed and counter-signed statement of work before it starts; ad hoc requests are hard to reconstruct if a dispute follows.[^ptescreep]
- **Scope that moves.** Testing that discovers an unexpected system, or an owner who is not the customer, stops there and goes back to the point of contact.

<!-- check: run -->
```python
import ipaddress

ALLOWED = [ipaddress.ip_network("192.0.2.0/24")]       # documentation range
EXCLUDED = [ipaddress.ip_network("192.0.2.128/28")]    # the exclude list


def in_scope(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if any(ip in net for net in EXCLUDED):
        return False
    return any(ip in net for net in ALLOWED)


for target in ["192.0.2.10", "192.0.2.130", "198.51.100.7"]:
    print(target, "in scope" if in_scope(target) else "STOP")
```

<!-- check: output -->
```text
192.0.2.10 in scope
192.0.2.130 STOP
198.51.100.7 STOP
```

The second address is inside an allowed range but excluded; the third is not in any range. Addresses alone are not enough for a red team operation, where scope also names people, buildings, accounts and pretexts; the principle (listed means allowed, everything else stops) is unchanged.

## Further reading

- [Authorization and legal basis](authorization_and_legal_basis.md): the permission document that the scope hangs from.
- [Team roles](team_roles_red_blue_purple.md): who signs off and who holds the stop authority.

## References

[^ptescope]: The PTES Team, *Pre-engagement Interactions*, section Introduction to Scope, in *The Penetration Testing Execution Standard*, 2016 (an unofficial fork; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistplan]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, section 6.5 Assessment Plan Development. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^ptesroe]: PTES Team, *Pre-engagement Interactions*, section Rules of Engagement (as above). https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistroe]: NIST SP 800-115 (as above), Appendix F glossary, "Rules of Engagement (ROE)". https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^ptesranges]: PTES Team, *Pre-engagement Interactions*, section Specify IP Ranges and Domains. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nisttarget]: NIST SP 800-115, section 6.5 (as above). https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^ptestime]: PTES Team, *Pre-engagement Interactions*, section Time of the Day to Test. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistroetemplate]: NIST SP 800-115, Appendix B, Rules of Engagement Template. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistauth]: NIST SP 800-115, section 6.5 (as above), on the type and level of testing permitted. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiberroe]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, section 5 (the RT provider role) and section 6.4 Contracts. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptesvalid]: PTES Team, *Pre-engagement Interactions*, section Validate Ranges; NIST SP 800-115, section 5.2.2 footnote 20. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^ptesthird]: PTES Team, *Pre-engagement Interactions*, sections Dealing with Third Parties, Cloud Services, ISP, Web Hosting and MSSPs. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^ptescreep]: PTES Team, *Pre-engagement Interactions*, section Additional Support Based on Hourly Rate. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
