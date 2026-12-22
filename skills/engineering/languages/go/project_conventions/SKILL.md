---
name: project_conventions
description: >
  Conventions for Go code in any project: layout, errors, dependencies,
  formatting and the checks to run before calling work done. Use whenever Go
  is written, reviewed, or added to a project.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/errors.md
  - ../../../../../wiki/engineering/languages/go/modules_and_project_layout.md
  - ../../../../../wiki/engineering/languages/go/types_interfaces_and_generics.md
  - ../../../../../wiki/engineering/languages/go/slices_maps_and_strings.md
external: []
---

# Go Project Conventions

**Use this when:** any Go is written or changed. Scope: universal, but an existing project's own layout and style win.

## Rules
- **Layout:** a single small tool is one `main.go` at the root. Once there is more, `cmd/<binary>/main.go` holds only flags and wiring, and the logic lives in `internal/<topic>/`. Nothing goes outside `internal/` unless other modules are meant to import it.
- **Package names** are short, lower-case and say what they provide (`store`, `campaign`), never `utils` or `common`.
- **A Makefile is the front door:** `make build`, `make test`, `make clean` at least.
- **Errors:** return them with context, `fmt.Errorf("open store: %w", err)`, lower-case, no full stop. Wrap only causes the caller may rely on; otherwise `%v`. Check with `errors.Is` and `errors.AsType` (`errors.As` before Go 1.26), never on text.
- **Only `main` ends the program.** Library code never calls `os.Exit`, `log.Fatal` or `panic` for an expected failure.
- **Context first:** anything that waits (network, database, long loop) takes `ctx context.Context` as its first parameter.
- **Standard library first.** Add a dependency for something hard to write correctly, not for something short.
- **Prefer pure Go dependencies** where a project ships binaries: cgo makes cross-compiling need a C toolchain for every target.
- **State lives in a struct with its mutex,** and a comment says what the mutex guards. No new package-level variables that change.

## Steps
1. New project: `go mod init <host>/<owner>/<name>`, then the layout above.
2. After every change: `gofmt -l .` prints nothing, then `go vet ./...` and `go test -race ./...` pass.
3. After changing imports: `go mod tidy`, and commit `go.mod` and `go.sum` together.
4. Before a release: `go run golang.org/x/vuln/cmd/govulncheck@latest ./...` reports nothing that the code reaches.

## Decisions
- If a project is on an old Go version → use that version's idioms, and raise the version as its own change. `go fix ./...` can then apply the newer idioms.
- If a file mixes formatting fixes with logic changes → split them into two commits.
- If `internal/` would hold one tiny package → keep everything in `main` until a second piece needs it.
- If unsure → grill the maintainer.
