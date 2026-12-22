---
title: What Tests Are For
summary: "What automated tests buy you, how the levels differ, the vocabulary of test doubles, and where property-based testing, mutation testing and flaky tests fit."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/write_tests_for_legacy_code/SKILL.md
external: []
last_verified: 2026-12-11
---

# What Tests Are For

> **In short:** An automated test is a bug detector you can run in seconds, so a change can be made without fear. Most tests should be small and fast; a few should cross real boundaries. Replace slow or random parts with test doubles, and treat a test that fails at random as broken, not as noise.

A test suite earns its place by one thing: when it goes red, something real has broken, and when it stays green, you can change code with confidence. Martin Fowler calls the regression suite the single biggest benefit of automated tests, bigger even than the design pressure that test-first development brings.[^nondet] Everything below is about keeping that detector trustworthy and cheap.

## Levels

Tests differ in how much of the system they touch.

| Level | Touches | Typical speed | Fails when |
|---|---|---|---|
| Unit | One function or type, no I/O | Milliseconds | The logic is wrong |
| Integration | Your code plus one real dependency (a database, a file system) | Tens of milliseconds to seconds | The two disagree about a contract |
| End to end | The whole running system through its outer edge | Seconds to minutes | Almost anything, including the test environment |

The *test pyramid* says to have many more low-level tests than broad, slow ones. Fowler's description is that broad-stack tests running through a user interface are brittle, expensive to write and slow to run, so a balanced portfolio leans on small tests.[^pyramid] He also warns that people mix up three separate things, end-to-end, UI and customer-facing, which are different dimensions, and he notes the pyramid rests on an assumption: if high-level tests are fast, reliable and cheap to change, the lower layers are less needed.[^pyramid]

A practical rule from the same page: when a high-level test finds a bug, first reproduce it as a unit test, so the bug stays fixed.[^pyramid] For language-specific tooling see [Testing in Go](../languages/go/testing.md) and [Testing with pytest](../languages/python/testing_with_pytest.md).

## Test doubles

A real dependency is sometimes too slow, random or dangerous to use in a test. The generic name for a stand-in is a *test double*. Gerard Meszaros's vocabulary, as Fowler summarises it, has five kinds:[^double]

- **Dummy:** passed around, never used.
- **Fake:** a working implementation with a shortcut, such as an in-memory database.
- **Stub:** returns canned answers.
- **Spy:** a stub that also records how it was called.
- **Mock:** pre-programmed with expectations about the calls it should receive.

The choice shapes the test. Fowler's *Mocks Aren't Stubs* separates *state verification* (run the code, then inspect the result) from *behaviour verification* (check that the right calls were made).[^mocks] A test that asserts on exact calls is tied to how the code works, so it breaks on refactors that change nothing observable. That is a judgement, not a rule, but a fake plus state checks usually survives refactoring better than a mock.

<!-- check: run -->
```python
import pytest


class InMemoryUsers:
    """A fake: it really stores and rejects duplicates, minus a real database."""

    def __init__(self):
        self.rows = {}

    def add(self, name, created):
        if name in self.rows:
            raise ValueError("name taken")
        self.rows[name] = created


def register(users, name, now):
    users.add(name, now())


def test_register_stores_creation_time():
    users = InMemoryUsers()
    now = lambda: 1_700_000_000  # a stub: a canned clock, so the test is not random
    register(users, "ada", now)
    assert users.rows == {"ada": 1_700_000_000}


def test_register_rejects_duplicates():
    users = InMemoryUsers()
    register(users, "ada", lambda: 1)
    with pytest.raises(ValueError):
        register(users, "ada", lambda: 2)
```

Passing the clock in, instead of calling the system clock inside, is what makes the test repeatable.

## Property-based tests

An example-based test checks chosen inputs. A *property-based* test states something that must hold for all inputs and lets a library generate them. Hypothesis, the Python library, describes it this way: you write tests that should pass for every input in a range you describe, and it picks inputs at random, including edge cases you might not think of.[^hyp] Go ships a small version in `testing/quick`, and Go also has built-in fuzzing, where a fuzz target runs against a seed corpus and generated inputs.[^quick][^fuzz]

