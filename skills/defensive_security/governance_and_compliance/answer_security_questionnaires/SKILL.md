---
name: answer_security_questionnaires
description: >
  Answer customer security questionnaires quickly and honestly with a reusable
  answer bank, a trust page and a published CAIQ. Use when a buyer sends a
  security questionnaire (CAIQ, SIG or a custom one) or asks for evidence.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/governance_and_compliance/soc2_overview.md
  - ../../../../wiki/defensive_security/governance_and_compliance/gdpr_for_saas_builders.md
external: []
---

# Answer Security Questionnaires

**Use this when:** a customer sends a security questionnaire, a vendor assessment or a request for policies and reports.
## Rules
- **Be truthful.** An overclaim becomes a contract or misrepresentation problem later.
- **State gaps as gaps**, with a plan and a date. *not yet; planned for Q2* beats a false yes.
- **One source of truth**: a maintained answer bank (question, canonical answer, evidence link, owner, last reviewed), not copy-paste from the last reply.
- **Answer from facts**, from configs and policies, not from memory. An engineer reviews technical answers.
- **Share evidence under NDA**; send summaries before reports.
- **Never send secrets, internal diagrams with addresses, or customer data** in answers.

## Steps
1. Triage: what framework (CAIQ, SIG, custom); what deadline; is a SOC 2 report or CAIQ link enough?
2. Fill the CAIQ once (the STAR Level 1 Security Questionnaire version, not the reference copy bundled with the CCM) and publish to the STAR Registry if useful.
3. Build the answer bank from your policies, the vendor inventory, GDPR processor duties and the incident plan; tag each answer with its evidence.
4. For each new questionnaire: match questions to the bank, answer the rest, and add them back.
5. Have a technical reviewer check anything about encryption, access, isolation, backups, logging and incidents.
6. Publish a trust page: security overview, sub-processor list, DPA, certifications or reports available on request, a security contact.
7. Log each questionnaire: customer, date, who answered, gaps admitted.
8. Review the bank quarterly and after any incident or architecture change.

## Decisions
- If the question asks for something you don't do → say so; add a roadmap item only if you will do it.
- If a customer wants a bespoke control (single-tenant, own keys) → quote scope and price; do not promise.
- If the same gap appears in several questionnaires → move it up the backlog.
- If a question reveals sensitive detail → answer at a general level and offer a call under NDA.
- If unsure → grill the maintainer.
