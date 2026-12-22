---
sensitivity: public
---

# Methodology

Skills for running an authorized security engagement: agreeing scope and rules, acting only within them, planning the work and emulating a named adversary. [work_within_scope](work_within_scope/SKILL.md) is the permission-to-act rule that every other security skill assumes.

| Item | What it's for |
|---|---|
| [work_within_scope](work_within_scope/SKILL.md) | The act rule: read the scope file first, work freely inside it, stop at its edge, ask when there is none |
| [scope_engagement](scope_engagement/SKILL.md) | Agree and record scope, third parties, contacts and the authorization reference |
| [write_rules_of_engagement](write_rules_of_engagement/SKILL.md) | Write the ROE: activities, halt criteria, deconfliction, data handling, signatures |
| [plan_engagement](plan_engagement/SKILL.md) | Pick the engagement type, phases, roles, infrastructure and data plan |
| [emulate_adversary](emulate_adversary/SKILL.md) | Run an intelligence-led test of a named actor using ATT&CK |
| [`scope_check.py`](scope_check.py) | Tool: scaffold a scope file and check it (fields, signed authorization, dates) before acting — `scaffold`, `check`, `selftest` |

Depth is in the [methodology wiki](../../../wiki/offensive_security/methodology/README.md).