Good properties are round trips (decode of encode returns the input), invariants (a sorted list is the same length), and comparisons against a slow, obviously correct version.

<!-- check: run -->
```go
package rev

import (
	"slices"
	"testing"
	"testing/quick"
)

func Reverse(s []int) []int {
	out := slices.Clone(s)
	slices.Reverse(out)
	return out
}

func TestReverseTwiceIsIdentity(t *testing.T) {
	f := func(s []int) bool { return slices.Equal(Reverse(Reverse(s)), s) }
	if err := quick.Check(f, nil); err != nil {
		t.Error(err)
	}
}

func TestReverseKeepsLength(t *testing.T) {
	f := func(s []int) bool { return len(Reverse(s)) == len(s) }
	if err := quick.Check(f, nil); err != nil {
		t.Error(err)
	}
}
```

## Mutation testing

Coverage shows which lines ran, not whether any test would notice if they were wrong. Mutation testing checks that. A tool seeds small faults, called mutations, into your code and runs the tests. If the tests fail, the mutation is killed; if they pass, it lived, and the share killed is a gauge of test quality.[^pit] PIT does this for Java, and mutmut for Python.[^pit][^mutmut] A surviving mutant points at an assertion that is missing or too weak. Runs are slow, since the suite executes many times, so use it on important modules, not on every commit.

## Flaky tests

A test is *non-deterministic* when it passes sometimes and fails sometimes with no change in code, tests or environment. Fowler's verdict is blunt: such tests are useless as detectors and can ruin a whole suite, because people stop trusting red.[^nondet] His advice is to quarantine them quickly, so they stop blocking others, and then fix them, since a quarantine is only a holding pen.[^nondet]

He lists the usual causes: lack of isolation (shared state, test order), asynchronous behaviour, remote services, time, and resource leaks.[^nondet] The treatments follow from the causes: give every test its own state, wait on a condition instead of sleeping, replace remote services with doubles, and inject the clock.

Go's `go test -shuffle=on` randomises the order of tests and benchmarks, which exposes order dependence early.[^goflags] Re-running a failing test until it passes hides the problem; it does not fix it.

## Traps

- A test with no assertion, or one that asserts only that no error occurred, passes while the code is wrong.
- Tests that mirror the implementation line by line fail on every refactor and prove nothing new.
- Shared fixtures that one test mutates cause the order-dependent failures above.
- A slow suite is run less often, so it finds bugs later. Keep the fast layer fast.

## References

[^nondet]: Martin Fowler, *Eradicating Non-Determinism in Tests*, 2011. https://martinfowler.com/articles/nonDeterminism.html (accessed 2026-12-11).
[^pyramid]: Martin Fowler, *Test Pyramid*, 2012. https://martinfowler.com/bliki/TestPyramid.html (accessed 2026-12-11).
[^double]: Martin Fowler, *Test Double*, 2006. https://martinfowler.com/bliki/TestDouble.html (accessed 2026-12-11).
[^mocks]: Martin Fowler, *Mocks Aren't Stubs*, 2007. https://martinfowler.com/articles/mocksArentStubs.html (accessed 2026-12-11).
[^hyp]: The Hypothesis team, *Hypothesis documentation*, "Welcome to Hypothesis!". https://hypothesis.readthedocs.io/en/latest/ (accessed 2026-12-11).
[^quick]: The Go Authors, *Package testing/quick*. https://pkg.go.dev/testing/quick (accessed 2026-12-11).
[^fuzz]: The Go Authors, *Go Fuzzing*. https://go.dev/doc/security/fuzz/ (accessed 2026-12-11).
[^pit]: The PIT team, *PIT Mutation Testing*, "What is mutation testing?". https://pitest.org/ (accessed 2026-12-11).
[^mutmut]: The mutmut authors, *mutmut documentation*. https://mutmut.readthedocs.io/en/latest/ (accessed 2026-12-11).
[^goflags]: The Go Authors, *go command: Testing flags*. https://pkg.go.dev/cmd/go#hdr-Testing_flags (accessed 2026-12-11).
