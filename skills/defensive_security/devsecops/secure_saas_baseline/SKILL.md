---
name: secure_saas_baseline
description: >
  An ordered, prioritized security baseline for a solo or small team shipping
  a multi-tenant SaaS with AI agents, in three tiers (first day, before
  launch, first quarter), each step linking to the skill that does it. Use
  when starting or auditing the security of a small product and not sure
  what to do first.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/devsecops/devsecops_overview.md
external:
  - path: ../../../engineering/secure_coding/threat_model/SKILL.md
    by: author
    summary: Run a short threat model on a feature or service at design time.
  - path: ../../../engineering/secure_coding/handle_secrets/SKILL.md
    by: author
    summary: Load, store, rotate secrets and respond to a leak.
  - path: ../../../engineering/secure_coding/manage_dependencies/SKILL.md
    by: author
    summary: Lockfiles, hashes, audits and SBOMs for dependencies.
  - path: ../../../engineering/secure_coding/secure_code_review/SKILL.md
    by: author
    summary: Review code for injection, access-control and other defects.
  - path: ../../../engineering/secure_coding/web_app_hardening/SKILL.md
    by: author
    summary: Harden a web app or HTTP API.
  - path: ../../../engineering/build_and_release/ci_pipeline/SKILL.md
    by: author
    summary: Set up a GitHub Actions pipeline with minimal permissions.
---

# Secure SaaS Baseline

**Use this when:** starting, launching or auditing a small multi-tenant SaaS (agents acting on email or webhooks, Postgres or Supabase, a VPS plus home hardware on a mesh VPN, Docker, GitHub Actions). Scope: a solo or small team; enterprise programs are out of scope.

## Rules
- Work the tiers in order. Finish a tier's steps or record a written decision to skip, with a date.
- Prevent first, then detect, then prove. Settings before tools.
- Each step is done when its linked skill's checks pass, not when a tool is installed.
- Keep a one-page checklist in the repository (`docs/security.md`) with step, status, date.

## Tier 1: first day
1. Secure the accounts that can change everything: owner of the repository, cloud, registrar, email. Phishing-resistant sign-in. [secure_admin_accounts](../../identity_and_access/secure_admin_accounts/SKILL.md)
2. Get secrets out of code and history; turn on secret scanning and push protection. [handle_secrets](../../../engineering/secure_coding/handle_secrets/SKILL.md)
3. Protect `main` (pull request, required checks), and add `CODEOWNERS` for `.github/workflows/`. [harden_ci_cd](../harden_ci_cd/SKILL.md)
4. Set minimal workflow permissions and pin actions. [ci_pipeline](../../../engineering/build_and_release/ci_pipeline/SKILL.md), then [harden_ci_cd](../harden_ci_cd/SKILL.md)
5. Lock dependencies; commit lockfiles. [manage_dependencies](../../../engineering/secure_coding/manage_dependencies/SKILL.md)
6. Baseline the cloud account: no root use, MFA, billing and audit logs on. [secure_cloud_account](../../hardening/secure_cloud_account/SKILL.md)
7. List what is exposed to the internet and close the rest. [audit_exposure](../../network_defense/audit_exposure/SKILL.md)

