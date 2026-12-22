---
title: Security Frameworks Map
summary: "How NIST CSF 2.0, CIS Controls v8.1, ISO/IEC 27001, SOC 2, OWASP ASVS and SAMM relate to each other, which to start with as a small team, and the minimum policy set and risk register that nearly every framework and customer asks for."
sensitivity: public
skills:
  - ../../../skills/defensive_security/governance_and_compliance/write_security_policies/SKILL.md
  - ../../../skills/defensive_security/governance_and_compliance/prepare_soc2/SKILL.md
external:
  - path: ../../../skills/engineering/secure_coding/secure_code_review/SKILL.md
    by: author
    summary: >
      A code review procedure that can use ASVS as its checklist.
last_verified: 2026-12-19
---

# Security Frameworks Map

> **In short:** Frameworks are shared vocabularies, not competing religions. For a small team, use CIS Controls v8.1 Implementation Group 1 as the to-do list, NIST CSF 2.0 as the way to explain and track it, OWASP ASVS and SAMM for the software side, and SOC 2 or ISO/IEC 27001 only when a customer needs an independent report. Underneath all of them sit the same two documents: a short set of policies and a risk register.

Security frameworks multiply because they answer different questions: what outcomes should a security programme achieve, which controls come first, how can a third party attest to them, and how do we build software securely. Customers will name one or another in a questionnaire. Knowing how they overlap lets you build once and answer many times. For the audit side see [SOC 2 Overview](soc2_overview.md); for the law, [GDPR for SaaS Builders](gdpr_for_saas_builders.md).

## The frameworks at a glance

| Framework | What it is | Kind | Use it to |
|---|---|---|---|
| NIST CSF 2.0 | Outcomes organised into six functions | Voluntary framework | Structure and explain a programme; report to executives and customers |
| CIS Controls v8.1 | Prioritised safeguards in 18 controls | Prescriptive list | Decide what to do first |
| ISO/IEC 27001 | An international standard for an information security management system | Certifiable standard | Get a certificate some customers and regions expect |
| SOC 2 | A CPA's report on controls against the Trust Services Criteria | Attestation | Give customers independent assurance |
| OWASP ASVS | Verifiable requirements for application security | Requirements list | Specify and test what your app must do |
| OWASP SAMM | A maturity model for software security practices | Maturity model | Plan improvement of how you build software |

### NIST Cybersecurity Framework 2.0

CSF 2.0, published February 26, 2024, organises cybersecurity outcomes at the highest level into six functions: Govern, Identify, Protect, Detect, Respond and Recover.[^csf] The Govern function covers the organisation's cybersecurity risk management strategy, expectations and policy, including an understanding of organisational context, strategy and supply chain risk management, roles and responsibilities, policy, and oversight.[^csf] Its Core is a hierarchy of functions, categories and subcategories describing outcomes in terms a broad audience can understand, regardless of their security expertise.[^csf] NIST says that although the CSF is not prescriptive, it helps users learn about and select outcomes, with suggestions for achieving them in online resources: Quick-Start Guides, Implementation Examples, and Informative References that point to guidance in existing standards, frameworks and regulations.[^csf] NIST also advertises a small-business guide, Cybersecurity White Paper 50, for using CSF 2.0 by non-employer firms.[^nist-home]

The CSF is where several other documents meet. NIST SP 800-61 Rev. 3, the incident response guide, is built on it (see [the lifecycle article](../incident_response/incident_response_lifecycle.md)), and the CIS Controls were re-aligned to it in v8.1.[^cis81]

### CIS Controls v8.1

The CIS Critical Security Controls are a prioritised set of Safeguards to defend against the most prevalent cyber attacks, and they are mapped to and referenced by multiple legal, regulatory and policy frameworks.[^cis81] Version 8.1 is an iterative update to v8 with updated alignment to evolving industry standards, revised asset classes and Safeguard descriptions, and the addition of the Govern security function from NIST CSF 2.0.[^cis81] CIS lists 18 Controls, from inventory of enterprise assets and software, through data protection, account management, vulnerability management and audit log management, to service provider management, application software security, incident response management and penetration testing.[^cislist]

What makes it useful for a small team is Implementation Groups. CIS describes them as the recommended guidance for prioritising implementation, divided into three groups based on risk profile and available resources, with 153 Safeguards in total in v8 and v8.1. It says every enterprise should start with IG1, defined as "essential cyber hygiene", the foundational set of Safeguards every enterprise should apply against the most common attacks; IG2 builds on IG1 and IG3 comprises all the Controls and Safeguards.[^cisig] A solo engineer's honest plan is: do IG1, record gaps, and do not chase IG2 and IG3 until a customer or risk demands it.

### ISO/IEC 27001:2022

ISO/IEC 27001 is the international standard for information security management systems, issued with a 2022 edition. The ISO web page for it could not be fetched for this article, so no further detail is given here beyond what CSA states: CSA's STAR Level 2 accepts ISO/IEC 27001 certification, or a SOC 2 attestation, combined with a CAIQ submission.[^csa] Check the ISO site and an accredited certification body before planning around it; it matters most when customers ask for the certificate by name (*interpretation*).

### SOC 2

An attestation, not a framework: a CPA firm reports on your controls against the AICPA Trust Services Criteria. See [SOC 2 Overview](soc2_overview.md).

### OWASP ASVS and SAMM

