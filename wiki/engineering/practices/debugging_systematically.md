---
title: Debugging Systematically
summary: "A repeatable way to find a bug: reproduce it, shrink it, search by bisection, and prove the cause before fixing, with the tools Git, Go and Python give you."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/work_in_unfamiliar_code/SKILL.md
external: []
last_verified: 2026-12-11
---

# Debugging Systematically

> **In short:** Make the failure happen on demand, make it small, then narrow where it comes from by halving the search space instead of guessing. Change one thing at a time, and write the failing case as a test before you fix it.

Debugging is a search problem. Guessing works when the code is small and you know it well; it fails when the system is large, the code is not yours, or the bug is rare. The method below works in all three cases because each step removes possibilities instead of adding theories.

## The loop

1. **Reproduce it.** A bug you cannot trigger on demand cannot be fixed with confidence. Record the exact input, version, configuration and environment. If it is intermittent, a reproduction may be a loop that runs the case a thousand times.
2. **Shrink it.** Remove inputs, steps, threads and configuration until what remains still fails. A twenty-line failing case points at a cause; a twenty-minute scenario hides it.
3. **Locate it.** Narrow *where* by bisection: which commit, which half of the input, which layer. Put a probe where you expect state to be right and another where it is wrong, then move them toward each other.
4. **Explain it.** State the cause in one sentence that predicts the symptom. If your explanation does not predict a second symptom you can then go and check, it is still a guess.
5. **Fix and pin it.** Write the failing test first, fix the cause, and watch the test pass. The test keeps the bug dead.

For the test-first part, the existing skill is [diagnosing_bugs](../../../skills/engineering/practices/diagnosing_bugs/SKILL.md).

## Bisection: finding the commit

When something used to work, `git bisect` finds the first bad commit by binary search. You name one bad and one good commit, and Git checks out a commit in the middle for you to test. The work grows slowly with history: the manual page's own example has 675 revisions left to test and says that is roughly 10 steps.[^bisect]

If you can script the check, `git bisect run <cmd>` does the whole search. The command must exit with 0 for good and with a code from 1 to 127 (except 125) for bad. Any other code aborts the search, and 125 means this commit cannot be tested, so skip it.[^bisect] One trap: a program that ends with `exit(-1)` leaves status 255, which aborts the run.[^bisect]

<!-- check: run -->
```sh
set -e
cd "$(mktemp -d)"
git init -q -b main
git config user.name demo && git config user.email demo@example.com
printf '#!/bin/sh\n[ "$(cat value.txt)" -lt 40 ]\n' > check.sh
for n in 10 20 30 50 60 70; do
  echo "$n" > value.txt
  git add . && git commit -q -m "set value to $n"
done
git bisect start HEAD HEAD~5 >/dev/null
git bisect run sh check.sh >/dev/null
git log -1 --format=%s refs/bisect/bad
git bisect reset >/dev/null 2>&1
```

<!-- check: output -->
```text
set value to 50
```

The block makes its own throwaway repository, so nothing real is touched. Bisection needs a reliable check and a history where most commits build. Small commits that each work keep it cheap; that is one more reason for the habits in [Git Workflows and History](git_workflows_and_history.md).

## Looking at a running program

- **Print and log with intent.** A probe that prints the value, its type and where it came from beats a bare `here`. Remove or demote it afterwards.
- **Use a debugger for state you cannot predict.** Python's `pdb` is built in, and calling `breakpoint()` drops you into it.[^pdb] For a native program see [Debugging Native Code](../languages/c/debugging_native_code.md).
- **Dump the stack of a hang.** Python's `faulthandler` can dump every thread's traceback after a timeout, using `faulthandler.dump_traceback_later`, which shows where a stuck program is waiting.[^fault]
- **Run the race detector.** In Go, building or testing with `-race` reports data races as they occur, which turns a once-a-week corruption into a failing test. The Go documentation puts the cost for a typical program at 5-10x memory and 2-20x execution time, so use it in tests, not by default in production.[^race]

For flaky tests, see [What Tests Are For](what_tests_are_for.md). The causes are shared state, timing and order, and the same narrowing applies.

## Traps

- **Changing two things at once.** If the bug vanishes you do not know which change fixed it, or whether it is merely hidden.
- **Fixing the symptom.** Catching the exception or clamping the value makes the report go away while the wrong state remains. Ask where the bad value was born.
- **Trusting the first theory.** The more you have invested in an explanation, the harder it is to drop. Pick the cheapest experiment that could prove it wrong.
- **Not saving the evidence.** Keep the failing input, the log and the commit hash. You will need them for the test and for the report.
- **Debugging in a different environment.** If the bug appears only in production, the difference between environments is the clue. List the differences: versions, data, load, configuration, clock.

## When you are stuck

Explain the problem aloud, step by step, to a person or a page. Re-read the error message in full, since the useful line is often the first or last. Check your assumptions against the code, not your memory of it. And look at what changed: the diff since it last worked is the smallest place to look.

## References

[^bisect]: The Git Project, *git-bisect*, Git documentation. https://git-scm.com/docs/git-bisect (accessed 2026-12-11).
[^pdb]: The Python Software Foundation, *pdb: The Python Debugger*, Python 3.15 documentation. https://docs.python.org/3/library/pdb.html (accessed 2026-12-11).
[^fault]: The Python Software Foundation, *faulthandler: Dump the Python traceback*, Python 3.15 documentation. https://docs.python.org/3/library/faulthandler.html (accessed 2026-12-11).
[^race]: The Go Authors, *Data Race Detector*. https://go.dev/doc/articles/race_detector (accessed 2026-12-11).
