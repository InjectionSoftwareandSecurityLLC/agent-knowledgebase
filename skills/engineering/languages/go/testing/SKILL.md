---
name: testing
description: >
  Write and run Go tests: table-driven subtests, helpers, race detector,
  fuzzing, benchmarks and synctest. Use when adding or reviewing tests in a Go
  project.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/testing.md
  - ../../../../../wiki/engineering/languages/go/memory_model_and_data_races.md
external: []
---

# Testing Go Code

**Use this when:** adding, changing or running tests in any Go project.

## Rules
- **Tests sit beside the code** in `*_test.go`. Use the package's own name for white-box tests, `name_test` for tests of the public API.
- **Table-driven with subtests:** a slice of cases with a `name` field, run with `t.Run(tc.name, ...)`.
- **Failure messages say what was got and wanted,** and the input: `t.Errorf("Split(%q) = %q, want %q", in, got, want)`.
- **`t.Fatal` only when the test can't go on;** otherwise `t.Error`.
- **Helpers call `t.Helper()`** and take `testing.TB` so benchmarks can use them.
- **Use the `t.*` resource helpers:** `t.TempDir()`, `t.Setenv`, `t.Chdir` (Go 1.24+), `t.Cleanup`, `t.Context()` (Go 1.24+). No hand-made temp files, no global env changes.
- **`t.Parallel()` only for tests that share no state.**
- **No `time.Sleep` to wait for goroutines.** Use channels, `WaitGroup`, or `testing/synctest` (Go 1.25+).
- **No network or clock dependence** in unit tests; use `httptest` servers and injected clocks.
- **Benchmarks use `for b.Loop()`** (Go 1.24+) and `-benchmem`.
- **Parsers and decoders get a fuzz test** (`FuzzXxx`) with seeds in code; keep failing inputs under `testdata/fuzz/`.
- **CI runs `go test -race ./...`** and `go vet ./...`.

## Steps
1. Write the failing test first when fixing a bug; run `go test -run 'TestName/case' ./pkg`.
2. Run the package: `go test -race -count=1 ./pkg`.
3. Before finishing: `go test -race -shuffle=on ./...`. A test that fails only when shuffled shares state; fix it.
4. Fuzz for a bounded time: `go test -fuzz=FuzzName -fuzztime=30s ./pkg`; commit new files in `testdata/fuzz/`.
5. Compare benchmarks: run before and after with `-count=10`, compare with `benchstat`.

## Decisions
- If a result looks stale → `go test -count=1`; results are cached when inputs are unchanged.
- If a test needs a real database or service → mark it with a build tag (`//go:build integration`) and run with `-tags integration`.
- If a test code path needs a fake time → `synctest.Test(t, func(t *testing.T) {...})`; locking a mutex or network I/O is not "durably blocked" there.
- If an assertion library is already in the project → use it; otherwise plain `t.Errorf`.
- If unsure → grill the maintainer.
