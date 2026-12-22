---
name: harden_ci_cd
description: >
  Harden a GitHub Actions pipeline and its release path: token permissions,
  trigger safety, runners, OIDC instead of stored cloud keys, protected
  branches and environments, pinned or locked actions, signed build
  provenance, and AI agents in workflows. Use when setting up, auditing or
  changing CI/CD for a product that holds customer data.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/devsecops/ci_cd_security.md
  - ../../../../wiki/defensive_security/devsecops/supply_chain_integrity.md
external:
  - path: ../../../engineering/build_and_release/ci_pipeline/SKILL.md
    by: author
    summary: The baseline workflow rules this skill extends.
  - path: ../../../engineering/secure_coding/manage_dependencies/SKILL.md
    by: author
    summary: Lockfiles, hashes and dependency audits.
---

# Harden CI/CD

**Use this when:** adding or auditing `.github/workflows/*`, release or deploy automation, or a self-hosted runner. Scope: GitHub Actions; the principles carry to other CI. Start from [ci_pipeline](../../../engineering/build_and_release/ci_pipeline/SKILL.md); this skill adds what surrounds it.

## Rules
- Default `GITHUB_TOKEN` to read-only; raise per job.
- Never run pull request code with secrets: no `pull_request_target` or `workflow_run` plus a checkout of the PR.
- Production credentials live in an environment with a required reviewer and branch limits.
- No stored cloud keys: use OIDC with a trust policy scoped to repository and branch or environment.
- `main` is protected; `CODEOWNERS` covers `.github/workflows/`; workflows cannot approve pull requests.
- Third-party actions: use a workflow lockfile (`gh actions-lock`), else a full commit SHA. Update through Dependabot with a cooldown.
- Self-hosted runners: private repositories only, fresh per job, own network segment, no standing credentials.
- Deploy only artifacts whose provenance you verify (see step 6).
- An AI agent in a workflow gets a read-only token, no secrets, and no input from outsiders without human approval.

## Steps
1. In repository settings: default workflow permissions read-only; disallow Actions creating or approving pull requests; require pull requests and status checks on `main`.
2. Add `.github/CODEOWNERS` with `/.github/workflows/ @owner`.
3. Audit each workflow: top-level `permissions`, triggers, `${{ }}` in `run:`, secrets used, third-party `uses:`.
4. Move production deploys to a `production` environment with a reviewer; replace cloud keys with OIDC and `id-token: write` on that job only.
5. Lock or pin actions; add `github-actions` to `.github/dependabot.yml` with `cooldown`.
6. Release: attest build provenance (`actions/attest`) and make the deploy job run `gh attestation verify` against your repository. On a plan without attestations for private repositories, sign with cosign and verify the workflow identity.
7. Run a workflow linter (zizmor) and OpenSSF Scorecard; fix critical and high items.
8. Re-run this checklist when a workflow, runner or deploy target changes.

## Decisions
- If the repository is public and takes outside pull requests → treat every workflow trigger as hostile; no self-hosted runner.
- If a provider lacks OIDC → environment secret with reviewer, narrow scope, rotation date.
- If attestations are unavailable on the plan → cosign with identity verification, or accept and record.
- If an action is unmaintained or unknown → replace it with a `run:` script or vendor it after review.
- If a token or workflow may have been abused → rotate secrets first ([handle_secrets](../../../engineering/secure_coding/handle_secrets/SKILL.md)), then [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).
- If unsure → grill the maintainer.
