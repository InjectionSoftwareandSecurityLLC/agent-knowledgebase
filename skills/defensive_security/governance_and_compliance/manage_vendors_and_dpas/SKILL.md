---
name: manage_vendors_and_dpas
description: >
  Run vendor management for a small SaaS company: inventory, tiering by data
  access, due diligence, DPAs and sub-processor lists, change monitoring and
  offboarding. Use when adding, reviewing or removing a vendor, or when
  signing or sending a DPA.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/governance_and_compliance/gdpr_for_saas_builders.md
  - ../../../../wiki/defensive_security/governance_and_compliance/security_frameworks_map.md
external: []
---

# Manage Vendors and DPAs

**Use this when:** you add, renew, review or remove a vendor, receive a customer's DPA, or maintain your own sub-processor list. Not legal advice; counsel reviews DPAs.
## Rules
- **Keep one inventory**: vendor, purpose, owner, data it sees, region, contract and DPA status, renewal date, tier.
- **Tier by data access**: Tier 1 sees customer or personal data, or can reach production; Tier 2 sees internal data only; Tier 3 sees nothing sensitive.
- **Tier 1 gets due diligence before use**: security report or questionnaire, breach notice terms, encryption, region, sub-processors, deletion at exit.
- **Controllers authorise processors; processors authorise sub-processors.** Do not add a Tier 1 vendor handling customer data without checking your own DPA terms (general or specific authorisation, change notice).
- **Flow down**: your vendor DPA must carry the obligations in yours.
- **Least access**: SSO, scoped API keys, no shared accounts; keys in your secret store.
- **Every vendor has an exit plan**: export and deletion.

## Steps
1. Add the vendor to the inventory before connecting it; assign tier and owner.
2. Tier 1: ask for their SOC 2 or ISO report, DPA, sub-processor list, breach-notice timeline; read the exceptions.
3. Check the DPA covers: instructions-only processing, confidentiality, security, sub-processors, assistance with rights and breaches, deletion or return at end, audit information; international transfer mechanism if data leaves the EEA.
4. Sign the DPA; file it with the inventory entry.
5. Update your public sub-processor list and notify customers per your DPA's notice period.
6. Review Tier 1 yearly: new report, new sub-processors, incidents, price and terms changes.
7. Offboard: revoke access and keys, export data, request deletion and written confirmation, update inventory and sub-processor list, rotate secrets they held.
8. When a customer sends their DPA: compare to your standard; flag deadlines, audit rights and liability to counsel.

## Decisions
- If a vendor will not sign a DPA and handles customer personal data → do not use it for that data.
- If a vendor has an unremediated breach → ask for the incident report, check what of yours was touched, rotate.
- If a vendor is acquired or changes sub-processors → re-review before the change date.
- If a free tool is attractive for customer data → treat it as Tier 1 or keep data out.
- If unsure → grill the maintainer.