## Tier 2: before launch
1. Threat model the product: tenants, agents, inbound email and webhooks. [threat_model](../../../engineering/secure_coding/threat_model/SKILL.md)
2. Enforce tenant isolation in the database and the API. [isolate_tenants](../../data_protection/isolate_tenants/SKILL.md)
3. Classify and minimize sensitive data; encrypt it; set retention. [protect_sensitive_data](../../data_protection/protect_sensitive_data/SKILL.md)
4. Give each agent the least permissions; treat inbound text as untrusted. [design_agent_permissions](../../ai_defense/design_agent_permissions/SKILL.md), [secure_inbound_agents](../../ai_defense/secure_inbound_agents/SKILL.md)
5. Replace stored cloud keys with short-lived credentials (OIDC). [least_privilege_cloud_iam](../../identity_and_access/least_privilege_cloud_iam/SKILL.md)
6. Add pipeline gates: secrets, SAST, dependencies, images. [pipeline_security_gates](../pipeline_security_gates/SKILL.md)
7. Harden hosts, containers and team laptops. [harden_linux_host](../../hardening/harden_linux_host/SKILL.md), [harden_containers](../../hardening/harden_containers/SKILL.md), [harden_endpoints](../../hardening/harden_endpoints/SKILL.md)
8. Reach admin surfaces only through the mesh VPN, protect the public web edge and lock down email domain spoofing. [zero_trust_access](../../identity_and_access/zero_trust_access/SKILL.md), [segment_network](../../network_defense/segment_network/SKILL.md), [protect_web_edge](../../network_defense/protect_web_edge/SKILL.md), [protect_email_domain](../../network_defense/protect_email_domain/SKILL.md)
9. Turn on security logging and immutable, restore-tested backups. [security_logging](../../detection_and_monitoring/security_logging/SKILL.md), [back_up_and_restore](../../data_protection/back_up_and_restore/SKILL.md)
10. Review AI-written code and new dependencies. [review_ai_generated_code](../review_ai_generated_code/SKILL.md), [secure_code_review](../../../engineering/secure_coding/secure_code_review/SKILL.md), [web_app_hardening](../../../engineering/secure_coding/web_app_hardening/SKILL.md)
11. Write down who does what in an incident. [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md)

## Tier 3: first quarter
1. Centralize logs, alerts and canaries; pick tools intentionally. [build_detection_stack](../../detection_and_monitoring/build_detection_stack/SKILL.md), [write_detections](../../detection_and_monitoring/write_detections/SKILL.md), [deploy_canaries](../../detection_and_monitoring/deploy_canaries/SKILL.md), [choose_defensive_tools](../choose_defensive_tools/SKILL.md)
2. Monitor what agents do. [monitor_agent_actions](../../ai_defense/monitor_agent_actions/SKILL.md)
3. Sign or attest releases and verify before deploy. [harden_ci_cd](../harden_ci_cd/SKILL.md)
4. Run a vulnerability scanning, patching and disclosure routine. [manage_vulnerabilities](../../vulnerability_management/manage_vulnerabilities/SKILL.md), [scan_for_vulnerabilities](../../vulnerability_management/scan_for_vulnerabilities/SKILL.md), [patch_systems](../../vulnerability_management/patch_systems/SKILL.md), [run_disclosure_program](../../vulnerability_management/run_disclosure_program/SKILL.md)
5. Know your breach-notice duties and rehearse one tabletop exercise. [notify_breach](../../incident_response/notify_breach/SKILL.md), [run_tabletop_exercise](../../incident_response/run_tabletop_exercise/SKILL.md)
6. Vendors, DPAs, questionnaires, minimum policies. [manage_vendors_and_dpas](../../governance_and_compliance/manage_vendors_and_dpas/SKILL.md), [answer_security_questionnaires](../../governance_and_compliance/answer_security_questionnaires/SKILL.md), [write_security_policies](../../governance_and_compliance/write_security_policies/SKILL.md)
7. When customers ask: SOC 2 readiness, then an outside test. [prepare_soc2](../../governance_and_compliance/prepare_soc2/SKILL.md), [commission_pentest](../../vulnerability_management/commission_pentest/SKILL.md)

## Decisions
- If a step does not apply (no self-hosted models, no home runner) → mark "n/a" with the reason.
- If a launch date forces a skip in Tier 2 → record the risk, owner and a date to close it.
- If self-hosted models or MCP servers are in use → add [secure_self_hosted_models](../../ai_defense/secure_self_hosted_models/SKILL.md) and [harden_mcp_servers](../../ai_defense/harden_mcp_servers/SKILL.md) to Tier 2.
- If an incident is under way → stop; use [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).
- If unsure → grill the maintainer.
