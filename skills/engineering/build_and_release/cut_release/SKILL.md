---
name: cut_release
description: >
  Cut a versioned release: choose the version, update the changelog, tag,
  build artifacts once in CI, publish checksums and provenance, and verify.
  Use when tagging or publishing any release of a library, tool or service.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/build_and_release/versioning_and_changelogs.md
  - ../../../../wiki/engineering/build_and_release/reproducible_builds_and_artifacts.md
  - ../../../../wiki/engineering/build_and_release/packaging_and_distribution.md
external: []
---

# Cut a Release

**Use this when:** publishing a new version of a project. Scope: universal, with Go and Python specifics; a project's own release process wins.

## Rules
- **Publishing needs the maintainer's explicit go-ahead.** Pushing a tag is a push; ask each time.
- **Release from a clean, up-to-date main** with CI green on that exact commit.
- **A published version never changes.** Never move or delete a pushed tag; fix with a new version.
- **Version by SemVer:** breaking change to the public API → major; backward-compatible feature, or any deprecation → minor; fix only → patch. Doubt means treat as breaking.
- **Tags are annotated and named `vX.Y.Z`.** Go modules require the `v`. Go major 2 and above also needs `/v2` in the module path.
- **Python versions follow PEP 440:** `1.0.0rc1`, not `1.0.0-rc.1`.
- **Build the artifacts once, in CI, from the tag.** Do not upload binaries built on a laptop.
- **Every release has a changelog entry** with a date (`YYYY-MM-DD`), listing deprecations, removals and breaking changes.
- **Ship checksums and, where available, an attestation** with the artifacts.
- **Use `CGO_ENABLED=0 go build -trimpath`** for Go release binaries unless cgo is required.

## Steps
1. Confirm state: `git switch main`, `git pull --ff-only`, `git status` is clean, CI is green.
2. Decide the version from the changes since the last tag: `git log --oneline $(git describe --tags --abbrev=0)..HEAD`.
3. Update `CHANGELOG.md`: rename `[Unreleased]` to `[X.Y.Z] - <date>` and add a fresh empty `[Unreleased]` above it. Update any version string kept in a file.
4. Run the full checks and tests locally.
5. Commit: `git commit -am "Release vX.Y.Z"`.
6. Tag: `git tag -a vX.Y.Z -m "Release X.Y.Z"`.
7. Ask the maintainer, then publish the commit and the tag (`git push origin main vX.Y.Z`).
8. Watch the tag-triggered workflow: it tests, builds, writes `SHA256SUMS`, attests, and creates the release.
9. Verify as a user would: download one artifact, run `sha256sum -c SHA256SUMS`, and `gh attestation verify <file> --repo <owner/repo>`.
10. For a library, check it resolves: Go `go list -m <module>@vX.Y.Z`; Python `pip install <name>==X.Y.Z` in a fresh venv.

## Decisions
- If the release workflow fails after the tag is pushed → fix forward with a new patch version unless nothing was published; do not move the tag.
- If a published version is bad → release a fixed version and say so in the changelog; mark the bad one deprecated where the registry supports it.
- If the project has no release workflow → add one from the packaging page's template before releasing by hand.
- If the version is 0.y.z → anything may change; still write the changelog.
- If unsure whether a change is breaking → treat it as breaking, or grill the maintainer.
