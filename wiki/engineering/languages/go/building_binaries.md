---
title: Building Go Binaries
summary: Cross-compiling, stamping versions with ldflags, build tags, cgo, embedding files, and what makes a build reproducible.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/build_release/SKILL.md
  - ../../../../skills/engineering/languages/go/cli_tool/SKILL.md
external: []
last_verified: 2026-12-11
---

# Building Go Binaries

> **In short:** `go build` compiles for the machine you are on; set `GOOS` and `GOARCH` to compile for another. Keep `CGO_ENABLED=0` when you can, so the result is one static file and cross-compiling needs no C toolchain. Add `-trimpath` for builds that don't depend on where they ran, and stamp the version with `-ldflags "-X"`.

Go compiles to a single executable that carries its own runtime. That makes distribution simple, and it makes the build flags worth knowing, because they decide what goes in the file and whether two builds of the same source match.

## Cross-compiling

The `go` command reads two environment variables for the target: `GOOS` (operating system) and `GOARCH` (processor architecture). Set them for one command and the toolchain builds for that target; no separate cross-compiler is needed for pure Go code. The install documentation has the table of valid combinations.[^install] A pair can disappear: the 32-bit `windows/arm` port was removed in Go 1.26, and `freebsd/riscv64` was marked broken in the same release.[^go126]

Some architectures have a sub-setting. `GOARM` (5, 6 or 7) and `GOAMD64` (v1, v2, v3) select the instruction-set level, and the choice is also exposed as a build tag.[^cmdgo]

<!-- check: skip: shell loop shown for its shape; its commands were run separately -->
```sh
for t in linux/amd64 linux/arm64 darwin/arm64 windows/amd64; do
  os=${t%/*}; arch=${t#*/}; ext=""
  [ "$os" = windows ] && ext=.exe
  GOOS=$os GOARCH=$arch CGO_ENABLED=0 go build -trimpath \
    -ldflags "-s -w -X main.version=$VERSION" \
    -o "dist/app-$os-$arch$ext" .
done
```

A Makefile with one target per platform works, and so does a loop over a short list like this one. In my judgement a list kept in one place is easier to get right than dozens of near-identical rules, and it should hold the platforms you actually test and support, not every pair that compiles.

## Stamping a version with `-ldflags -X`

The linker's `-X importpath.name=value` sets a string variable at link time. It works only if the variable is declared uninitialized or initialized to a constant string expression; an initializer that calls a function or refers to another variable defeats it.[^link] The `go` command's `-ldflags` option passes arguments to each linker invocation.[^cmdgo] The linker's `-s` omits the symbol table and debug information, and `-w` omits the DWARF table.[^link]

The program below holds a version variable and embeds its own source file:

<!-- check: run -->
```go
package main

import (
	_ "embed"
	"fmt"
	"strings"
)

// version is set at build time with -ldflags "-X main.version=...".
var version = "dev"

//go:embed main.go
var source string

func main() {
	fmt.Println("version:", version)
	first, _, _ := strings.Cut(source, "\n")
	fmt.Println("first line of embedded source:", first)
}
```

<!-- check: output -->
```text
version: dev
first line of embedded source: package main
```

Built with `go build -ldflags=-X=main.version=v1.2.3`, it prints `version: v1.2.3` instead.

Often `-X` isn't needed. The `go` command stamps version-control information into a binary when the main package, its module and the current directory are in one repository, unless `-buildvcs=false` is given.[^cmdgo] The program can read it with `runtime/debug.ReadBuildInfo`, which exposes settings such as `vcs.revision`, `vcs.time` and `vcs.modified`,[^debug] and `go version -m file` prints the build information of any Go binary.[^cmdgo]

## Build constraints

A file can be limited to some targets in two ways. A file name ending in `_windows.go` or `_linux_arm64.go` (`*_GOOS`, `*_GOARCH`, `*_GOOS_GOARCH`) is built only for that target.[^cmdgo][^build] A `//go:build` line before the package clause holds a boolean expression, such as `//go:build linux && amd64`; custom tags are switched on with `-tags`.[^build] Putting platform-specific code in per-platform files that expose the same function keeps `runtime.GOOS` switches out of the logic.

## cgo

cgo lets Go call C. The cgo documentation says it is on by default for native builds, and off by default when cross-compiling or when no C compiler is found. Setting `CGO_ENABLED` to 1 or 0 overrides that. If cgo is off, files that import "C" are not built, and to cross-compile with cgo on you must supply a C cross-compiler, for example through `CC`.[^cgo]

That is why a pure Go program is the easy one to ship: no C library dependency, and any machine with Go can build every target. The `net` package shows the effect. On Unix it prefers its own pure-Go DNS resolver over the cgo one, and the `netgo` build tag forces it.[^net] Some dependencies, SQLite drivers among them, need cgo, and a pure-Go alternative is often available.

## Embedding files

A `//go:embed` directive above a variable of type `string`, `[]byte` or `embed.FS` includes files in the binary at build time.[^embed] It takes `path.Match` patterns. A directory is embedded recursively except for files whose names begin with `.` or `_`, and an `all:` prefix on the pattern includes them.[^embed] Embedding web assets or templates removes the need to ship them beside the executable.

## Reproducible builds

A build is reproducible when the same sources produce the same bytes. The Go team's article says that for programs that don't need cgo, this is as simple as `CGO_ENABLED=0 go build -trimpath`: disabling cgo removes the host C toolchain from the inputs, and `-trimpath` removes the current directory.[^rebuild] (`-trimpath` removes file system paths from the executable.[^cmdgo]) If the program does need cgo, the article says to arrange a specific host C toolchain, for example by building in a fixed container image.[^rebuild] Stamping the current time into a binary defeats reproducibility, so prefer a commit or version tag.

## Smaller points

- A single main package is built to a file named after the last non-version element of its import path, with `.exe` added on Windows.[^cmdgo]
- Go 1.27 needs macOS 13 or later; Go 1.26 was the last release to run on macOS 12.[^go126][^go127]

## References

[^install]: The Go Authors, *Installing Go from source*. https://go.dev/doc/install/source (accessed 2026-12-11).
[^go126]: The Go Authors, *Go 1.26 Release Notes*, 2026. https://go.dev/doc/go1.26 (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, 2026. https://go.dev/doc/go1.27 (accessed 2026-12-11).
[^cmdgo]: The Go Authors, *go command*. https://pkg.go.dev/cmd/go (accessed 2026-12-11).
[^link]: The Go Authors, *link command*. https://pkg.go.dev/cmd/link (accessed 2026-12-11).
[^debug]: The Go Authors, *Package debug*, runtime/debug. https://pkg.go.dev/runtime/debug (accessed 2026-12-11).
[^build]: The Go Authors, *Package build*, Build Constraints. https://pkg.go.dev/go/build (accessed 2026-12-11).
[^cgo]: The Go Authors, *cgo command*. https://pkg.go.dev/cmd/cgo (accessed 2026-12-11).
[^net]: The Go Authors, *Package net*, Name Resolution. https://pkg.go.dev/net (accessed 2026-12-11).
[^embed]: The Go Authors, *Package embed*. https://pkg.go.dev/embed (accessed 2026-12-11).
[^rebuild]: Russ Cox, *Perfectly Reproducible, Verified Go Toolchains*, The Go Blog, 2023. https://go.dev/blog/rebuild (accessed 2026-12-11).
