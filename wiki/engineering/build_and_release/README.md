---
sensitivity: public
---

# Build and Release

How builds and deployments work and what makes them trustworthy. The matching how-to skills are in [skills/engineering/build_and_release](../../../skills/engineering/build_and_release/README.md).

| Article | What it covers |
|---|---|
| [Build Automation](build_automation.md) | One-command builds: idempotence, check modes, failure handling, choosing the tool |
| [Continuous Integration](continuous_integration.md) | The practice, pipeline stages, one command local and in CI, keeping it healthy |
| [GitHub Actions](github_actions.md) | Workflow structure, a safe default, matrices, caching, token and injection traps |
| [Versioning and Changelogs](versioning_and_changelogs.md) | SemVer, Go and PEP 440 versions, CalVer, tags, Keep a Changelog |
| [Deployment Strategies](deployment_strategies.md) | Rolling, blue-green, canary, feature flags, rollback and roll forward |
| [Reproducible Builds and Artifacts](reproducible_builds_and_artifacts.md) | What breaks reproducibility, `-trimpath`, SOURCE_DATE_EPOCH, provenance |
| [Packaging and Distribution](packaging_and_distribution.md) | Registries, GitHub Releases, Homebrew, trusted publishing, signing |
