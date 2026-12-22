---
title: Go Modules and Project Layout
summary: What go.mod and go.sum record, how Go picks dependency versions, how the go line selects a toolchain, and how to lay out a library, a command or a server.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Go Modules and Project Layout

> **In short:** A module is a tree of packages with a `go.mod` at its root. Dependency versions are chosen by minimal version selection, so the result doesn't shift when new releases appear. The `go` line sets the oldest Go the module accepts. Keep code in `internal/` unless other modules are meant to import it.

Packages are the unit of code in Go; a *module* is the unit of versioning. Almost every project today is one module (sometimes several), identified by a path such as `github.com/owner/name`, which is also the prefix of its import paths.

## What go.mod holds

A `go.mod` file starts with a `module` line and holds directives. The ones that matter day to day:[^mod]

| Directive | Meaning |
|---|---|
| `go 1.25.0` | The minimum Go version needed to use this module |
| `toolchain go1.25.4` | A suggested toolchain; only has an effect in the main module, when the default toolchain is older |
| `require` | A minimum version of a dependency |
| `replace` | Substitute other contents (a fork or a local directory) for a module; applies only in the main module's `go.mod` |
| `tool` | Since Go 1.24, a command the project depends on, runnable with `go tool` |
| `retract` | The author's notice that a published version should not be used |
| `ignore` | Since Go 1.25, directories the `go` command should skip |

The `tool` directive replaces the older habit of keeping a `tools.go` file of blank imports to pin developer tools.[^go124] `go get -tool` adds one.[^go124]

### The go line is a requirement

Before Go 1.21 the `go` directive was advisory. Now it is mandatory: toolchains refuse to use a module that declares a newer Go version, and the compiler rejects language features newer than the declared version.[^mod] The Go command also uses it to pick a toolchain. If the line is newer than the toolchain you run, the `go` command finds or downloads the newer one, unless switching is disabled with `GOTOOLCHAIN`, in which case it refuses to run.[^toolchain] Raising the `go` line is therefore a decision for every user and builder of the module. In my judgement, a library does best to keep it as low as its code allows, so that more projects can import it.

## go.sum and checking downloads

`go.sum` holds cryptographic hashes of the module's direct and indirect dependencies. When the `go` command downloads a module it checks the hash against `go.sum`.[^mod] For modules not yet listed, it can check the checksum database, unless the module path matches `GOPRIVATE` or `GONOSUMDB`.[^mod] Commit `go.sum` with `go.mod`. `go mod verify` checks that cached dependencies still have the expected content.[^mod]

## How versions are chosen

Go uses *minimal version selection* (MVS). The `go` command walks the requirement graph from the main module, tracks the highest version required of each module, and builds from those: "the minimum versions that satisfy all requirements".[^mod] If your module requires A at 1.2, and A 1.2 requires C 1.3 while B 1.2 requires C 1.4, you get C 1.4, even if C 1.9 exists.[^mod]

Two consequences. There is no lock file, because the answer is deterministic and doesn't change when new versions are released.[^mod] And a newer version is only used after someone asks for it, with `go get example.com/mod@v1.5.0` or `go get -u`.

Commands you will use constantly:

| Command | Does |
|---|---|
| `go get example.com/mod@version` | Add or change a requirement |
| `go mod tidy` | Add missing and remove unused requirements to match the imports[^mod] |
| `go mod why -m example.com/mod` | Explain why a module is needed |
| `go mod graph` | Print the requirement graph |
| `go list -m -u all` | List modules with available updates; it also reports deprecated and retracted ones[^mod] |
| `go mod vendor` | Copy dependencies into `vendor/` |

For modules declaring `go 1.27` or later, `go mod tidy` also merges duplicate `require` blocks, which the release notes say accumulate through manual edits, merge conflicts and legacy upgrades.[^go127] By default the `go` command doesn't edit `go.mod` during a build; since Go 1.16 it behaves as if `-mod=readonly` were set and reports an error with a suggested fix.[^mod]

## Major versions

From v2 on, the module path ends in a major-version suffix: `example.com/mod/v2`. Suffixes are not allowed at v0 or v1.[^mod] That makes v2 a different module for import purposes, so a program can use both v1 and v2 at once, and it's why breaking changes force an import path change.

## Replacing and vendoring

`replace` points a dependency at a fork or a local checkout. A path starting with `./` or `../` is read as a local directory that must contain a `go.mod`.[^mod] Because `replace` is ignored in modules that are not the main one, a library cannot force a replacement on its users, and a replace left in a project is a local setting to remove before release.

Vendoring copies dependencies into the repository. If `vendor/modules.txt` is present and consistent with `go.mod`, the `go` command uses it without `-mod=vendor`.[^mod] It suits builds that must work offline or with an audit trail, at the cost of a bigger repository.

A *workspace* is a collection of modules on disk used together as main modules, declared in a `go.work` file made with `go work init` and `go work use`.[^mod]

## Layout

The Go project's guide is organised by project type:[^layout]

- **A package or library:** all code in the root directory, with `go.mod` beside it. As it grows, supporting packages go in a directory named `internal`, which other modules cannot import, so that the exported API can stay small while the rest is refactored freely.[^layout]
- **A command:** `package main` in the root for a small tool. With supporting packages, the root still holds `main` and the packages go in `internal/`.[^layout] For several commands, the common convention is a `cmd/` directory with one subdirectory per command, installable with `go install example.com/mod/cmd/prog1@latest`.[^layout]
- **A server:** these usually have no packages for export. The guide recommends keeping the server's logic in `internal/` and the commands together under `cmd/`.[^layout]

```text
project/
  go.mod
  go.sum
  cmd/
    server/main.go     flags and wiring only
  internal/
    store/             logic, one package per topic
    auth/
  Makefile
```

Packages are named for what they provide, short and in lower case. A package that is only `utils` or `common` names nothing, and its contents are usually better placed with the code that uses them.

## References

[^mod]: The Go Authors, *Go Modules Reference*. https://go.dev/ref/mod (accessed 2026-12-11).
[^go124]: The Go Authors, *Go 1.24 Release Notes*, 2025. https://go.dev/doc/go1.24 (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, 2026. https://go.dev/doc/go1.27 (accessed 2026-12-11).
[^toolchain]: The Go Authors, *Go Toolchains*. https://go.dev/doc/toolchain (accessed 2026-12-11).
[^layout]: The Go Authors, *Organizing a Go module*. https://go.dev/doc/modules/layout (accessed 2026-12-11).
