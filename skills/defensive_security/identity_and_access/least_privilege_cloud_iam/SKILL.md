---
name: least_privilege_cloud_iam
description: >
  Replace long-lived cloud keys with short-lived credentials for CI and
  servers (GitHub Actions OIDC to AWS or Google Cloud), write trust policies
  that admit only your jobs, and trim cloud permissions. Use when a pipeline
  or server holds a cloud access key, or when reviewing IAM.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/identity_and_access/workload_identity.md
external:
  - path: ../../../engineering/secure_coding/handle_secrets/SKILL.md
    by: author
    summary: >
      Storing, rotating and revoking the secrets that cannot be replaced by
      federation.
---

# Least-Privilege Cloud IAM

**Use this when:** a CI job, server or script authenticates to AWS or Google Cloud with a stored key, or a role or policy is broader than its task. Scope: AWS and GCP with GitHub Actions; other clouds and CI systems follow the same trust/permissions split.

## Rules
- No static cloud keys in CI secrets. Use OIDC federation; short-lived credentials only.
- Trust policy: exact issuer, audience and subject; your organization and repository (prefer immutable ids); an environment or branch. No `repo:org/*`, no audience-only rule.
- Permissions policy separate from trust: one role per purpose and environment; production and non-production never share a role.
- `id-token: write` only on the job that deploys; default workflow permissions empty.
- Protect the GitHub environment named in the subject (required reviewers, branch and tag restrictions); review changes to deploy workflow files.
- Untrusted pull request code never runs in a job that can reach production credentials.
- Deploy roles cannot edit IAM, trust policies or organization settings.
- Humans use SSO with temporary credentials and phishing-resistant MFA; no IAM users where avoidable; root unused.
- Shortest credential lifetime that works; never print tokens or place them in artifacts or caches.
- After migration, delete the old keys and secrets.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Least-privilege policy generation & validation | AWS IAM Access Analyzer | `iamlive` to generate policies locally from observed AWS/SDK calls | Access Analyzer validation/generation & external checks free; unused-access analysis paid per role/user; `iamlive` MIT local |
| IAM policy risk auditing | Cloudsplaining | Parliament (individual IAM JSON linter); Checkov or Trivy for IaC IAM checks | BSD-3-Clause (Cloudsplaining/Parliament), Apache-2.0 (Checkov/Trivy); free, runs locally |
| CI workload federation | GitHub Actions OIDC (`aws-actions/configure-aws-credentials` / GCP WIF) | AWS IAM Roles Anywhere (X.509) for non-cloud servers | Built into GitHub/AWS/GCP; no extra cost; pin action commits by full SHA |

## Steps
1. Inventory keys: repository and organization secrets, servers, laptops, `.env` files. Note last-used.
2. Create the cloud identity provider for GitHub (AWS: provider URL `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`; GCP: pool and provider with an attribute condition on your organization).
3. Create one role per environment with the trust condition from the paired article; attach a minimal permissions policy.
4. Change the workflow: job-level `id-token: write`, `environment:`, credentials action pinned to a reviewed commit SHA.
5. Test the allowed job passes and that a fork, a feature branch and another repository fail to assume the role.
6. Delete the old key and secret; confirm nothing else used it.
7. Tighten with last-accessed data and Access Analyzer-style policy generation; remove unused roles and users on a schedule.
8. Enable audit logging for token exchange and role use; alert on unexpected identities and on trust-policy changes.

## Decisions
- If the platform has no federation (VPS, home hardware) → a narrowly scoped key per host, rotated and monitored ([handle_secrets](../../../engineering/secure_coding/handle_secrets/SKILL.md)).
- If a job needs several clouds → separate trust per cloud; one identity does not span them.
- If a compromised job is suspected → stop credential issuance and restrict issued sessions; removing the trust does not end existing sessions.
- If an AWS action has no resource-level control → add conditions or accept with a note and a review date.
- If unsure → grill the maintainer.