These two cover the software side that the general frameworks treat lightly. The OWASP Application Security Verification Standard provides a basis for testing web application technical security controls and gives developers a list of requirements for secure development.[^asvs] The project's page lists ASVS 5.0.0, published 30 May 2025, as the stable release.[^asvs] The Software Assurance Maturity Model is an open framework to help organisations formulate and implement a software security strategy tailored to their risks, evaluate existing practices, build a balanced programme in iterations, and measure improvement.[^samm] ASVS says *what the application must do*; SAMM says *how mature your practices are*. A small team can use ASVS as a review checklist (see [secure code review](../../../skills/engineering/secure_coding/secure_code_review/SKILL.md)) and skim SAMM only when it grows.

## How they relate

*This section is interpretation, built on the facts above.*

- **CSF 2.0 is the common language.** Informative References in the CSF map each outcome to other standards, and CIS and NIST's incident guide align to it.[^csf][^cis81]
- **CIS IG1 is the starter plan.** It tells you what to do; the CSF tells you how to describe it.
- **SOC 2 and ISO/IEC 27001 are the assurance layer.** They prove to third parties that you do what you say. Both are easier on top of IG1-level basics and a policy set.
- **ASVS and SAMM sit beside, not inside.** They deepen the software-security part of any of the above.
- **Law is separate.** GDPR Article 32 asks for appropriate measures without prescribing a framework; adhering to approved certification mechanisms can be one element of showing it.[^art32] A framework you follow is evidence, not immunity.

## The minimum policy set

Every framework and most customers expect written policies. NIST CSF's Policy category states the outcome: policy for managing cybersecurity risks is established based on organisational context, cybersecurity strategy and priorities and is communicated and enforced (GV.PO-01), and reviewed, updated and communicated (GV.PO-02).[^csf] The default set below is the *chosen default for a small SaaS company* in this knowledgebase, not a quotation from any one standard. Keep each to one or two pages that you will follow:

| Policy | Covers |
|---|---|
| Information security policy | Scope, roles (who owns security), principles, exceptions process |
| Access control and authentication | MFA, least privilege, joiner/mover/leaver, access reviews, admin accounts |
| Acceptable use and endpoint security | Laptops, disk encryption, screen lock, personal devices, AI tool use |
| Data classification, retention and deletion | What data you hold, how it is handled, how long, how it is deleted |
| Secure development and change management | Reviewed changes, CI checks, secrets handling, dependency updates |
| Vendor and third-party management | Inventory, due diligence by tier, DPAs, offboarding |
| Incident response and breach notification | The plan, roles, contacts, notice duties |
| Backup, continuity and recovery | What is backed up, restore tests, RTO and RPO targets |
| Logging and monitoring | What is logged, retention, who reviews |
| Vulnerability and patch management | Scan cadence, severity timelines |
| Risk management | How the register is kept and reviewed |

Policies that the team does not follow are worse than none: an auditor, or an incident, will compare practice to the page.

## A risk register

CSF's Identify function includes risk assessment outcomes: threats, vulnerabilities, likelihoods and impacts are used to understand inherent risk and to inform risk response prioritisation (ID.RA-05), and risk responses are chosen, prioritised, planned, tracked and communicated (ID.RA-06).[^csf] A register is a spreadsheet that does this. A workable shape:

| Field | Note |
|---|---|
| ID, date raised | |
| Risk | One sentence: what could happen to what |
| Asset or data affected | Tie to the vendor and data inventory |
| Likelihood, impact | Low, medium, high is enough at this size |
| Existing controls | |
| Response | Mitigate, avoid, transfer or accept |
| Owner and due date | A person, not a team |
| Status and last review | Review at least yearly, and after each incident |

## Further reading

- [prepare_soc2](../../../skills/defensive_security/governance_and_compliance/prepare_soc2/SKILL.md), when a customer asks for a report.
- CIS Controls v8.1 download (PDF and spreadsheet) and the Implementation Groups page.
- NIST CSF 2.0, the Core and Quick-Start Guides on the NIST website.

## References

[^csf]: National Institute of Standards and Technology, *The NIST Cybersecurity Framework (CSF) 2.0*, NIST CSWP 29, February 26, 2024. https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf (accessed 2026-12-19).
[^nist-home]: NIST, *Cybersecurity Framework*. https://www.nist.gov/cyberframework (accessed 2026-12-19).
[^cis81]: Center for Internet Security, *CIS Critical Security Controls Version 8.1*. https://www.cisecurity.org/controls/v8-1 (accessed 2026-12-19).
[^cislist]: Center for Internet Security, *The 18 CIS Critical Security Controls*. https://www.cisecurity.org/controls/cis-controls-list (accessed 2026-12-19).
[^cisig]: Center for Internet Security, *CIS Critical Security Controls Implementation Groups*. https://www.cisecurity.org/controls/implementation-groups (accessed 2026-12-19).
[^csa]: Cloud Security Alliance, *STAR*. https://cloudsecurityalliance.org/star (accessed 2026-12-19).
[^asvs]: OWASP, *OWASP Application Security Verification Standard (ASVS)*, project page. https://owasp.org/www-project-application-security-verification-standard/ (accessed 2026-12-19).
[^samm]: OWASP, *OWASP SAMM*, project page. https://owasp.org/www-project-samm/ (accessed 2026-12-19).
[^art32]: Regulation (EU) 2016/679, Article 32, as reproduced at gdpr-info.eu. https://gdpr-info.eu/art-32-gdpr/ (accessed 2026-12-19).
