---
title: Continuous Integration
summary: "What continuous integration is as a practice rather than a tool, what a good pipeline checks and in what order, and the habits that keep a build fast, trusted and fixed when it breaks."
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/ci_pipeline/SKILL.md
external: []
last_verified: 2026-12-11
---

# Continuous Integration

> **In short:** Continuous integration is the habit of merging everyone's work into one shared mainline at least daily, with an automated build and tests that run on every change. The server that runs them is a helper; the practice is the frequent merging and the rule that a broken build is fixed first.

People say "we have CI" when they have a build server. Martin Fowler's revised article makes the distinction sharply: using a CI service is a useful aid, but we should not confuse a tool for the practice. A build on a feature branch is, in his words, useful but only semi-integration.[^fowler]

## The practice

Fowler lists the practices of continuous integration in order: keep everything in a version-controlled mainline; automate the build; make the build self-testing; everyone pushes commits to the mainline every day; every push to the mainline triggers a build; fix broken builds immediately; keep the build fast; hide work-in-progress; test in a clone of the production environment; make what is happening visible; and automate deployment.[^fowler]

DORA's capability page agrees on the core. Developers integrate into trunk on a regular basis, and the research it cites shows teams perform better when they merge to trunk at least daily. Automated tests run before and after the merge, and if they fail, the team stops and fixes the problem immediately.[^dora] Each commit should trigger a build and a series of automated tests that give feedback in a few minutes.[^dora] DORA also says the packages the CI build creates should be authoritative and used by all downstream processes, and that builds should be numbered and repeatable.[^dora]

Three of those ideas carry most of the value:

1. **Integrate often.** The longer two lines of work stay apart, the worse the eventual merge. Fowler distinguishes textual conflicts, which version control finds, from semantic conflicts, where two changes each work alone but not together; only running the combined code finds those.[^fowler]
2. **The build tells the truth.** If tests fail at random, people stop reading red builds. See flaky tests in [What Tests Are For](../practices/what_tests_are_for.md).
3. **A red build is the team's problem.** Fixing it comes before new work.

## What a pipeline checks

A pipeline is the sequence of automated steps a change goes through. Order the steps by cost and by how likely they are to fail, so the fastest feedback arrives first.

| Stage | Examples | Notes |
|---|---|---|
| Fast checks | Formatting, linting, type checking, compile | Seconds; fail the run early |
| Unit tests | The fast layer from the test pyramid | Minutes at most |
| Integration tests | Real database or file system, in a container | Slower; may run in parallel |
| Security and licence checks | Dependency vulnerability scan, secrets scan, licence check | See [Software Supply Chain](../secure_coding/software_supply_chain.md) and [Open Source Licenses](../practices/open_source_licenses.md) |
| Package | Build the release artifact once | See [Reproducible Builds and Artifacts](reproducible_builds_and_artifacts.md) |
| Deploy to a test environment | Smoke tests against the running system | Mirrors production as far as practical |

Build the artifact once and promote the same artifact through environments, rather than rebuilding for each. Otherwise the thing you tested is not the thing you ship.

## One command, same locally and in CI

A pipeline step should run a command a developer can also run locally. If CI and a laptop run different commands, "works on my machine" returns in a new form. Put the sequence in a script or a Makefile target and make the CI job call it; see [Build Automation](build_automation.md). A minimal version for a Go module:

<!-- check: run -->
```sh
set -eu
cd "$(mktemp -d)"
printf 'module example.com/demo\n\ngo 1.27\n' > go.mod
printf 'package demo\n\nfunc Add(a, b int) int { return a + b }\n' > demo.go
printf 'package demo\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) {\n\tif Add(1, 2) != 3 {\n\t\tt.Fatal("bad sum")\n\t}\n}\n' > demo_test.go

# the same commands a developer runs locally; any failure stops the script
test -z "$(gofmt -l .)" || { echo "gofmt: files need formatting"; exit 1; }
go vet ./...
go test -count=1 ./... > /dev/null
echo "all checks passed"
```

<!-- check: output -->
```text
all checks passed
```

`set -eu` makes the shell stop at the first failing command and on an unset variable. The CI service then only has to run the script, and the details of the service stay out of your build logic. For a worked service configuration see [GitHub Actions](github_actions.md).

## Keeping it healthy

- **Keep it fast.** A slow pipeline is run less, and people merge less often. Cache dependencies, run independent jobs in parallel, and move slow tests to a later stage. Measure the pipeline's duration like any other performance problem; see [Performance Engineering](../practices/performance_engineering.md).
- **Keep it deterministic.** Pin tool and dependency versions, and avoid depending on external services that change under you. Pinning is covered in [Reproducible Builds and Artifacts](reproducible_builds_and_artifacts.md).
- **Quarantine, then fix, flaky tests.** Retrying until green hides the problem.
- **Protect the mainline.** Require the checks to pass before merging, using the branch protection of your host.
- **Treat the pipeline as code.** It lives in the repository, is reviewed like other code, and has its own small tests where practical.
- **Secrets stay out of logs and untrusted builds.** Pull requests from forks should not get your secrets.

## Perspectives

**CI and feature branches.** Fowler argues that continuous integration and feature branching are in general mutually exclusive, since integrating only at the end of a branch is not integrating continuously.[^fowler] Many teams use short-lived branches and pull requests with a CI service anyway; the trunk-based development site describes short-lived branches for review and build checking as compatible with its approach.[^tbd] The disagreement is about how long a branch may live, and the safe reading of both is: the shorter the better.

**CI versus continuous delivery.** Continuous delivery adds an always-releasable mainline and automated deployment to CI; whether to deploy every change to production is, in Fowler's phrasing, a business decision.[^fowler] See [Deployment Strategies](deployment_strategies.md).

## Traps

- **A green build that tests nothing.** A pipeline that only compiles gives false confidence. Check that tests actually run and would fail.
- **Slow feedback.** Developers stop waiting and start batching changes, which defeats the point.
- **Different environment in CI.** If the build image differs from what you deploy, you test the wrong thing. See [Containers and Images](../infrastructure/containers_and_images.md).
- **Ignoring a red main.** Once people merge on top of a broken build, no later result can be trusted.
- **Over-long jobs with no timeout.** A hung step can hold a runner for hours; set time limits.

## References

[^fowler]: Martin Fowler, *Continuous Integration*, 2024. https://martinfowler.com/articles/continuousIntegration.html (accessed 2026-12-11).
[^dora]: DORA, *Capabilities: Continuous integration*. https://dora.dev/capabilities/continuous-integration/ (accessed 2026-12-11).
[^tbd]: Paul Hammant, *Trunk Based Development: Introduction*. https://trunkbaseddevelopment.com/ (accessed 2026-12-11).
