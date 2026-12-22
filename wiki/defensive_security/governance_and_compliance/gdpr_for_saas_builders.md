---
title: GDPR for SaaS Builders
summary: "The parts of the EU General Data Protection Regulation that a small SaaS company meets in practice: when it applies, controller versus processor, the Article 28 processor terms (the DPA), Article 32 security, Article 30 records, sub-processors and international transfers. General information, not legal advice."
sensitivity: public
skills:
  - ../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md
  - ../../../skills/defensive_security/governance_and_compliance/answer_security_questionnaires/SKILL.md
external: []
last_verified: 2026-12-19
---

# GDPR for SaaS Builders

> **In short:** For most customer data, a SaaS company is a *processor*: it acts on the customer's instructions under a written contract (the DPA), must secure the data, must keep records, and may use sub-processors only with the customer's authorisation. For its own account and billing data it is a *controller*. Knowing which hat applies to which data is the first step. This article is general information, not legal advice; confirm with counsel.

The GDPR (Regulation (EU) 2016/679) is the law most enterprise customers will ask you about, even outside the EU, and its processor rules shape the contracts and security answers you will be asked for. The official text is on EUR-Lex.[^eurlex] The quotations below come from an unofficial reproduction of the same text, because the EUR-Lex pages did not load for automated reading; check anything important against the official version.

## Does it apply to you

Article 3 says the Regulation applies to processing in the context of the activities of an establishment of a controller or processor in the Union, and also to processing of personal data of people who are in the Union by a controller or processor not established there, where the processing relates to offering goods or services to those people or monitoring their behaviour.[^art3] A US-only SaaS with EU customers' end users is therefore commonly in scope (*interpretation; counsel decides*). Even if you are not strictly in scope, enterprise customers will ask you to sign terms that copy it.

"Personal data" is broad: any information relating to an identified or identifiable natural person, including an identification number, location data or an online identifier.[^art4] Email addresses, user IDs, IP addresses and the content users put into your product usually qualify.

## Controller or processor

| | Controller | Processor |
|---|---|---|
| Definition | "determines the purposes and means of the processing of personal data" | "processes personal data on behalf of the controller" |
| Typical SaaS data | Your own account, billing, marketing and support data | Your customers' data about their users, uploaded or collected through your product |
| Core duty | Decides why and how; owns the legal basis, the notices and rights requests | Follows documented instructions; secures; assists; deletes or returns |

The definitions are Article 4's.[^art4] The labels follow what you actually do, not what the contract calls you: The last paragraph of Article 28 says that a processor that determines the purposes and means of processing is considered a controller for that processing.[^art28] A feature that lets your company use customer data for its own product analytics or for training models, beyond the customer's instructions, is where processors accidentally become controllers; settle it in the DPA.

## The processor terms: what a DPA must contain

Article 28 requires the controller to use only processors providing sufficient guarantees to implement appropriate technical and organisational measures, and requires processing to be governed by a binding contract setting out the subject-matter and duration of the processing, its nature and purpose, the type of personal data and categories of data subjects, and the obligations and rights of the controller.[^art28] That contract must stipulate, in particular, that the processor:[^art28]

| Requirement (paraphrased from Article 28(3)) | What it means for you |
|---|---|
| Processes personal data only on documented instructions, including on transfers to third countries | Your product's behaviour is the instruction; write it down and do not use the data for your own ends |
| Ensures people authorised to process the data are bound by confidentiality | Employee and contractor confidentiality terms |
| Takes all measures required under Article 32 | See below; this is where security questionnaires come from |
| Respects the conditions for engaging another processor | Sub-processor rules, below |
| Helps the controller respond to data subject rights requests | Export and delete features, a support process |
| Assists the controller with Articles 32 to 36 | Including breach notification: [Breach Notification](../incident_response/breach_notification.md) |
| At the controller's choice, deletes or returns all personal data at the end of the services and deletes existing copies unless law requires storage | Offboarding and deletion procedure; see [Data Lifecycle](../data_protection/data_lifecycle.md) |
| Makes available all information needed to show compliance and allows audits and inspections | Security documentation, a SOC 2 report or audit rights |

The processor must also immediately inform the controller if, in its opinion, an instruction infringes data protection law.[^art28] The contract must be in writing, including electronic form, and may be based wholly or partly on standard contractual clauses that the Commission or a supervisory authority can adopt.[^art28] Most customers send their own DPA; most vendors keep a standard one. The skill [manage_vendors_and_dpas](../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md) covers handling both directions.

## Security of processing (Article 32)

Article 32 applies to both controller and processor. It requires appropriate technical and organisational measures to ensure a level of security appropriate to the risk, taking into account the state of the art, the costs, and the nature, scope, context and purposes of processing, and the risk to people. The measures it lists "inter alia as appropriate" are: pseudonymisation and encryption; the ability to ensure ongoing confidentiality, integrity, availability and resilience of systems and services; the ability to restore availability and access to personal data in a timely manner after a physical or technical incident; and a process for regularly testing, assessing and evaluating the effectiveness of the measures.[^art32]

