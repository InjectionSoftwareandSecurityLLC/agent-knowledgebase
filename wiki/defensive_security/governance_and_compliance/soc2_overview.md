---
title: SOC 2 Overview
summary: "What a SOC 2 report is, who issues it, the five Trust Services Criteria categories, Type 1 versus Type 2, how to scope it, what evidence an auditor wants, and a realistic path for a small company, including how to evaluate auditors and compliance tools."
sensitivity: public
skills:
  - ../../../skills/defensive_security/governance_and_compliance/prepare_soc2/SKILL.md
  - ../../../skills/defensive_security/governance_and_compliance/answer_security_questionnaires/SKILL.md
external:
  - path: ../../engineering/infrastructure/backups_and_recovery.md
    by: author
    summary: >
      Backups and restore testing, a common SOC 2 evidence item.
last_verified: 2026-12-19
---

# SOC 2 Overview

> **In short:** A SOC 2 report is an independent CPA firm's opinion on whether a company's controls over a defined system meet chosen Trust Services Criteria. It is not a certification and not a pass/fail badge. Type 1 looks at design at one date; Type 2 also tests operation over a period. Small companies get the most from it by first doing the security basics, then scoping narrowly.

Enterprise buyers increasingly ask a SaaS vendor for a SOC 2 report in place of, or on top of, a long security questionnaire. It is one of several ways to show customers your controls are real ([answering questionnaires](../../../skills/defensive_security/governance_and_compliance/answer_security_questionnaires/SKILL.md) covers the others). This article explains what it is and how a team of a handful of people can approach it. It is general information, not audit or legal advice; your auditor decides what is required.

## What it is, and who issues it

The AICPA describes System and Organization Controls (SOC) as a suite of service offerings that CPAs may provide in connection with system-level controls of a service organization or entity-level controls of other organizations.[^soc] Its SOC 2 guide is titled *SOC 2 Reporting on an Examination of Controls at a Service Organization Relevant to Security, Availability, Processing Integrity, Confidentiality, or Privacy*.[^soc] The report is therefore written by a CPA firm, about a *service organisation*, such as a SaaS company, and its controls relevant to those five areas. Your company writes a description of its system and a management assertion; the auditor tests and reports.

## The Trust Services Criteria

The criteria are the AICPA's 2017 Trust Services Criteria for Security, Availability, Processing Integrity, Confidentiality, and Privacy, with revised points of focus from 2022. The AICPA describes them as control criteria established by its Assurance Services Executive Committee for use in attestation or consulting engagements to evaluate and report on controls over the security, availability, processing integrity, confidentiality, or privacy of information and systems used to provide products or services.[^tsc]

| Category | Concern |
|---|---|
| Security | Protection against unauthorised access and damage |
| Availability | The system is up as committed |
| Processing integrity | Processing is complete, valid, accurate and timely |
| Confidentiality | Information designated confidential is protected |
| Privacy | Personal information is handled as promised |

The one-line concerns are a summary, not the AICPA's wording; the criteria text itself is behind a free AICPA account. The AICPA also lists exposure drafts of proposed 2027 revisions to the Trust Services Criteria and description criteria, dated November 16, 2026, on its SOC page.[^soc] Ask your auditor which version your report period falls under.

You choose which categories are in scope. Many first-time SaaS reports cover security alone, or security plus availability and confidentiality, in step with what customers ask for (*interpretation*). Add categories when a customer or your own claims require them, because every category adds controls to operate and evidence to keep.

## Type 1 and Type 2

In an AICPA panel discussion, a panellist says that for a type 1 report the service auditor is evaluating controls as of a specific date.[^video] The same page describes a type 2 report as one that also covers the operating effectiveness of the controls (there, in the SOC 1 context; SOC 2 type 2 works the same way, *interpretation*).[^video] In plain terms:

| | Type 1 | Type 2 |
|---|---|---|
| Question answered | Are the controls suitably designed, as of one date? | Were they designed *and did they operate effectively* over a period? |
| Evidence | Policies, configurations, screenshots at that date | Samples across the period: tickets, reviews, logs |
| Speed | Faster | Needs a period of operation first; ask the auditor for the minimum period they accept |
| Value to buyers | Shows intent | The report most enterprise buyers ask for (*interpretation*) |

The AICPA pages cited here set no single length for a Type 2 observation period, so none is given; agree it with your auditor. A common small-company path is a Type 1 to unblock early deals, then a Type 2 once the controls have run for the agreed period.

## Scoping

Scope is the system, the categories and the period. Keep it as narrow as honestly describes the product customers buy.

- **System boundary:** the production application and the infrastructure, people, software, data and procedures that support it. Internal tools and a marketing site can be out of scope if they do not touch customer data.
- **Subservice organisations:** your cloud host, database service and similar vendors are described in your report, either included or *carved out*, with your own controls over choosing and monitoring them in scope. This is why [vendor management](../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md) shows up in every SOC 2.
- **Categories:** from the table above.
- **Period:** for Type 2, the dates the controls are tested.

## What auditors ask for

