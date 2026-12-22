---
name: ci_pipeline
description: >
  Set up or fix a continuous integration pipeline, usually GitHub Actions:
  one local command, minimal permissions, pinned actions, fast feedback. Use
  when adding CI to a repo, editing a workflow, or debugging a red build.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/build_and_release/continuous_integration.md
  - ../../../../wiki/engineering/build_and_release/github_actions.md
external: []
---

# CI Pipeline

**Use this when:** adding CI to a repository, changing `.github/workflows/*.yml`, or diagnosing a failing check. Scope: GitHub Actions; the checks themselves are universal. An existing project's pipeline and runner choices win.

## Rules
- **One command does the checks, locally and in CI** (`make check` or a script). The workflow calls it and holds no other logic.
- **Every push and pull request runs the checks.** A red main is fixed before new work.
- **`permissions: contents: read` at the top of every workflow;** raise it per job, only where needed.
- **`timeout-minutes` on every job,** and a `concurrency` group with `cancel-in-progress: true` for test workflows (never for deploys).
- **Pin third-party actions to a full commit SHA** with the tag in a trailing comment. Official `actions/*` at a major tag are acceptable if the maintainer prefers.
- **Untrusted text never goes straight into `run:`.** Pass `${{ github.event.* }}` values through `env:` and use `"$VAR"`.
- **Do not combine `pull_request_target` or `workflow_run` with checking out pull request code.**
- **Tests run before any release or deploy job,** and a release workflow includes the same checks as CI.
- **No long-lived cloud keys in secrets.** Use OIDC (`permissions: id-token: write`).
- **A cache is an optimisation only;** the build must pass on a miss. Use the setup action's built-in cache.
- **Do not retry a failing test to make it pass.** Fix it or quarantine it with an issue.

## Steps
1. Make the one command work locally. Go: `gofmt -l .` is empty, `go vet ./...`, `go test -race ./...`. Python: formatter or linter check, then `pytest -q`.
2. Create `.github/workflows/ci.yml` from this template, changing only the checks:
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
     check:
       runs-on: ubuntu-latest
       timeout-minutes: 15
       steps:
         - uses: actions/checkout@v7
         - uses: actions/setup-go@v7
           with:
             go-version-file: go.mod
         - run: make check
   ```
3. Check the action versions against each action's releases page before committing.
4. Add a matrix only for versions or platforms the project supports.
5. Open a pull request and confirm the check runs, fails on a deliberately broken change, and passes when fixed.
6. For a red build: read the first failing step's log, reproduce with `make check` locally, fix, push.

## Decisions
- If the build is slow → run independent jobs in parallel, cache dependencies, and move slow tests to a later job; do not drop tests.
- If a test fails only in CI → compare versions, environment variables, time zone and file paths with local before changing the test.
- If the workflow needs write access or secrets → put it in a separate job with its own `permissions`, gated to the main branch or a protected environment.
- If the repository has no tests → add at least build, vet and one test first; a pipeline that only compiles gives false confidence.
- If the pipeline needs security hardening or scanning gates → also [harden_ci_cd](../../../defensive_security/devsecops/harden_ci_cd/SKILL.md) and [pipeline_security_gates](../../../defensive_security/devsecops/pipeline_security_gates/SKILL.md).
- If unsure → grill the maintainer.
