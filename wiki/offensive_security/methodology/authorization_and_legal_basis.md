---
title: Authorization and Legal Basis
summary: "Why written permission from someone with authority over the target is the line between a security test and an attack, what the permission documents contain, and why this article leaves the legal details to local counsel."
sensitivity: public
skills:
  - ../../../skills/offensive_security/methodology/work_within_scope/SKILL.md
  - ../../../skills/offensive_security/methodology/scope_engagement/SKILL.md
external: []
last_verified: 2026-12-12
---

# Authorization and Legal Basis

> **In short:** What makes an offensive action a test is written permission from someone who has authority over the target, covering a defined scope and set of rules, in force on that date. Without it the same action is an intrusion. Law differs from place to place and this article does not summarize any country's; it describes the permission artifacts the standards require and when to bring in counsel.

The standards agree on the shape of the permission even though they use different names for it: a *permission to test* memo (PTES), a signed *assessment plan* or *rules of engagement* (NIST), and a scope attested by the entity's board (TIBER-EU). All three are signed *before* testing starts.

## What the standards require

- **Signed permission before anything starts.** PTES describes the Permission to Test document as stating the scope and carrying a signature that acknowledges the testers' activities. It adds that "It is critical that testing does not begin until this document is signed by the customer." The document also records that testing can cause instability and that due care will be taken.[^ptespermission]
- **Contract tied to the permission.** PTES says the contract "should be tightly tied to the permission to test memo", and that work outside the original scope is documented as a statement of work first.[^ptescontract]
- **A plan that every owner signs.** NIST says each assessment needs an assessment plan whatever its scope or who performs it, that the owner of any third-party network involved "usually must also consent in writing", and that by signing the plan "all parties acknowledge and approve of the assessment."[^nistplan]
- **Authority at the right level.** NIST's template asks that the test team leader and the organization's senior management (CSO, CISO, CIO and the like) sign the rules of engagement.[^nistsign] TIBER-EU has the scope attested by the entity's board and validated by the supervising authority.[^tiberscope]
- **Authority over each asset.** PTES: "while permission may have been granted by the client, they do not speak for their third party providers." A client cannot authorize testing of what it does not control, including cloud, ISP, hosting and managed security providers.[^ptesthird]

## Proving it in the field

Written permission only helps if the person challenged can show it. NIST suggests a short memorandum that testers or users can present as authorization for particular systems, stating allowed and disallowed activities, authorized and unauthorized systems and a point of contact in the security group.[^nistmemo] For physical work NIST's template asks for a form with signatures and contact information that the team can show to law enforcement or on-site security if questioned.[^nistroetemplate] Guards are told how to verify tester activity through a point of contact or documentation.[^nistphys] *Interpretation:* carry the letter, and make sure the phone number on it is answered around the clock (see [deconfliction](deconfliction_and_safety.md)).

## Law: keep it local

The standards do not agree on, or try to state, the law; they say to check it. PTES says some common test activities may violate local laws, so legality should be checked where the work is performed, and gives call capture, which can be treated as wiretapping in some places, as an example.[^ptestlaw] It also says the tester must verify the laws for each region of the target, including where servers are hosted, because the tester is the one who answers for any transgression.[^ptestlaw2] TIBER-EU makes the national authority responsible for ensuring its implementation does not contravene any law.[^tiberlegal]

*Interpretation, for this knowledgebase:* treat law as an input to scope, not something an article can settle. Before an engagement involving people (social engineering, call recording), physical entry, personal data, or targets in more than one place, counsel for the testing firm or client confirms what is permitted there and the result goes into the scope or ROE. Where authorization and a legal question conflict, authorization is the narrower condition: stop and ask.

## Authorization checklist

*AI synthesis of the sources above; not yet verified by the maintainer.*

| Item | Check |
|---|---|
| Signer | Has authority over every in-scope asset, not just the contact who hired you |
| Scope | Targets, dates, off-limits, test types are in the signed document |
| Rules | ROE, stop conditions and contacts are agreed |
| Third parties | Cloud, ISP, hosting and managed-service owners consented or notified as required |
| Reference | The signed document has an identifier that goes into the scope file |
| In force | Today is between the start and end dates; nothing has changed since signing |

## References

[^ptespermission]: The PTES Team, *Pre-engagement Interactions*, section Permission to Test, in *The Penetration Testing Execution Standard*, 2016 (an unofficial fork; the official site was unreachable when checked). https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^ptescontract]: PTES Team, *Pre-engagement Interactions*, section Additional Support Based on Hourly Rate. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistplan]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, section 6.5 Assessment Plan Development. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistsign]: NIST SP 800-115, Appendix B, item 7 Signature Page. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiberscope]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, section 1.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptesthird]: PTES Team, *Pre-engagement Interactions*, section Dealing with Third Parties. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^nistmemo]: NIST SP 800-115, section 6.5, footnote 28. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistroetemplate]: NIST SP 800-115, Appendix B, item 5.1 Nontechnical Test Components. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistphys]: NIST SP 800-115, section 5.2 Penetration Testing. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^ptestlaw]: PTES Team, *Pre-engagement Interactions*, section Legal Considerations. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^ptestlaw2]: PTES Team, *Pre-engagement Interactions*, section Countries Where Servers are Hosted. https://pentest-standard.readthedocs.io/en/latest/preengagement_interactions.html (accessed 2026-12-12).
[^tiberlegal]: TIBER-EU Framework (as above), section 3.5 Legal and compliance. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