There is no checklist beyond that. For a small SaaS, the measures are the ones the rest of this domain describes: [tenant isolation](../data_protection/multi_tenant_isolation.md), encryption, access control, backups with tested restores, logging, and a [response plan](../incident_response/incident_response_lifecycle.md). The "regular testing" item is the argument for periodic restore tests, access reviews and penetration tests. Adherence to an approved code of conduct or certification mechanism may be used as an element to demonstrate compliance.[^art32]

## Records of processing (Article 30)

Controllers must keep a record of processing activities; processors must keep a record of all categories of processing carried out on behalf of a controller.[^art30] A processor's record contains the processor's and each controller's name and contact details, the categories of processing carried out for each controller, any transfers to third countries (with the country identified), and, where possible, a general description of the security measures.[^art30] The record must be in writing, which includes electronic form, and be available to the supervisory authority on request.[^art30]

Article 30 also exempts an organisation employing fewer than 250 persons, but not if the processing is likely to result in a risk to people's rights and freedoms, is not occasional, or includes special categories of data.[^art30] Because a SaaS company's processing is usually not occasional, assume you need the record (*interpretation*). A minimal record is a table you can keep next to the vendor inventory:

| Field | Example |
|---|---|
| Processing activity | Hosting and processing project data for customers |
| Role | Processor |
| Categories of data subjects | Customers' employees and end users |
| Categories of personal data | Names, emails, content they upload |
| Recipients and sub-processors | Cloud host, email sender, error tracker |
| Transfers outside the EEA | Country and mechanism (Article 46 safeguards, if any) |
| Retention | Deleted 30 days after contract end |
| Security measures | Link to your security overview |

## Sub-processors

Article 28(2) says a processor shall not engage another processor without the controller's prior specific or general written authorisation; under a general authorisation the processor must inform the controller of intended changes so the controller can object.[^art28] Article 28(4) requires the same data protection obligations to be imposed on the sub-processor by contract, and says the initial processor remains fully liable to the controller for the sub-processor's performance.[^art28] That is why a public sub-processor list, a change-notice process (an email list or RSS feed, with a notice period in the DPA) and flow-down DPAs with your own vendors are standard. Your hosting provider, database host, email sender, analytics and any LLM API that sees customer content are all sub-processors if customer personal data reaches them.

## International transfers

Chapter V (Articles 44 onward) governs sending personal data outside the EU. Article 44's general principle is that a transfer may take place only if the conditions in the chapter are complied with, including for onward transfers.[^art44] Article 46 lets a controller or processor transfer without an adequacy decision if it has provided appropriate safeguards and enforceable data subject rights and effective remedies are available, for example standard data protection clauses adopted by the Commission.[^art46] The mechanisms and their current status change, and a transfer assessment is a legal exercise; name this in your records and your DPA and ask counsel.

## Where the other obligations sit

- **Breaches:** Articles 33 and 34, in [Breach Notification](../incident_response/breach_notification.md).
- **Impact assessments:** Article 35 requires one for some high-risk processing; see the text before launching a feature that profiles people at scale.[^art35]
- **Rights requests:** access, deletion and the like are the controller's job; as a processor you must help.

## Common traps

- Signing a customer DPA that promises 24-hour breach notice when your process takes three days.
- Using customer data to improve your product, or to train a model, without it being an instruction.
- A sub-processor list that is out of date because engineers added a new SaaS tool.
- "Deletion" that leaves data in backups, logs and a vendor's cache with no stated retention.

## Further reading

- [SOC 2 Overview](soc2_overview.md): an audit report is a common way to show Article 28's compliance information.
- [Security Frameworks Map](security_frameworks_map.md): where the appropriate measures Article 32 asks for can come from.
- EDPB guidelines on the concepts of controller and processor (search the EDPB site) for edge cases.

## References

[^eurlex]: Regulation (EU) 2016/679 (General Data Protection Regulation), Official Journal of the European Union, L 119, 4 May 2016. https://eur-lex.europa.eu/eli/reg/2016/679/oj (official text; accessed 2026-12-19, but the page did not load for automated reading, so quotations come from the reproduction cited above).
[^art3]: Regulation (EU) 2016/679, Article 3, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-3-gdpr/ (accessed 2026-12-19).
[^art4]: Regulation (EU) 2016/679, Article 4, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-4-gdpr/ (accessed 2026-12-19).
[^art28]: Regulation (EU) 2016/679, Article 28, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-28-gdpr/ (accessed 2026-12-19).
[^art30]: Regulation (EU) 2016/679, Article 30, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-30-gdpr/ (accessed 2026-12-19).
[^art32]: Regulation (EU) 2016/679, Article 32, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-32-gdpr/ (accessed 2026-12-19).
[^art35]: Regulation (EU) 2016/679, Article 35, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-35-gdpr/ (accessed 2026-12-19).
[^art44]: Regulation (EU) 2016/679, Article 44, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-44-gdpr/ (accessed 2026-12-19).
[^art46]: Regulation (EU) 2016/679, Article 46, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-46-gdpr/ (accessed 2026-12-19).
