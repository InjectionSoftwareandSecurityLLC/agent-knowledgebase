---
sensitivity: public
---

# DevSecOps pack

Skills and articles for an engineer who builds and runs their own product and has to secure it: a small team or one person, writing code with AI agents, running a multi-tenant service that holds sensitive customer data. It covers the delivery pipeline, AI agents, data and tenant isolation, identity, networks, hardening, detection, incidents, vulnerabilities and compliance, plus the secure-coding skills those build on.

## How to use it
1. **With an AI agent** (Claude Code, Codex, Gemini CLI, OpenCode and others): point the agent at [skills/defensive_security/SKILL.md](../../../../skills/defensive_security/SKILL.md) (the domain router) and [skills/README.md](../../../../skills/README.md), then ask for the task ("set up security gates in CI", "check my RLS policies"); the agent follows the router to the right skill and its paired wiki article.
2. **By hand:** each skill is a short checklist (rules, steps, decisions); each links to a wiki article that explains the why, with sources.
3. **Start here:** [secure_saas_baseline](../../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md), an ordered baseline (first day, before launch, first quarter) that links every other skill, and [choose_defensive_tools](../../../../skills/defensive_security/devsecops/choose_defensive_tools/SKILL.md) for picking established open-source tools across the domain.
4. **To learn the field:** [DevSecOps learning resources](../../../../wiki/defensive_security/devsecops/learning_resources.md) (courses, book and talks) and [blue-team learning resources](../../../../wiki/defensive_security/detection_and_monitoring/blue_team_learning_resources.md) (verified YouTube series, free labs, datasets and certifications).

In this copy, "the maintainer" means you: the agent asks you when a skill says to.

## What's inside

| Area | Skills | Articles |
|---|---|---|
| Pipeline and supply chain | [devsecops](../../../../skills/defensive_security/devsecops/README.md) | [devsecops](../../../../wiki/defensive_security/devsecops/README.md) |
| AI agents and LLM features | [ai_defense](../../../../skills/defensive_security/ai_defense/README.md) | [ai_defense](../../../../wiki/defensive_security/ai_defense/README.md) |
| Data and tenant isolation | [data_protection](../../../../skills/defensive_security/data_protection/README.md) | [data_protection](../../../../wiki/defensive_security/data_protection/README.md) |
| Accounts and access | [identity_and_access](../../../../skills/defensive_security/identity_and_access/README.md) | [identity_and_access](../../../../wiki/defensive_security/identity_and_access/README.md) |
| Networks and exposure | [network_defense](../../../../skills/defensive_security/network_defense/README.md) | [network_defense](../../../../wiki/defensive_security/network_defense/README.md) |
| Hosts, containers, cloud | [hardening](../../../../skills/defensive_security/hardening/README.md) | [hardening](../../../../wiki/defensive_security/hardening/README.md) |
| Logging and detection | [detection_and_monitoring](../../../../skills/defensive_security/detection_and_monitoring/README.md) | [detection_and_monitoring](../../../../wiki/defensive_security/detection_and_monitoring/README.md) |
| Incidents and forensics | [incident_response](../../../../skills/defensive_security/incident_response/README.md) | [incident_response](../../../../wiki/defensive_security/incident_response/README.md) |
| Vulnerabilities | [vulnerability_management](../../../../skills/defensive_security/vulnerability_management/README.md) | [vulnerability_management](../../../../wiki/defensive_security/vulnerability_management/README.md) |
| Threat intelligence | [threat_intelligence](../../../../skills/defensive_security/threat_intelligence/README.md) | [threat_intelligence](../../../../wiki/defensive_security/threat_intelligence/README.md) |
| Compliance | [governance_and_compliance](../../../../skills/defensive_security/governance_and_compliance/README.md) | [governance_and_compliance](../../../../wiki/defensive_security/governance_and_compliance/README.md) |
| Writing secure code | [secure_coding](../../../../skills/engineering/secure_coding/README.md) | [secure_coding](../../../../wiki/engineering/secure_coding/README.md) |

## Paths in this pack

`share.py --pack devsecops` exports these, the articles that explain each skill, and the indexes above them.

- `skills/defensive_security/`
- `wiki/defensive_security/`
- `skills/engineering/secure_coding/`
- `wiki/engineering/secure_coding/`
- `skills/engineering/ai/secure_llm_app/`
- `skills/engineering/ai/build_mcp_server/`
- `wiki/engineering/ai/tools_and_agents.md`
- `skills/engineering/backend/add_authentication/`
- `skills/engineering/backend/webhooks/`
- `skills/engineering/build_and_release/ci_pipeline/`
- `skills/engineering/data/design_schema/`
- `skills/engineering/infrastructure/expose_service_securely/`
- `skills/engineering/infrastructure/containerize_app/`
- `skills/engineering/infrastructure/add_observability/`
- `skills/engineering/infrastructure/backups/`
- `skills/engineering/infrastructure/run_incident/`
- `wiki/engineering/infrastructure/cloud_networking_and_identity.md`
