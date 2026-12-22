---
title: Breach Notification
summary: "What counts as a data breach, who has to be told, on what clock and in what words: the principles first, then GDPR Articles 33 and 34 and the US state-law landscape as worked examples, plus contractual notice duties. Not legal advice."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/notify_breach/SKILL.md
external: []
last_verified: 2026-12-19
---

# Breach Notification

> **In short:** A breach that exposes personal data usually starts legal and contractual clocks the moment you become aware of it, and those clocks can be as short as 72 hours. Work out early whose data it is, where those people live, what your contracts promise, and bring in counsel before anything is sent. This article is general information, not legal advice.

Security incidents and legal breaches are different things. An attacker running a coin miner on your server is an incident; an attacker reading your customers' records is, in most legal systems, a breach that has to be reported. For a multi-tenant SaaS the situation is doubled: you may owe notice to regulators, to the customers whose tenants were affected, and, through them, to individual people. The laws differ by country and state, change often, and contain exceptions that matter. The structure below is stable; the details need a lawyer.

## Principles that hold almost everywhere

1. **A breach is about the data, not the break-in.** Laws usually define it by what happened to personal information (accessed, disclosed, lost, altered), not by how the attacker got in.
2. **The clock starts when you are aware, not when you finish investigating.** Most regimes require notice without undue delay and many set a hard outer limit. Delay needs a reason.
3. **Notice goes to several audiences, each with its own test:** the regulator, the affected individuals, the customers or controllers who gave you the data, and sometimes insurers, law enforcement or contractual partners.
4. **Risk decides whether you must notify.** Many regimes exempt breaches unlikely to harm people, or breaches where data was encrypted with an uncompromised key. Whoever makes that call should document why.
5. **Say what happened, what data, what you are doing, and what the recipient can do.** Do not speculate, blame, or minimise.
6. **Write it down.** Keep a record of every incident, including those you decide not to report.
7. **Involve counsel first.** What you write can be used against you, and privilege rules can depend on who commissioned an investigation.

## Who has to be told

For a SaaS company holding customer data, think in layers:

