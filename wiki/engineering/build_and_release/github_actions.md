---
title: GitHub Actions
summary: "How GitHub Actions workflows are structured, a safe default CI workflow, caching, matrices and concurrency, and the security traps: token permissions, pinned actions and script injection."
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/ci_pipeline/SKILL.md
external: []
last_verified: 2026-12-11
---

# GitHub Actions

> **In short:** A workflow is a YAML file in `.github/workflows/` that runs jobs when an event happens. Give each workflow the least token permission it needs, pin third-party actions to a commit, and never paste untrusted text such as a pull request title straight into a shell command.

GitHub Actions is the automation service built into GitHub. It runs the pipeline described in [Continuous Integration](continuous_integration.md), and it can also run releases, scheduled jobs and repository chores. The syntax below is checked against GitHub's current documentation; the details change, so when something fails, the workflow syntax reference is the authority.[^syntax]

## The pieces

| Term | Meaning |
|---|---|
| Workflow | One YAML file, started by one or more events |
| Event | What starts it: `push`, `pull_request`, `workflow_dispatch` (manual), `schedule`, `workflow_call` (reuse), and many more[^events] |
| Job | A set of steps that runs on one runner; jobs run in parallel unless one `needs` another |
| Step | A shell command (`run`) or a packaged action (`uses`) |
| Runner | The machine, chosen with `runs-on` |
| Action | A reusable unit from a repository, referenced as `owner/repo@ref` |

Jobs do not share a file system. To pass files between jobs, upload an artifact in one and download it in another. To pass small values, use job outputs.

## A safe default workflow

This workflow tests a Go module on every pull request and every push to the main branch. It sets the minimum token permission, cancels superseded runs, and bounds how long the job may run.

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-go@v7
        with:
          go-version-file: go.mod
      - run: test -z "$(gofmt -l .)"
      - run: go vet ./...
      - run: go test -race -count=1 ./...
```

What each part does:

- `permissions: contents: read` limits the automatic `GITHUB_TOKEN`. Once any permission is specified, all the others are set to none, so the line also removes access you did not ask for.[^syntax]
- `concurrency` with `cancel-in-progress: true` means at most one run per group at a time, and a new push cancels the one in flight.[^syntax] Do not use it for deployments that must complete.
- `actions/setup-go` can read the Go version from `go.mod`, and caches Go modules by default, keyed on a hash of `go.mod` unless you point `cache-dependency-path` at `go.sum`.[^setupgo]
- `actions/checkout` fetches a single commit by default; set `fetch-depth: 0` when you need history, for example to compute a version from tags.[^checkout]

The action versions shown (`checkout@v7`, `setup-go@v7`) are the current major versions in those repositories' own READMEs at the date of this page.[^checkout][^setupgo] Check the action's releases before copying.

## Matrices

A *matrix strategy* creates several job runs from one definition by combining variables.[^syntax]

```yaml
jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, macos-latest]
        go: ["1.26", "1.27"]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-go@v7
        with:
          go-version: ${{ matrix.go }}
      - run: go test ./...
