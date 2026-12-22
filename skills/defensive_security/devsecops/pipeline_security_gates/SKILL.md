---
name: pipeline_security_gates
description: >
  Add automatic security checks to pull requests and releases: secret scanning,
  static analysis, dependency vulnerability and review checks, image and
  filesystem scans, tuned so they block new problems without drowning the
  team. Use when wiring Gitleaks, Semgrep, OSV-Scanner, Trivy or GitHub's
  dependency review and code scanning into CI.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/devsecops/supply_chain_integrity.md
  - ../../../../wiki/defensive_security/devsecops/ci_cd_security.md
external:
  - path: ../../../engineering/build_and_release/ci_pipeline/SKILL.md
    by: author
    summary: The CI skeleton these gates are added to.
---

# Pipeline Security Gates

**Use this when:** a repository has CI and you want automatic security checks on every pull request and release. Scope: GitHub Actions; tools are examples, swap equivalents. Secrets are in step 1 because a leaked key cannot be undone by later gates.

## Rules
- Block on *new* findings in a pull request; scan the whole repository on a schedule.
- Every gate runs one command that also works locally and exits non-zero on failure.
- Pin the tools (version or SHA) like any dependency.
- Do not send source or findings to a third party unless chosen: check each tool's telemetry and login behavior.
- A bypass needs a written reason in the pull request; an ignore file needs a comment and an owner.
- Gates fail closed, except a down external database may warn once, not silently pass.

## Gates, in order
1. **Secrets.** Gitleaks `git` on the pull request range (default exit code 1 on a leak) or TruffleHog; plus GitHub push protection where available. Add a pre-commit hook so most leaks stop locally.
2. **Static analysis.** `semgrep scan --config p/default --error` (exit 1 only with `--error`; `semgrep ci` needs a login). Keep telemetry off with `--metrics=off` if code must not leave the runner. On GitHub with code scanning available, CodeQL is an alternative.
3. **Dependencies.** `osv-scanner scan -r .` against lockfiles, or the OSV PR workflow for new vulnerabilities only; GitHub dependency review where available.
4. **Containers and filesystem.** `trivy fs --severity HIGH,CRITICAL --exit-code 1 .` and `trivy image` on the built image.
5. **Workflows.** zizmor on `.github/workflows/`.
6. **Releases.** Attest and verify provenance ([harden_ci_cd](../harden_ci_cd/SKILL.md)).

## Steps
1. Run each tool locally once; record the baseline of existing findings. Triage: fix, accept with an expiry, or ignore with a reason.
2. Add one workflow job per gate with `permissions: contents: read` and `timeout-minutes`.
3. Make the gates required status checks on `main`.
4. Time the run; keep pull request checks under about five minutes (move slow scans to nightly).
5. Review ignore entries monthly; remove expired ones.
6. When a gate fires on a real leak, rotate first ([handle_secrets](../../../engineering/secure_coding/handle_secrets/SKILL.md)); rewriting history is secondary.

## Decisions
- If the gate has hundreds of old findings → baseline them (Gitleaks baseline file, OSV config), block only new.
- If a tool is paid or needs an account for the mode you need → use the free CLI mode, or pick another.
- If a tool's maintainers have stopped adding features (Gitleaks says it is feature complete, security patches only) → keep it, note the date, review alternatives yearly.
- If false positives exceed real hits → tune rules, not the exit code.
- If findings need prioritizing → [manage_vulnerabilities](../../vulnerability_management/manage_vulnerabilities/SKILL.md).
- If unsure → grill the maintainer.
