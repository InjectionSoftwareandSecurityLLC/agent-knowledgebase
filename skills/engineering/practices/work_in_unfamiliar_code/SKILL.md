---
name: work_in_unfamiliar_code
description: >
  How to get oriented in a codebase you did not write and make a safe first
  change: build it, run its tests, find the entry point, read history, then
  change as little as possible. Use when starting work in any unfamiliar repo.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/debugging_systematically.md
external: []
---

# Work in Unfamiliar Code

**Use this when:** you are about to read, debug or change code you have not worked in before. Scope: universal; the repository's own docs and conventions win over these steps.

## Rules
- **Run it before you change it.** Build and run the existing tests first, and record what already fails. A failure you did not cause is not yours to fix silently.
- **Read the project's own instructions first:** README, CONTRIBUTING, and any AGENTS.md or CLAUDE.md. Follow them.
- **Match the local style,** names, layout and error handling, even where you would choose differently. Do not reformat files you are not changing.
- **Smallest change that works.** No drive-by refactors or renames in the same commit.
- **Check before you assume.** Verify what a function does by reading it or running it, not from its name.
- **Pin behaviour before editing** code with no tests: write a test that records what it does now, then change.
- **Ask when intent is unclear.** Code may be wrong on purpose; history often says why.

## Steps
1. Orient: read the README and the top-level layout (`ls`, then the build file: `go.mod`, `pyproject.toml`, `Makefile`, `package.json`).
2. Build and test, and write down the baseline: `go build ./... && go test ./...`, or `pytest -q`, or `make test`.
3. Find the entry points.
   - Go: `grep -rn "func main" --include=*.go .`
   - Python: the `[project.scripts]` table in `pyproject.toml`, or `if __name__ == "__main__"`.
   - C: the `main` function and the Makefile's default target.
4. Trace one real path from entry point to output. Use a debugger or temporary logging, and remove the logging afterwards.
5. Read history for the files you will touch: `git log --oneline -- <path>`, `git blame -w <path>`, and `git log -S '<symbol>'` to find when something was added.
6. Find the tests nearest your change, and the way they are written. Reuse their helpers.
7. Make the change on a branch, run the full test suite, and read your own diff (`git diff`) before asking anyone else to.

## Decisions
- If there is no build or test instructions → find the CI config (`.github/workflows/`) and copy its commands.
- If the baseline tests already fail → record which, and tell the maintainer before starting.
- If the code you must change has no tests → write the pinning tests first (see write_tests_for_legacy_code).
- If a bug cannot be reproduced → reduce it until it can, or stop and report what was tried; do not guess a fix.
- If the change needs a design decision the code does not settle → ask, with the options.
- If unsure → grill the maintainer.