```

`fail-fast: false` lets the other combinations finish when one fails, which shows whether the failure is general or specific to one cell. Use a matrix to test the versions and platforms you support, not every possible combination, since each cell costs time.

## Caching

Setup actions for Go, Python and Node cache dependencies for you. The underlying `actions/cache` finds an exact match on the key first, then falls back to partial matches on `restore-keys` in order.[^cache] Entries not accessed for over seven days are removed, and the default limit is 10 GB per repository.[^cache] A cache is an optimisation only. A build must still succeed, and be correct, on a cache miss.

## Secrets and credentials

- Store secrets in the repository or environment settings and read them with `${{ secrets.NAME }}`. A job cannot read an environment's secrets until a required reviewer approves, if you set one.[^secure]
- Except for `GITHUB_TOKEN`, secrets are not passed to the runner when a workflow is triggered from a fork, and the token is read-only in pull requests from forks.[^events]
- Prefer OpenID Connect to long-lived cloud keys. With OIDC the workflow requests a short-lived token from the cloud provider, so you do not store cloud credentials as GitHub secrets.[^oidc] The job needs `permissions: id-token: write` for this.[^attest]

## Security traps

**Over-broad token.** Set `permissions` at the top of every workflow, and raise it per job only where required. GitHub's hardening guide asks that the `GITHUB_TOKEN` be granted the minimum permissions needed.[^secure]

**Unpinned actions.** A tag such as `@v7` can be moved by the action's owner or by someone who takes over the repository. Pinning to a full-length commit SHA means an attacker would need a SHA-1 collision to substitute code, and GitHub recommends it; it also says to verify that the SHA comes from the action's own repository and not from a fork.[^secure] Write the SHA with the tag as a trailing comment (`uses: owner/repo@<40-hex-sha> # v7.0.1`) and let a dependency bot update both.

**Script injection.** The `${{ }}` expression is substituted into the script text before the shell runs. If the value is attacker-controlled, such as a pull request title, it can inject commands. GitHub's guide gives the fix: pass the value through an intermediate environment variable, so the shell sees data, not code.[^secure]

```yaml
# unsafe: the title becomes part of the script text
- run: echo "Title is ${{ github.event.pull_request.title }}"

# safe: the title arrives as an environment variable
- env:
    TITLE: ${{ github.event.pull_request.title }}
  run: echo "Title is $TITLE"
```

**Privileged triggers.** The `pull_request_target` and `workflow_run` triggers run with access to secrets and share the main branch's cache. GitHub's guidance is to avoid combining them with a checkout of untrusted pull request code.[^secure]

**Third-party actions.** An action runs with your job's token and sees your secrets. Prefer actions from organisations you trust, read what they do, and pin them. See [Software Supply Chain](../secure_coding/software_supply_chain.md).

## Releases and artifacts

Workflows can build release artifacts, upload them with `actions/upload-artifact`, and publish them from a tag push. Signing and provenance for those artifacts, and publishing to registries, are in [Packaging and Distribution](packaging_and_distribution.md); the process of cutting a release is in the skill [cut_release](../../../skills/engineering/build_and_release/cut_release/SKILL.md).

## Traps

- **Running a deploy on pull requests.** Gate deploy jobs with `if: github.ref == 'refs/heads/main'` or a protected environment.
- **Workflow logic only the service can run.** Put real logic in scripts you can run locally; keep the YAML thin.
- **Floating runner labels.** `-latest` labels are a moving target by name; if a job must not change under you, name a specific runner image, and accept that you will update it.
- **No timeouts.** Set `timeout-minutes` on jobs.
- **Copying a snippet from the web.** Check the actions it uses and their permissions before running it on your repository.

**Defending it in operation:** [CI/CD Pipeline Security](../../defensive_security/devsecops/ci_cd_security.md) (Defensive Security).

## References

[^syntax]: GitHub, *Workflow syntax for GitHub Actions*, GitHub Docs. https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax (accessed 2026-12-11).
[^events]: GitHub, *Events that trigger workflows*, GitHub Docs. https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows (accessed 2026-12-11).
[^setupgo]: GitHub, *actions/setup-go*, README. https://github.com/actions/setup-go (accessed 2026-12-11).
[^checkout]: GitHub, *actions/checkout*, README. https://github.com/actions/checkout (accessed 2026-12-11).
[^cache]: GitHub, *Dependency caching reference*, GitHub Docs. https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching (accessed 2026-12-11).
[^secure]: GitHub, *Secure use reference*, GitHub Docs. https://docs.github.com/en/actions/reference/security/secure-use (accessed 2026-12-11).
[^oidc]: GitHub, *OpenID Connect*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/openid-connect (accessed 2026-12-11).
[^attest]: GitHub, *actions/attest*, README. https://github.com/actions/attest (accessed 2026-12-11).
