---
name: write_tests_for_legacy_code
description: >
  Put tests around code that has none, so it can be changed safely: record
  current behaviour, find a seam, then refactor or fix. Use before changing
  untested code, or when asked to add tests to an existing module.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/what_tests_are_for.md
  - ../../../../wiki/engineering/practices/refactoring.md
external: []
---

# Write Tests for Legacy Code

**Use this when:** code that must change has no tests, or a bug fix needs a safety net first. Scope: universal; the project's test framework and layout win.

## Rules
- **Pin what it does, not what it should do.** The first tests record current behaviour, odd results included. Fixing behaviour is a separate, later commit.
- **Tests first, change second, separate commits.** The test commit passes against the unchanged code.
- **Start at the edge you will change.** Do not try to cover the whole module.
- **Prefer fast, deterministic tests.** Inject or fix time, randomness and the network. A test that fails at random is worse than none.
- **Test through the public interface** where one exists, so refactors do not break the tests.
- **Check the test can fail:** break the code on purpose, or flip an expected value, and see it go red.
- **Do not add mocks of the module's own internals.** Prefer a fake for a slow dependency (a database, a clock, a remote service).

## Steps
1. Pick the behaviour to be changed, and run the module once by hand to see real inputs and outputs.
2. Find a seam: a place to run the code in isolation by passing something in, such as a clock, a file, a reader, an interface.
3. If no seam exists, make the smallest safe edit to create one (an extra parameter, an interface, an extracted function) and run the surrounding tests or a manual check after it.
4. Write a characterization test: call the code with a real input, assert on the actual output.
   - Go: a table test in `*_test.go`; for large outputs, compare against a file in `testdata/` and run with `go test -run <Name> -count=1`.
   - Python: a pytest test, with `tmp_path` for files and `monkeypatch` for the clock or environment.
5. Add cases for each branch you will touch: an ordinary input, an empty input, a boundary, and the error path.
6. Run the new tests several times (`go test -count=5 -shuffle=on`, or `pytest` in a loop) to catch order or timing dependence.
7. Commit the tests. Then change the code, keeping them green. For a bug fix, add a test that fails first.

## Decisions
- If the recorded behaviour looks like a bug → pin it, note it in a comment, and raise it with the maintainer; do not fix it in this change.
- If output includes time, ids or ordering → normalise or inject them rather than loosening the assertion.
- If the code talks to a real service → put a fake behind an interface; keep one integration test separately.
- If tests would take too long to write for the whole change → cover the riskiest path and say in the change which parts remain unpinned.
- If a high-level test finds a bug → reproduce it as a unit test, then fix.
- If unsure → grill the maintainer.
