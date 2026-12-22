---
name: respond_to_account_compromise
description: >
  Respond to a compromised cloud, GitHub, email or SaaS admin account, or a
  leaked API key: revoke sessions and tokens, rotate credentials, review audit
  logs, and remove persistence. Use when an account or credential may be in
  an attacker's hands.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/incident_response_lifecycle.md
  - ../../../../wiki/defensive_security/incident_response/dfir_toolkit.md
external:
  - path: ../../../engineering/secure_coding/handle_secrets/SKILL.md
    by: author
    summary: Leaked-secret response for code and config.
---

# Respond to Account Compromise

**Use this when:** a human or service account for a cloud provider, GitHub, email, your auth provider or another SaaS may be controlled by someone else, or a key or token has leaked.
## Rules
- **Export audit logs first** (GitHub audit log keeps 180 days; CloudTrail Event history 90 days of management events), then change things.
- **Revoke, rotate, then hunt**: kill sessions and tokens, replace credentials, then look for persistence. Changing a password alone does not remove an attacker's keys or apps.
- **Rotate keys safely**: create the new key, deactivate (don't delete) the old, confirm the app works, then delete.
- **Work from a clean device** and an account that is not the suspect one.
- **Check every region** and every project, not just the ones you use.
- **Scope the damage by what the credential could do**, not by what you saw it do.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| AWS logs & IAM audit | `aws cloudtrail lookup-events`, `aws iam generate-credential-report` | CloudTrail Lake / Athena (if trail pre-configured) | Event History keeps 90 days of management events only; check every Region |
| GitHub audit & persistence | `gh api` (`user/keys`, `hooks`, `orgs/.../members`) | Org audit log web export / streaming | GitHub org audit log keeps 180 days; export before rotating |
| Microsoft 365 / Entra | Microsoft-Extractor-Suite (PowerShell) | Hawk (PowerShell) | GPL-2.0 / MIT; export promptly (Entra keeps 7d free, 30d P1/P2; Purview Standard 180d) |
| Google Workspace | GAM (`gam report ...`) | Admin console / Reports API | Apache-2.0; export Admin, Login, OAuth Token, and Drive activity early |

## Steps
1. Open the incident log; list the account, its roles, and where its credentials were stored.
2. Revoke: web and mobile sessions; personal access tokens; OAuth and GitHub App authorisations; cloud console sessions; role temporary credentials (revoke role sessions in IAM).
3. Rotate: password, MFA (re-enrol phishing-resistant factors), recovery email and phone, API keys, SSH keys, signing keys, CI secrets the account could read.
4. Review logs for the window of exposure: key and user creation, policy and role changes, new regions, GitHub org changes, pushes and workflow edits, secret reads.
5. Hunt persistence: new IAM users, roles, access keys; GitHub SSH keys, deploy keys, tokens, OAuth apps, webhooks, new owners or admins; email forwarding rules and delegates; new CI workflows or self-hosted runners; DNS and registrar changes.
6. Check what was reached: data stores, buckets, customer tenants; cost spikes in billing; code pushed or releases published.
7. If code or CI was touched: verify repository history and release artefacts, then rebuild and re-sign.
8. Record what was exposed and when; hand to [notify_breach](../notify_breach/SKILL.md) if personal data may be involved.

## Decisions
- If the root or owner account is gone → use the provider's account recovery and support; escalate to counsel and your insurer.
- If the attacker may have changed CI → treat built artefacts since the exposure as untrusted until rebuilt.
- If you cannot enumerate all persistence → assume it exists; recreate the account's trust from scratch where you can.
- If a leaked key was only exposed in a public repo → still check its provider's logs for use; revocation does not tell you whether it was used.
- If unsure → grill the maintainer.