The criteria are outcomes; your controls are your own. The following is a practical map from common SOC 2 evidence requests to what a small team already has or needs (*this knowledgebase's interpretation*, to be confirmed with your auditor):

| Area | Typical evidence | Where to build it |
|---|---|---|
| Policies | Approved, dated, communicated, reviewed yearly | [Security Frameworks Map](security_frameworks_map.md); [write_security_policies](../../../skills/defensive_security/governance_and_compliance/write_security_policies/SKILL.md) |
| Risk assessment | A risk register, updated yearly | Same skill |
| Access control | Access reviews, MFA enforced, joiner/mover/leaver tickets | [Phishing-resistant authentication](../identity_and_access/phishing_resistant_authentication.md) |
| Change management | Pull requests with review, CI results, deploy history | [CI/CD security](../devsecops/ci_cd_security.md) |
| Logging and monitoring | Log retention, alerts, someone reading them | [Security logging and monitoring](../detection_and_monitoring/security_logging_and_monitoring.md) |
| Vulnerability management | Scans, patch timelines, pentest report | Vulnerability management skills |
| Incident response | A plan, and records of tests or real incidents | [Incident response lifecycle](../incident_response/incident_response_lifecycle.md) |
| Backups and recovery | Backup config and a restore test | [Backups and Recovery](../../engineering/infrastructure/backups_and_recovery.md) |
| Vendors | Inventory, reviews, DPAs | [manage_vendors_and_dpas](../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md) |
| People | Background-check policy, training completion, signed confidentiality terms | HR records |

For Type 2, evidence must show the control operated throughout the period. A quarterly access review that happened once, at the end, is a finding. Keep dated artefacts as you go.

## A small-company path

1. **Do the basics first.** Enforce MFA, remove shared accounts, restrict production access, require reviewed changes, back up and test restores, centralise logs. The [secure SaaS baseline](../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md) is a starting order.
2. **Write policies you will follow.** Short ones. An auditor tests that you do what the policy says.
3. **Choose scope and categories** with a prospective auditor in a readiness call.
4. **Run a gap assessment** against the criteria. Fix gaps before the audit window starts.
5. **Pick the auditor** (below) and the report type.
6. **Collect evidence continuously** into one place with dates, or the audit becomes an archaeology project.
7. **Treat findings as normal.** A Type 2 report can include exceptions; how you respond matters more than a clean report you cannot repeat.
8. **Repeat annually.** Reports are periodic; a stale report loses value.

## Choosing an auditor and tools

Compliance automation platforms collect evidence from your cloud, identity and code systems and help track tasks. They can save time and some bundle audit services; they do not replace the controls. This article does not endorse any product. Whatever you choose, check the auditor, not just the tool: the AICPA has published a notice that it is looking into allegations, published anonymously, about the business practices of a compliance vendor that offers SOC services. If auditors involved are found not to have performed audits in accordance with professional standards, not to have been enrolled in peer review, or to be unlicensed, the AICPA says it will take action with respect to its members. It also says SOC services should be thoroughly evaluated by service organizations and CPA firms.[^soc] The safe reading is to confirm that your report will be signed by a licensed CPA firm that is enrolled in peer review, and to ask for sample reports and references.

## Related assurance and questionnaires

Not every buyer asks for a SOC 2 report; many send a questionnaire instead. Two standard ones are worth knowing by name. The Cloud Security Alliance publishes the Consensus Assessments Initiative Questionnaire (CAIQ) alongside its Cloud Controls Matrix. Its v4.1 download page lists a CAIQ v4.1, the STAR Level 1 Security Questionnaire, as the version of the CAIQ that can be submitted to the STAR Registry, and says that the reference version of the CAIQ bundled with the Cloud Controls Matrix cannot be submitted; v4.1 is marked released 01/27/2026.[^ccm] CSA's STAR programme offers a self-assessment path (Level 1: submit the CAIQ) and a third-party audit path (Level 2); for Level 2 CSA lists certification (ISO/IEC 27001) or attestation (SOC 2), each combined with a CAIQ submission.[^csa] Filling in a CAIQ once and publishing it lets you answer many buyers' questions with a link. The Standardized Information Gathering (SIG) questionnaire from Shared Assessments is the other common one; it is named here only so you recognise it. [Answer security questionnaires](../../../skills/defensive_security/governance_and_compliance/answer_security_questionnaires/SKILL.md) turns this into a reusable answer bank.

ISO/IEC 27001 is a different, certification-based route; see [Security Frameworks Map](security_frameworks_map.md).

## Further reading

- [GDPR for SaaS Builders](gdpr_for_saas_builders.md): Article 28 requires a processor to make available the information needed to demonstrate compliance; a SOC 2 report is a common answer.
- The AICPA's SOC suite page, for the current criteria and guides.
- Your prospective auditor's readiness checklist.

## References

[^soc]: AICPA & CIMA, *System and Organization Controls: SOC Suite of Services*. https://www.aicpa-cima.com/topic/audit-assurance/audit-and-assurance-greater-than-soc-2 (accessed 2026-12-19).
[^tsc]: AICPA & CIMA, *2017 Trust Services Criteria (With Revised Points of Focus – 2022)*, resource page, September 30, 2023. https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022 (accessed 2026-12-19).
[^video]: AICPA & CIMA, *Maintaining high standards for SOC engagements*, Professional Insights. https://www.aicpa-cima.com/professional-insights/video/maintaining-high-standards-for-soc-engagements (accessed 2026-12-19).
[^ccm]: Cloud Security Alliance, *Cloud Controls Matrix and CAIQ v4.1*. https://cloudsecurityalliance.org/artifacts/cloud-controls-matrix-v4-1 (accessed 2026-12-19).
[^csa]: Cloud Security Alliance, *STAR*. https://cloudsecurityalliance.org/star (accessed 2026-12-19).
