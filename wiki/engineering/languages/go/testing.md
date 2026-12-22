---
title: Testing in Go
summary: How go test finds and runs tests, table-driven subtests, parallelism, fuzzing, benchmarks, and testing time-dependent concurrent code with synctest.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/testing/SKILL.md
external: []
last_verified: 2026-12-11
---

# Testing in Go

> **In short:** A test is a function named `TestXxx(t *testing.T)` in a file ending `_test.go`, run by `go test`. Write one function with a table of cases and run each as a subtest with `t.Run`. Add `-race` routinely, a fuzz test for code that parses input, and `testing/synctest` when the code waits on time.

Go ships its test runner with the toolchain: no framework is needed. The `testing` package defines the test, benchmark and fuzz function shapes, and `go test` builds the package with its test files, runs it and reports. What tests are for in general is outside this article; this one covers the Go mechanics.

## The basics

The `testing` package treats a function of the form `func TestXxx(*testing.T)`, where `Xxx` does not start with a lowercase letter, as a test, and a file whose name ends in `_test.go` holds them.[^testing] A test fails by calling `t.Error` or `t.Errorf` (keep going) or `t.Fatal` or `t.Fatalf` (stop this test). `Error` is `Log` followed by `Fail`, and `Fatal` is `Log` followed by `FailNow`.[^testing]

Helpers keep tests short:

- `t.Helper()` marks a function as a helper, so a failure is reported at the caller's line.[^testing]
- `t.Cleanup(f)` runs `f` when the test and its subtests finish, last added first.[^testing]
- `t.TempDir()` returns a directory removed automatically when the test ends.[^testing]
- `t.Setenv` and, since Go 1.24, `t.Chdir` change the environment or working directory and restore them afterwards.[^testing][^go124]
- `t.Context()`, new in Go 1.24, returns a context that is canceled after the test completes and before cleanup functions run, so goroutines started by the test can be told to stop.[^go124]

`go test` also runs a high-confidence subset of the `go vet` checks first, and reports problems without running the tests.[^cmdgo]

## Table-driven tests and subtests

The Go blog describes the table-driven form: a slice of cases and a loop, which "reduces the amount of repetitive code" and makes adding a case easy.[^subtests] Each case runs under `t.Run(name, func(t *testing.T) {...})`, which makes it a subtest that can be selected from the command line, for example `go test -run 'TestSplit/spaces'`.[^subtests]

Subtests give control over parallelism. A subtest that calls `t.Parallel()` pauses until the non-parallel tests have finished and then runs alongside other parallel ones.[^testing] Since Go 1.22 each loop iteration has its own `tc`, so the closure below is safe; before that, the loop variable had to be copied first.[^loopvar]

<!-- check: run -->
```go
package sample

import (
	"context"
	"strings"
	"testing"
	"testing/synctest"
	"time"
)

// Split returns the fields of s separated by sep, trimmed, with empty ones dropped.
func Split(s, sep string) []string {
	var out []string
	for _, f := range strings.Split(s, sep) {
		if f = strings.TrimSpace(f); f != "" {
			out = append(out, f)
		}
	}
	return out
}

func TestSplit(t *testing.T) {
	tests := []struct {
		name string
		in   string
		want []string
	}{
		{"simple", "a,b,c", []string{"a", "b", "c"}},
		{"spaces", " a , b ", []string{"a", "b"}},
		{"empty fields", "a,,b,", []string{"a", "b"}},
		{"nothing", "", nil},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			t.Parallel()
			got := Split(tc.in, ",")
			if strings.Join(got, "|") != strings.Join(tc.want, "|") {
				t.Errorf("Split(%q) = %q, want %q", tc.in, got, tc.want)
			}
		})
	}
}

func FuzzSplit(f *testing.F) {
	f.Add("a,b,c")
	f.Fuzz(func(t *testing.T, s string) {
		for _, field := range Split(s, ",") {
			if field == "" || strings.Contains(field, ",") {
				t.Errorf("bad field %q from %q", field, s)
			}
		}
	})
}

func TestTimeoutWithoutWaiting(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		ctx, cancel := context.WithTimeout(t.Context(), time.Hour)
		defer cancel()

		start := time.Now()
		<-ctx.Done() // an hour of fake time passes instantly
		if got := time.Since(start); got != time.Hour {
			t.Errorf("elapsed %v, want 1h", got)
		}
	})
}
```

The sample runs under `go test` with the checker's `go 1.26` module. It holds the three kinds of test this article covers: a table of subtests, a fuzz test and a `synctest` test.

### Running tests