| Audience | Why | Typical trigger |
|---|---|---|
| Your customers (the organisations whose users' data you hold) | They are usually the party responsible for telling regulators and individuals, and your contract with them says how fast you must tell them | Their data was affected, or you cannot rule it out |
| Regulators | A data protection authority, state attorney general or sector regulator | Risk to individuals above a threshold set by the law |
| Affected individuals | So they can protect themselves | Higher risk threshold, or state law for named data types |
| Insurer | Policies often set notice conditions | Early; check the policy |
| Law enforcement | Investigation, and sometimes a legal delay in notifying | Counsel's advice |

NIST's incident response guide groups the communication work the same way: incident coordination, notification (formally informing affected customers, employees, partners, regulators or others about a data breach), public communication, and information sharing. It tells organisations to perform notifications in compliance with the current notification laws that pertain to their sector, location and customers' locations, to notify affected third parties in accordance with regulatory, legal and contractual requirements, and observes that incident notification is an evolving topic with new laws and regulations established frequently.[^nist61]

## Example one: GDPR Articles 33 and 34

The EU General Data Protection Regulation (Regulation (EU) 2016/679) is the best-known breach regime and a useful model. It applies to organisations that process personal data of people in the EU, not only to EU companies. Its text is published in the Official Journal and on EUR-Lex; the quotations below are from an unofficial reproduction of the text, because the EUR-Lex page did not load for automated reading.[^art33][^eurlex]

**What a breach is.** Article 4 defines a personal data breach as "a breach of security leading to the accidental or unlawful destruction, loss, alteration, unauthorised disclosure of, or access to, personal data transmitted, stored or otherwise processed".[^art4] The European Data Protection Board groups these as confidentiality, integrity and availability breaches.[^edpb] Ransomware is its own example: it may cause a temporary loss of availability if data can be restored from backup, but a network intrusion still occurred, and notification could be required if the attacker accessed personal data and this presents a risk to individuals.[^edpb]

**Roles decide who notifies whom.** A controller determines the purposes and means of processing; a processor processes personal data on behalf of the controller.[^art4] A SaaS vendor is typically a processor for its customers' end-user data and a controller for its own account and billing data. The processor's duty is short: Article 33(2) says the processor shall notify the controller without undue delay after becoming aware of a personal data breach.[^art33] The EDPB recommends the processor notify promptly, providing further information in phases, and notes that the contract can require early notification, which supports the controller's own 72-hour obligation.[^edpb]

**Notifying the regulator (Article 33).** The controller must, "without undue delay and, where feasible, not later than 72 hours after having become aware of it", notify the competent supervisory authority, unless the breach is unlikely to result in a risk to the rights and freedoms of natural persons; a late notification must be accompanied by reasons for the delay.[^art33] The EDPB's view is that a controller should be regarded as aware when it has a reasonable degree of certainty that a security incident has occurred that has led to personal data being compromised.[^edpb] The notification must at least describe the nature of the breach (with categories and approximate numbers of people and records), give a contact point, describe the likely consequences and describe the measures taken or proposed; where all this cannot be provided at once, it may be provided in phases without undue further delay.[^art33]

**Notifying individuals (Article 34).** Where the breach is likely to result in a *high* risk to people's rights and freedoms, the controller must tell the individuals without undue delay, "in clear and plain language", covering the nature of the breach and the same contact, consequences and measures information.[^art34] Communication is not required if the data was rendered unintelligible to unauthorised people, such as by encryption, if subsequent measures mean the high risk is no longer likely to materialise, or if it would involve disproportionate effort, in which case a public communication is required instead.[^art34] That first exemption is a reason to encrypt data and keep keys apart; see [Data Lifecycle](../data_protection/data_lifecycle.md).

**Record every breach.** The controller must document any personal data breach, including the facts, its effects and the remedial action taken, so the authority can verify compliance.[^art33] That applies to breaches you judge unreportable, which is why the incident log from [the lifecycle article](incident_response_lifecycle.md) is also a compliance record.

## Example two: US state breach laws

There is no single US breach law for general businesses. NCSL's summary states that all 50 states, the District of Columbia, Guam, Puerto Rico and the Virgin Islands have laws requiring private businesses, and in most states governmental entities as well, to notify individuals of security breaches of information involving personally identifiable information.[^ncsl] The summary lists the statute for each jurisdiction; for example, California's is Cal. Civ. Code § 1798.82 and New York's is N.Y. Gen. Bus. Law § 899-AA.[^ncsl] NCSL's page is marked updated January 17, 2022, so treat it as a map to the statutes and check the current text of each one.[^ncsl]

Practical points (*interpretation*, to be confirmed by counsel): state laws turn on where the *affected individuals* live, not where you are; each defines the covered data types, the trigger, any risk-of-harm exception and the content and timing of notices; some require notice to a state attorney general or other regulator; and many treat a company that holds data on behalf of another as having to notify the data owner, which mirrors the processor duty above.

## Other regimes to check by name

Depending on your customers and data, other obligations may apply: SEC disclosure rules for public companies, HIPAA's breach notification rule for health data handled for covered entities, financial-sector rules such as those under the Gramm-Leach-Bliley Act, other countries' laws, and sector rules for critical services. Each is outside this article's scope and none is cited here; ask counsel which apply to you.

## Contractual notice duties

Your customer contracts and data processing agreements (DPAs) may be stricter than the law. Article 28 of the GDPR requires the processor contract to say, among other things, that the processor assists the controller in ensuring compliance with the obligations in Articles 32 to 36, which include breach notification.[^art28] The EDPB expects the controller-processor contract to specify how Article 33(2) is met.[^edpb] In practice, DPAs and enterprise security addenda often set their own deadlines for telling the customer, sometimes shorter than the law's (*interpretation; read your own contracts*). Keep a table of every customer's notice clause, by deadline and channel, so that at hour three of an incident you are not reading contracts. The [manage_vendors_and_dpas skill](../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md) covers the other direction: what your own vendors owe you.

## What to say

A good first notice, to a customer or regulator, is short, factual and honest about what is not yet known. Following the GDPR's content list as a template:

1. What happened and when it was detected, in plain words.
2. What data and roughly how many people or records, and which customers.
3. Likely consequences for the people affected.
4. What you have done and will do, and what the recipient should do (reset passwords, watch for phishing, rotate keys).
5. A named contact.
6. When the next update will come.

Leave out unverified attribution, speculation about the attacker, and promises you cannot keep. Send updates as facts firm up; Article 33(4) allows information in phases for the same reason.[^art33] Have counsel read any message to a regulator or to customers in bulk, and keep a copy of what was sent and when.

## A plan to make in advance

- A one-page table: data you hold, where it is, whose it is (controller or processor), and which laws and contracts apply.
- Contract notice clauses extracted into one list.
- The names of counsel, your insurer's claims contact and your regulator's reporting portal, saved outside the systems that may be down.
- A template for the first customer notice.
- A rule for who decides that something is a reportable breach, and where that decision is recorded.

## Further reading

- [The lifecycle article](incident_response_lifecycle.md): the response that produces the facts a notice needs.
- [GDPR for SaaS Builders](../governance_and_compliance/gdpr_for_saas_builders.md): controller and processor roles, Article 28 terms, Article 32 security.
- EDPB Guidelines 9/2022 on personal data breach notification, with worked examples by scenario.
- NCSL, *Security Breach Notification Laws*, as the index to US state statutes.

## References

[^nist61]: Nelson, Rekhi, Souppaya, Scarfone, *Incident Response Recommendations and Considerations for Cybersecurity Risk Management: A CSF 2.0 Community Profile*, NIST SP 800-61 Rev. 3, April 2025, RS.CO. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf (accessed 2026-12-19).
[^art33]: Regulation (EU) 2016/679, Article 33, as reproduced at gdpr-info.eu, *Art. 33 GDPR: Notification of a personal data breach to the supervisory authority*. https://gdpr-info.eu/art-33-gdpr/ (accessed 2026-12-19).
[^eurlex]: Regulation (EU) 2016/679 (General Data Protection Regulation), Official Journal of the European Union, L 119, 4 May 2016. https://eur-lex.europa.eu/eli/reg/2016/679/oj (official text; accessed 2026-12-19, but the page did not load for automated reading, so quotations come from the reproduction cited above).
[^art34]: Regulation (EU) 2016/679, Article 34, as reproduced at gdpr-info.eu, *Art. 34 GDPR: Communication of a personal data breach to the data subject*. https://gdpr-info.eu/art-34-gdpr/ (accessed 2026-12-19).
[^art4]: Regulation (EU) 2016/679, Article 4, as reproduced at gdpr-info.eu, *Art. 4 GDPR: Definitions*. https://gdpr-info.eu/art-4-gdpr/ (accessed 2026-12-19).
[^art28]: Regulation (EU) 2016/679, Article 28, as reproduced at gdpr-info.eu, *Art. 28 GDPR: Processor*. https://gdpr-info.eu/art-28-gdpr/ (accessed 2026-12-19).
[^edpb]: European Data Protection Board, *Guidelines 9/2022 on personal data breach notification under GDPR*, version 2.0, adopted 28 March 2023. https://www.edpb.europa.eu/system/files/2023-04/edpb_guidelines_202209_personal_data_breach_notification_v2.0_en.pdf (accessed 2026-12-19).
[^ncsl]: National Conference of State Legislatures, *Security Breach Notification Laws*, updated January 17, 2022. https://www.ncsl.org/technology-and-communication/security-breach-notification-laws (accessed 2026-12-19).
