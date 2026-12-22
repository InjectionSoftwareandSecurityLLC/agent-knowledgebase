---
name: write_security_policies
description: >
  Write the minimum security policy set and a risk register for a small SaaS
  company, aligned to NIST CSF 2.0 and CIS Controls IG1. Use when a customer,
  auditor or your own growth requires written policies and a risk register.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/governance_and_compliance/security_frameworks_map.md
external: []
---

# Write Security Policies

**Use this when:** you need policies and a risk register for SOC 2, a customer, or to run the company deliberately. Scope: a team under about twenty people.
## Rules
- **Default set of eleven policies**: information security; access control and authentication; acceptable use and endpoints; data classification, retention and deletion; secure development and change management; vendor management; incident response and breach notification; backup, continuity and recovery; logging and monitoring; vulnerability and patch management; risk management.
- **One to two pages each**, plain language, with an owner, a version, an approval date and a yearly review date.
- **Write what you do**, then improve. A policy the team does not follow is a finding.
- **Each policy points to its procedure** (the matching skill or runbook), not the other way round.
- **IG1 is the minimum bar** for content; add IG2 items only when risk demands.
- **Keep a risk register** (ID, risk, asset, likelihood, impact, controls, response, owner, due date, status), reviewed at least yearly and after incidents.
- **Approve and communicate**: the founder or CEO signs; staff acknowledge at hire and yearly.

## Steps
1. Create a `policies/` folder in a private repo or doc space with version history.
2. For each of the eleven, copy the structure: purpose, scope, rules, roles, exceptions, review, related procedures.
3. Fill rules from current practice; mark aspirations as *target* with a date.
4. Build the risk register from the data and vendor inventory plus a threat-model pass; rank low, medium, high.
5. Assign each risk a response (mitigate, avoid, transfer, accept) and an owner.
6. Map each policy to CSF 2.0 and CIS IG1 in one table for questionnaires and auditors.
7. Collect acknowledgements; calendar reviews.
8. After any incident, audit finding or architecture change, update the policy and register.

## Decisions
- If a policy would promise what you can't do → write the real practice and the plan.
- If software security needs depth → add ASVS as the requirement list and SAMM only for maturity planning.
- If a customer demands a framework → map your policies to it rather than writing a second set.
- If a policy is rarely used (e.g. physical security for a remote team) → one paragraph in the information security policy.
- If unsure → grill the maintainer.