| Command | Does |
|---|---|
| `go test ./...` | Every package in the module |
| `go test -race ./...` | With the race detector, which finds unsynchronised access at run time (see [Memory model and data races](memory_model_and_data_races.md)); supported only on some platforms[^cmdgo] |
| `go test -run 'TestSplit/spaces'` | Tests whose names match; `/` separates subtest levels[^testing] |
| `go test -count=1 ./...` | Run every test once, ignoring cached results |
| `go test -shuffle=on ./...` | Randomise test order; off by default[^cmdgo] |
| `go test -failfast` | Stop starting new tests after the first failure[^cmdgo] |

`go test` caches results of successful runs when the flags are in a restricted "cacheable" set, which includes `-run`, `-short` and `-timeout`.[^cmdgo] Tests that read files or the environment outside what Go tracks can therefore appear stale; `-count=1` is the idiomatic way to turn caching off.[^cmdgo]

## Fuzzing

A fuzz test is `func FuzzXxx(*testing.F)`.[^testing] Seeds are added with `f.Add`, or stored in files under `testdata/fuzz/FuzzXxx`, and the target given to `f.Fuzz` takes arguments of the same types: `string`, `[]byte`, the integer and float types, and `bool`.[^fuzz] A plain `go test` just runs the seeds, like a unit test.[^fuzz] `go test -fuzz=FuzzSplit` starts mutating inputs and, by default, runs indefinitely; `-fuzztime` sets a limit. A failure is written under `testdata/fuzz/`, and from then on is replayed by plain `go test`, which turns it into a regression test.[^fuzz]

Fuzzing needs properties that must always hold, not exact outputs: that it does not panic, that decoding then encoding returns the input, or that no returned field is empty. The fuzzing guide says targets should be fast and deterministic, and should not keep state between calls, because they run in parallel and in no fixed order.[^fuzz]

## Benchmarks

A benchmark is `func BenchmarkXxx(b *testing.B)`, run with `go test -bench=.`. Since Go 1.24 the loop is `for b.Loop() { ... }` in place of `for range b.N`: the function body runs once per `-count`, so setup and cleanup happen once, and call arguments and results are kept alive so the compiler can't optimise the body away.[^go124] Profiling a slow benchmark is covered in [Performance and profiling](performance_and_profiling.md).

## Testing time and concurrency with synctest

Tests that wait on timers are slow or flaky. The `testing/synctest` package, generally available since Go 1.25, runs a test function in an isolated "bubble" where `time` uses a fake clock that jumps forward whenever every goroutine in the bubble is blocked.[^go125] The clock starts at midnight UTC on 1 January 2000, and the test in the sample above, which waits out an hour-long timeout, finishes instantly.[^synctest]

`synctest.Wait` blocks until every other goroutine in the bubble is durably blocked.[^synctest] "Durably" matters. Channel operations on channels made inside the bubble, `select` over such channels, `sync.Cond.Wait`, `time.Sleep`, and `WaitGroup.Wait` (for a group used in the bubble) count. Locking a mutex, network I/O and system calls do not, because something outside the bubble could unblock them.[^synctest] If every goroutine is blocked and nothing will advance the clock, the test fails as deadlocked.[^synctest] Go 1.27 adds `synctest.Sleep`, which combines `time.Sleep` and `Wait`, and an `httptest` server that uses an in-memory fake network suited to bubbles.[^go127]

## Failure messages

The Go code review guidance asks that a failing test say what was wrong, with what inputs, what was got and what was expected. It warns that assertion helpers are only worth writing if they still produce useful messages.[^review] The convention in the sample is `Split(%q) = %q, want %q`.

## References

[^testing]: The Go Authors, *Package testing*. https://pkg.go.dev/testing (accessed 2026-12-11).
[^go124]: The Go Authors, *Go 1.24 Release Notes*, 2025. https://go.dev/doc/go1.24 (accessed 2026-12-11).
[^go125]: The Go Authors, *Go 1.25 Release Notes*, 2025. https://go.dev/doc/go1.25 (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, 2026. https://go.dev/doc/go1.27 (accessed 2026-12-11).
[^cmdgo]: The Go Authors, *go command*, Testing flags and Test packages. https://pkg.go.dev/cmd/go (accessed 2026-12-11).
[^subtests]: Marcel van Lohuizen, *Using Subtests and Sub-benchmarks*, The Go Blog, 2016. https://go.dev/blog/subtests (accessed 2026-12-11).
[^loopvar]: David Chase and Russ Cox, *Fixing For Loops in Go 1.22*, The Go Blog, 2023. https://go.dev/blog/loopvar-preview (accessed 2026-12-11).
[^fuzz]: The Go Authors, *Go Fuzzing*. https://go.dev/doc/security/fuzz (accessed 2026-12-11).
[^synctest]: The Go Authors, *Package synctest*, testing/synctest. https://pkg.go.dev/testing/synctest (accessed 2026-12-11).
[^review]: The Go Authors, *Go Wiki: Go Code Review Comments*, Useful Test Failures. https://go.dev/wiki/CodeReviewComments (accessed 2026-12-11).
