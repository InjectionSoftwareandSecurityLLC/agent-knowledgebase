---
name: offensive_security
description: >
  Red team skills, done the maintainer's way: physical, social, and technical
  security assessments, operational methodology, and reporting. Use for
  authorized offensive security, penetration testing, social engineering,
  physical intrusion testing, or security reporting tasks.
sensitivity: public
---

# Offensive Security

Router for the `offensive_security` domain. Follow **one** link that matches the task and stop there. Don't read other entries.

> Client work happens in a separate workspace. Only abstracted, reusable lessons come back here ([sensitivity](../../core/conventions/sensitivity.md)).

## Subdomains

Offensive security across **people, process and technology**, plus practice ranges. (More land as the build proceeds.)

| Subdomain | Use when |
|---|---|
| [methodology](methodology/README.md) | Running an engagement: scope, rules of engagement, acting within scope, planning, adversary emulation (process) |
| [reporting](reporting/README.md) | Turning an engagement into findings a client can act on: report, findings, risk rating, debrief, retest (process) |
| [social_engineering](social_engineering/README.md) | Human tradecraft: pretexting, OSINT, phishing, vishing, impersonation, lures and awareness (people) |
| [physical](physical/README.md) | Physical red teaming: covert entry, recon, locks and badges, drop devices, safety and authorization (people) |
| [recon](recon/README.md) | Target development: OSINT, DNS, network scanning, service enumeration, attack-surface mapping (technology) |
| [initial_access](initial_access/README.md) | Gaining the first foothold: payload delivery, external services, rogue Wi-Fi, handoff to C2 (technology) |
| [exploitation](exploitation/README.md) | Turning a vulnerability into access: web, binary, public-exploit triage, weaponization, priv-esc concepts (technology) |
| [credentials](credentials/README.md) | Attacking accounts and passwords: spraying, brute forcing, stuffing, cracking, dumping (technology) |
| [c2_and_infrastructure](c2_and_infrastructure/README.md) | Standing up and operating C2 and operator infrastructure so the test yields detections: frameworks, beacons, redirectors, opsec (technology) |
| [post_exploitation](post_exploitation/README.md) | After the foothold: host enum, priv-esc, persistence, lateral movement, defense evasion, collection and exfiltration — with detection (technology) |
| [offensive_development](offensive_development/README.md) | Building your own tooling: implant design, loaders, payload protection, opsec, safe emulation — concepts and detection, references engineering (technology) |
| [labs_and_ranges](labs_and_ranges/README.md) | Practice and test environments: vulnerable labs, King-of-the-Hill, emulation ranges, lab automation, safe malware handling (labs) |

## Skills

Start every engagement at [work_within_scope](methodology/work_within_scope/SKILL.md): the permission-to-act rule the whole domain assumes. Then follow the subdomain that fits the task. The methodology tool [`scope_check.py`](methodology/scope_check.py) scaffolds and validates the engagement scope file.

## If nothing fits

Nothing in the knowledgebase covers this yet. Do the task with general knowledge, grill the maintainer if unsure, and afterward offer to capture what was learned ([write_skill](../../core/skills/write_skill/SKILL.md)).

**General methods that fit this domain:** scoping questions for a client ([ask_someone](../../core/skills/ask_someone/SKILL.md)) · planning an engagement whose route isn't clear ([map_big_work](../../core/skills/map_big_work/SKILL.md)) · a routine that repeats on every job ([plan_recurring_work](../../core/skills/plan_recurring_work/SKILL.md)) · learning a technique ([teach](../../core/skills/teach/SKILL.md)).

**Permission to act:** every engagement runs under written authorization and within an agreed scope. The rule, and the scope-file check, are in [work_within_scope](methodology/work_within_scope/SKILL.md): read the scope file first, work freely inside it, stop at its edge; with no scope file, act against nothing. Start there before any actioning skill.

**Building or changing your own tools:** use the [engineering](../engineering/SKILL.md) methods as they are. The ones that matter most here: finding why a tool or exploit fails in the lab ([diagnosing_bugs](../engineering/practices/diagnosing_bugs/SKILL.md)) · trying an idea before committing to it ([prototyping](../engineering/practices/prototyping/SKILL.md)) · reading code you didn't write before running it ([change_review](../engineering/practices/change_review/SKILL.md)) · documenting a tool, with its authorized use and lab setup first ([project_docs](../engineering/practices/project_docs/SKILL.md)).

**Not for client targets:** jobs that run unattended ([repo_automation](../engineering/build_and_release/repo_automation/SKILL.md)) are for our own repositories.

Wiki for this domain: [wiki/offensive_security](../../wiki/offensive_security/README.md).
