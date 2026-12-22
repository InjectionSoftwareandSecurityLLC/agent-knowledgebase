---
title: "DevSecOps Overview"
summary: "What DevSecOps means for a solo or small team shipping a multi-tenant SaaS, why the delivery pipeline is a target, and the reasoning behind the ordered baseline in the secure_saas_baseline skill."
sensitivity: public
skills:
  - ../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md
external:
  - path: ../../engineering/secure_coding/threat_modeling.md
    by: author
    summary: >
      The four-question threat modeling method and STRIDE, used here as the
      design-time step of the baseline.
  - path: ../../engineering/secure_coding/secrets_management.md
    by: author
    summary: >
      Where secrets may live, rotation and what to do after a leak; the
      baseline's first-day secrets steps rest on it.
  - path: ../../engineering/secure_coding/software_supply_chain.md
    by: author
    summary: >
      Lockfiles, hashes, install scripts, SBOMs and an introduction to SLSA
      and signing; the baseline's dependency steps rest on it.
last_verified: 2026-12-19
---

# DevSecOps Overview

> **In short:** DevSecOps is putting security checks and controls into the same pipeline that builds and ships the software, so problems are found early and the pipeline itself is not the easy way in. For a small team the useful version is short: protect the credentials and the pipeline first, add automatic gates second, and prove where your builds came from third.

*DevSecOps* joins development, security and operations into one flow instead of a security review at the end. The OWASP DevSecOps Guideline states the aim as: "detect security issues (by design or application vulnerability) as early as possible."[^guideline] That sentence is the whole idea. Everything else in this domain is a way of making early detection cheap and making the delivery path hard to abuse.

## Why the pipeline is a target

A CI/CD system is where source code, secrets, build tools and production access meet. OWASP's CI/CD risks project says that attackers have noticed: "CI/CD services provide an efficient path to reaching an organization's crown jewels."[^cicd] For a small SaaS the *crown jewels* are the customers' data and the credentials that reach it. A workflow that holds a deploy key and runs code from pull requests is one mistake away from handing both over.

OWASP's list names ten risks, from insufficient flow control and weak identity management through dependency chain abuse and poisoned pipeline execution to missing logging.[^cicd] [CI/CD security](ci_cd_security.md) maps those to controls a small team can apply.

## Three layers: process, people, technology

The domain router groups defences as process, people and technology. In the pipeline that means:

| Layer | In a small team | Example |
|---|---|---|
| Process | A written, short routine that does not depend on memory | A pull request is the only way into `main`; a threat model for each new trust boundary |
| People | Few accounts, each hard to take over | Phishing-resistant sign-in for the repository owner; nobody shares a login |
| Technology | Automatic checks that fail the build | Secret scanning on push, dependency review on pull requests, pinned actions |

The technology layer is the easiest to automate and the easiest to over-buy. The process and people layers cost little and prevent the incidents that scanners cannot see, such as a stolen owner account.

## Two frameworks that give a vocabulary

**NIST SSDF** (SP 800-218, version 1.1, published February 2022) recommends "a core set of high-level secure software development practices that can be integrated into each SDLC implementation."[^ssdf] It is written for producers and buyers of software and is the reference that many questionnaires and regulations point at. A small team does not need to implement it formally; it is useful as a checklist to confirm that the whole life of the software, from preparing the environment through release to responding to vulnerabilities, is covered at least once.

**CISA's Secure by Design** guidance, updated on 25 October 2023 with international partners, asks software manufacturers to follow three principles: "Take Ownership of Customer Security Outcomes, Embrace Radical Transparency and Accountability, and Lead From the Top."[^sbd] For a founder the third principle is simply that security is on the founder's task list, not delegated away.

## How the baseline is ordered

The [secure_saas_baseline](../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md) skill groups steps into three tiers: first day, before launch, first quarter. The ordering is *our interpretation*, not a published standard. It follows three rules.

1. **Credentials and identity before scanners.** A leaked deploy token or a taken-over repository owner defeats every later control, so account hardening, secret hygiene and a minimal-permission pipeline come first. These are mostly settings, not tools.
2. **Prevent before detect before prove.** Push protection and pinned actions stop a mistake; scanners find ones that slipped through; provenance and attestations let someone else check your claims. Each later layer assumes the earlier one.
3. **Cheap and automatic before manual.** A check that runs on every pull request without anyone remembering it beats a quarterly review. Reviews still matter for things tools miss, such as authorisation logic in AI-written code ([AI-assisted development risks](ai_assisted_development_risks.md)).

## What only matters at larger scale

A solo or small team can skip, at first:

- SLSA Build L3 and organisation-wide reusable workflows (see [supply chain integrity](supply_chain_integrity.md)); Build L2 from a hosted platform is a reasonable first step.
- Kubernetes admission controllers that enforce attestations.
- Delegated bypass and approval workflows for push protection;[^pushprot] they pay off with many contributors.
- Formal SSDF mapping, until a customer or auditor asks.

What should *not* be skipped because the team is small: secret scanning, least-privilege pipeline tokens, a protected `main`, and a record of which dependencies you ship.

## Where the pieces live in this knowledgebase

| Question | Go to |
|---|---|
| What do I do first? | [secure_saas_baseline](../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md) |
| How do I harden the pipeline? | [CI/CD security](ci_cd_security.md) |
| What do I check automatically? | [pipeline_security_gates](../../../skills/defensive_security/devsecops/pipeline_security_gates/SKILL.md) |
| How do I trust what I build and consume? | [supply chain integrity](supply_chain_integrity.md) |
| How do I handle code an assistant wrote? | [AI-assisted development risks](ai_assisted_development_risks.md) |
| Where do I learn more? | [learning resources](learning_resources.md) |

## Common traps

- **Buying tools before settings.** A scanner on a repository whose owner account has no strong sign-in protects little.
- **A gate nobody can pass.** If a scan fails on hundreds of old findings, people bypass it. Start by blocking only *new* problems on pull requests.
- **Treating green checks as proof.** A gate shows the absence of what it knows how to find.
- **Doing it once.** Pipelines change; recheck permissions and pinned versions when workflows change.

## References

[^guideline]: OWASP Foundation, *OWASP DevSecOps Guideline*, OWASP Project. https://owasp.org/www-project-devsecops-guideline/ (accessed 2026-12-19).
[^cicd]: OWASP Foundation, *OWASP Top 10 CI/CD Security Risks*, OWASP Project. https://owasp.org/www-project-top-10-ci-cd-security-risks/ (accessed 2026-12-19).
[^ssdf]: Murugiah Souppaya, Karen Scarfone and Donna Dodson, *Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities*, NIST SP 800-218, February 2022. https://csrc.nist.gov/pubs/sp/800/218/final (accessed 2026-12-19).
[^sbd]: CISA, *Secure-by-Design*, revision date 25 October 2023. https://www.cisa.gov/resources-tools/resources/secure-by-design (accessed 2026-12-19).
[^pushprot]: GitHub, *Push protection*, GitHub Docs. https://docs.github.com/en/code-security/concepts/secret-security/about-push-protection (accessed 2026-12-19).
