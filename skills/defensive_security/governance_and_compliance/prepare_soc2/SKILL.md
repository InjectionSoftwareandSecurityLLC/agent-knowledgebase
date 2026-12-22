---
name: prepare_soc2
description: >
  Prepare a small SaaS company for a first SOC 2 report: decide whether it is
  needed, scope the system and categories, close gaps, collect evidence
  continuously, choose and vet an auditor, and pick Type 1 or Type 2. Use when
  a customer asks for a SOC 2 report or you plan to pursue one.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/governance_and_compliance/soc2_overview.md
  - ../../../../wiki/defensive_security/governance_and_compliance/security_frameworks_map.md
external: []
---

# Prepare for SOC 2

**Use this when:** a buyer asks for a SOC 2 report, or you decide to get one. Scope: a small SaaS company; one report, one system.
## Rules
- **A SOC 2 report is a CPA firm's opinion, not a certificate.** Only a licensed CPA firm can issue it.
- **Basics before paperwork**: MFA everywhere, no shared accounts, reviewed changes, tested backups, central logs, vendor inventory.
- **Scope narrowly and honestly**: the production system customers buy; the categories customers need (start with Security).
- **Write policies you follow.** The auditor tests practice against the page.
- **Collect evidence as you go**, dated, in one place. Type 2 needs proof across the whole period.
- **Vet the auditor** (licensed CPA firm, enrolled in peer review, references, sample report), and any compliance platform separately. No tool replaces the controls.
- **Ask the auditor for the Type 2 period** they will accept; do not assume one.

## Steps
1. Ask the buyer what they need: a report, or answers to a questionnaire ([answer_security_questionnaires](../answer_security_questionnaires/SKILL.md)) may do.
2. Define scope: system boundary, subservice organisations (cloud host, database), categories, report type.
3. Gap-assess against the criteria with a readiness call or a self-review; list each gap with an owner and date.
4. Close gaps: [write_security_policies](../write_security_policies/SKILL.md), a risk register, access reviews, change management, logging, vulnerability management, incident response plan and a tabletop, backup restore test, [manage_vendors_and_dpas](../manage_vendors_and_dpas/SKILL.md), onboarding and offboarding checklists, security training.
5. Pick the auditor; agree scope, categories, Type 1 or 2 and the period in writing.
6. Run the controls and save evidence monthly (access review, restore test, vulnerability tickets, training records).
7. Support the audit: answer requests promptly; fix exceptions and record the response.
8. Publish: share the report under NDA; update your trust page and answer bank. Calendar next year's period.

## Decisions
- If a deal is blocked now and controls are new → Type 1 first, Type 2 later.
- If only a few customers ask → a CAIQ or a standard answer bank may be enough for now.
- If a category adds no customer value → leave it out; each one adds evidence work.
- If a vendor promises SOC 2 in weeks → check the auditor's licence and peer review before signing.
- If the AICPA criteria changed → ask the auditor which version your period uses.
- If unsure → grill the maintainer.
