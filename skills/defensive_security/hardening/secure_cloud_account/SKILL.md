---
name: secure_cloud_account
description: >
  Set the account-level security baseline on AWS (with GCP, Azure and small
  VPS provider equivalents): root lockdown and MFA, organization audit
  logging, billing alerts, region restrictions, public-bucket blocking and
  scoped API tokens. Use for a new account, an inherited one, or a
  periodic review.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/hardening/cloud_account_baseline.md
external:
  - path: ../../../engineering/infrastructure/deploy_service/SKILL.md
    by: author
    summary: >
      How services are deployed to hosts or cloud. This skill secures the
      account that deployment runs in.
---

# Secure a Cloud Account

**Use this when:** creating or inheriting a cloud or VPS account, or reviewing one.
## Rules
- Root/owner login: unique password, MFA (hardware key if possible), no access keys, used only for root-only tasks, alerts on use.
- People use SSO or roles with temporary credentials, not long-lived keys.
- Audit logging on for the whole organization, delivered to a separate logging account.
- Budget and anomaly alerts, sent where you will read them.
- Deny regions you do not use.
- Block public storage at the account level; exceptions are recorded.
- VPS providers: 2FA on the console, scoped and expiring API tokens, read-only tokens for monitoring, a separate project per environment.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Cloud account posture audit | Prowler CLI | Steampipe + Powerpipe for SQL queries; AWS Security Hub CSPM if already paying; ScoutSuite (last release May 2024) as fallback | Apache-2.0 (Prowler); free CLI; Prowler Cloud paid ($99/mo or $79/mo annual); set `STEAMPIPE_TELEMETRY=none` |
| Org guardrails, logs & spend alerts | AWS Organizations SCPs + CloudTrail + Budgets/Cost Anomaly | GCP Organization Policies + Cloud Audit Logs; Azure Policy + Activity Log | Native cloud features; CloudTrail/Security Hub/Anomaly incur AWS usage fees |
| Small-VPS token hygiene | Provider scoped API tokens + 2FA | — | Built into DigitalOcean/Hetzner; keep tokens in a secret store |

## Steps
1. Root: set MFA (two devices), delete root access keys, store recovery details with two owners, add a root-use alert.
2. Create an admin identity (IAM Identity Center or role) for daily work ([least_privilege_cloud_iam](../../identity_and_access/least_privilege_cloud_iam/SKILL.md)).
3. Create an organization CloudTrail (multi-Region) to a log bucket in a separate account; GCP: confirm Data Access logs where needed; Azure: send activity log to storage.
4. Create an AWS Budget and Cost Anomaly Detection monitor.
5. Attach a region-deny SCP in a test OU first, then widen.
6. Turn on S3 Block Public Access at the account level (GCP: public access prevention).
7. Compare against the CIS Foundations Benchmark for your provider; log exceptions.
8. VPS: enable console 2FA; create tokens with the least scope and an expiry; keep backups where the deploy token cannot delete them.
9. Schedule a quarterly review.

## Decisions
- If you have one account → still do steps 1 to 4; add Organizations when you add a second.
- If a key is found in code → rotate it now, then review CloudTrail for its use ([respond_to_account_compromise](../../incident_response/respond_to_account_compromise/SKILL.md)).
- If a region restriction breaks a service → add that service to the exemption list; do not remove the guardrail.
- If unsure → grill the maintainer.
