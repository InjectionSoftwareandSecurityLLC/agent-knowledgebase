---
name: harden_c2_opsec
description: >
  Understand and document what the defence sees of operator infrastructure on an
  authorized engagement, and reduce the tells deliberately. Use when reviewing C2
  and infrastructure opsec and producing the detection record the client takes
  away.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/c2_and_infrastructure/c2_opsec.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/c2_frameworks.md
external: []
---

# Harden C2 Opsec

**Use this when:** reviewing the operational security of operator infrastructure — servers, domains, certificates, templates and beacons — and producing an honest record of where it was visible to a defender.

**Gate — work within scope.** Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement. Read the engagement scope file first ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).

## Rules
- **Opsec is understood through the defender's eyes.** For every asset, name the tell and the defender's move: TLS/JARM fingerprint, logged certificate, domain age and resemblance, reused template, beacon rhythm ([c2_opsec](../../../../wiki/offensive_security/c2_and_infrastructure/c2_opsec.md)).
- **The best output is an honest record, not an invisible operation.** The engagement's value is telling the client where the infrastructure *was* visible, so each tell becomes a detection they can build.
- **Never hide from the white team.** Hardening against the client's SOC is a goal the ROE may grant; it never extends to the deconfliction contacts, who must always be able to tie an asset to the test ([operational security](../../../../wiki/offensive_security/methodology/operational_security.md)).
- **Infrastructure opsec is only half.** Engagement-wide opsec (confidentiality, client data, clean-up) lives in the methodology domain; keep this review to the infrastructure tells.

## Steps
1. List every operator asset in scope (servers, listeners, redirectors, domains, certificates, staging hosts).
2. For each, record its tells: TLS/JARM fingerprint, certificate and whether it appeared in certificate transparency, domain age and resemblance, what it shares with other assets, and beacon interval/jitter.
3. Reduce the tells you can before use (change framework defaults, vary per engagement), and note which you could not.
4. Confirm every asset is registered with the deconfliction contact.
5. For the report, hand the client the per-asset detection record — the deliverable of the whole subdomain.

## Decisions
- If a tell cannot be reduced in time → document it as a guaranteed detection rather than relying on the asset for stealth.
- If active traffic filtering (T1665-style) is used to evade researcher probes → record that the conditional behavior is itself a signal a varied probe exposes.
- If the question is engagement-wide opsec rather than infrastructure → defer to the methodology domain's operational security.
- If unsure → grill the maintainer.
