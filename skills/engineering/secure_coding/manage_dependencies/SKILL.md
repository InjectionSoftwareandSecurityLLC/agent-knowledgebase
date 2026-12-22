---
name: manage_dependencies
description: >
  Add, pin, update, audit and publish dependencies safely in Go, Python and
  npm projects, including lockfiles, hashes, vulnerability scans, SBOMs and
  signing. Use when adding or upgrading a package, setting up CI, or
  preparing a release.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/secure_coding/software_supply_chain.md
external: []
---

# Manage Dependencies

**Use this when:** a dependency is added, upgraded or audited, a CI pipeline is set up, or a release is built. Scope: Go, Python and npm projects.

## Rules
- Prefer the standard library for anything short. A new dependency needs a reason in the change description.
- Before adding: confirm the exact name exists (typosquats and AI-invented names are real), has a real repository and history, is maintained, and is not brand new.
- Lockfiles are committed and are the build's source of truth: `go.mod` + `go.sum`; a hashed requirements file; `package-lock.json`.
- CI installs from the lock and fails if it would change: Go builds as is; `pip install --require-hashes --only-binary :all: -r requirements.txt`; `npm ci --ignore-scripts`.
- Only `go get` / `go mod tidy` / a deliberate lock command changes dependencies, and the diff is reviewed.
- No `@latest` or unpinned tools in CI or scripts (`go run tool@vX.Y.Z`, pinned container tags or digests, pinned CI actions).
- Release builds run on a hosted CI platform, produce provenance (SLSA Build L2 or better where the platform supports it), and publish an SBOM (SPDX or CycloneDX) next to the artifact.
- Publishing: short-lived OIDC credentials (trusted publishing), not long-lived tokens. Sign artifacts keylessly with Sigstore `cosign`; consumers verify identity and issuer.
- Remove unused dependencies.

## Steps
1. Add: `go get example.com/mod@vX.Y.Z` then `go mod tidy`; or add to the Python requirements and regenerate hashes; or `npm install --save-exact --ignore-scripts pkg`. Commit manifest and lock together.
2. Verify: `go mod verify`; `go list -m all` to see what was pulled in.
3. Scan before release: `go run golang.org/x/vuln/cmd/govulncheck@latest ./...`; for Python and npm use the ecosystem's audit tool against OSV or the registry's advisories.
4. Update on a schedule: read the changelog and the diff of the lock, run the tests, then merge. Security fixes go in promptly; feature upgrades wait for the schedule.
5. Release: build in CI from a tagged commit, attach SBOM and provenance, sign, and record the verify command in the release notes.

## Decisions
- If a scanner reports a vulnerability → check whether the code reaches it (govulncheck does); fix reachable ones now, record the rest.
- If a package wants install scripts → keep scripts off; allow-list the single package that needs them, with a comment.
- If a lock changes unexpectedly in CI → stop and find out why; never auto-commit it.
- If a dependency is abandoned → plan a replacement; do not fork silently.
- If dependency scanning belongs in CI, or an AI agent proposed the package → also [pipeline_security_gates](../../../defensive_security/devsecops/pipeline_security_gates/SKILL.md) and [review_ai_generated_code](../../../defensive_security/devsecops/review_ai_generated_code/SKILL.md).
- If a scan finds vulnerabilities to prioritize → also [manage_vulnerabilities](../../../defensive_security/vulnerability_management/manage_vulnerabilities/SKILL.md).
- If unsure → grill the maintainer.
