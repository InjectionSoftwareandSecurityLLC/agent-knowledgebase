---
name: automate_infrastructure
description: >
  Script operator infrastructure as disposable code on an authorized engagement,
  and document the common fingerprint it produces for the client. Use when
  provisioning C2, redirectors or staging hosts from templates rather than by
  hand, and when planning their clean teardown.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/c2_and_infrastructure/infrastructure_automation.md
external:
  - path: ../../../engineering/infrastructure/README.md
    by: author
    summary: >
      The engineering domain's infrastructure skills: infrastructure as code,
      provisioning and configuration management. This skill defers the method
      there and keeps only the offensive/defensive framing.
---

# Automate Infrastructure

**Use this when:** standing up operator infrastructure from code so a whole operation can be built and destroyed on command, and you need both a clean teardown and a record of the fingerprint the automation produced.

**Gate — work within scope.** Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement. Read the engagement scope file first ([work_within_scope](../../methodology/work_within_scope/SKILL.md)); the cloud or hosting accounts used must be covered.

## Rules
- **The method is engineering; the framing is here.** Infrastructure as code and configuration management are general techniques — follow [engineering infrastructure](../../../engineering/infrastructure/README.md) for how to write, apply and tear down. This skill covers why operators do it and what it leaves for a defender.
- **Consistency is a fingerprint.** A template that builds every host the same way gives every host the same TLS/JARM hash, ports and default pages. Record the template's common artifacts so the client can turn that commonality into one detection rule ([infrastructure_automation](../../../../wiki/offensive_security/c2_and_infrastructure/infrastructure_automation.md)).
- **Vary per engagement.** Reused templates, certificates and naming schemes let threat intel link infrastructure across jobs; change them between engagements.
- **Disposable means documented.** Scripted teardown should leave an exact inventory of what existed, when, and from which accounts — for deconfliction and for the client's record ([operational security](../../../../wiki/offensive_security/methodology/operational_security.md)).
- **Management-tool-as-C2 is loud in the wrong place.** If configuration management (e.g. SaltStack, as in `BadSalt`) doubles as the C2 channel, note that a master in an unexpected place is itself a finding.

## Steps
1. Confirm scope covers every account and provider the automation will touch.
2. Define the infrastructure as code using the engineering methods; keep per-engagement variation in the template.
3. Record the template's common artifacts (TLS fingerprint, ports, default responses, naming) as the shared fingerprint.
4. Apply, register each asset with the deconfliction contact, and log it.
5. At close, tear down via the script and keep the inventory of what existed for the report.
6. For the report, hand the client the shared-fingerprint record so one rule can cover the fleet.

## Decisions
- If a single template builds the whole fleet → document the one fingerprint as a fleet-wide detection; do not assume the hosts look independent.
- If configuration management also carries C2 → flag the unexpected-master detection explicitly.
- If the automation mechanics are the question → defer to [engineering infrastructure](../../../engineering/infrastructure/README.md).
- If unsure → grill the maintainer.
