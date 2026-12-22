---
name: defensive_security
description: >
  Defensive security and DevSecOps skills, done the maintainer's way:
  CI/CD and supply-chain security, tool selection, host/endpoint/container/K8s/cloud
  hardening, identity, Active Directory and zero-trust, network segmentation,
  WAF/DNS/email protection, data protection and backups, SIEM/logging/hunting,
  incident response/DFIR, vulnerability scanning/patching/SBOMs, threat intel,
  AI defense, and governance/compliance. Use for blue team, DevSecOps, DFIR,
  compliance, or securing a product you run.
sensitivity: public
---

# Defensive Security

Router for the `defensive_security` domain. Follow **one** link that matches the task and stop there. Don't read other entries.

**Building or running a small product and not sure where to start?** Open [secure_saas_baseline](devsecops/secure_saas_baseline/SKILL.md): an ordered baseline that links every other skill here. **Choosing tools across the domain?** Open [choose_defensive_tools](devsecops/choose_defensive_tools/SKILL.md).

## Subdomains

Defending what you build and run, across **process, people and technology**.

| Subdomain | Use when |
|---|---|
| [devsecops](devsecops/README.md) | Security in the delivery pipeline and across the stack: small-SaaS baseline, domain-wide defensive tool selection, CI/CD hardening, security scanning gates, supply-chain integrity, reviewing AI-written code (process + technology) |
| [ai_defense](ai_defense/README.md) | Defending LLM features and agents you run, and using AI safely in SecOps: permission design, agents triggered by email or webhooks, MCP servers, self-hosted model servers, monitoring agent actions, SecOps AI guardrails (technology) |
| [data_protection](data_protection/README.md) | Keeping data safe, separated and recoverable: tenant isolation and Postgres/Supabase row-level security, classifying, minimizing, encrypting and deleting sensitive data, ransomware-resilient backups and restore testing (technology) |
| [identity_and_access](identity_and_access/README.md) | Who and what can get in: admin and founder accounts, phishing-resistant MFA, least-privilege cloud and CI identities, zero-trust admin access, Active Directory and Entra ID auditing (people + technology) |
| [network_defense](network_defense/README.md) | Segmenting networks, finding what you expose to the internet, hardening the web edge/WAF, protective DNS and egress filtering, and email domain protection (SPF/DKIM/DMARC/MTA-STS) (technology) |
| [hardening](hardening/README.md) | Baselines and configuration auditing for Linux hosts, employee endpoints, containers, Kubernetes clusters and cloud accounts (technology) |
| [detection_and_monitoring](detection_and_monitoring/README.md) | Security logging, SIEM/log stacks, endpoint telemetry/EDR, network security monitoring, detection rules, threat hunting, detection validation, and canaries/honeytokens (technology) |
| [incident_response](incident_response/README.md) | Handling a security incident and DFIR: response lifecycle, host/account triage, forensic evidence collection, memory analysis, timelines, phishing analysis, defensive file triage, tabletop exercises, breach notification (process + technology) |
| [vulnerability_management](vulnerability_management/README.md) | Finding, ranking, tracking and fixing vulnerabilities: scanners by target, patching systems, SBOMs and VEX, KEV/zero-day emergency response, disclosure policy, commissioning a penetration test (process + technology) |
| [threat_intelligence](threat_intelligence/README.md) | Using free threat feeds tied to your stack, TLP 2.0 handling, and monitoring lookalike domains or unauthorized certificates (process + technology) |
| [governance_and_compliance](governance_and_compliance/README.md) | SOC 2 readiness, security questionnaires, vendors and DPAs, a minimum policy set and a risk register (process) |

## Boundaries
- **Writing code that resists attack** (input handling, crypto, secrets in code, dependencies) is in [engineering/secure_coding](../engineering/secure_coding/README.md). Skills here link to it rather than repeat it.
- **Attacking, testing and evading** is in [security](../offensive_security/SKILL.md). Skills here keep only what a defender needs (what to detect, what to fix).

## If nothing fits
Do the task with your own knowledge, ask the maintainer if unsure, and consider proposing a new skill afterward ([write_skill](../../core/skills/write_skill/SKILL.md)).
