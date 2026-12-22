---
name: build_release
description: >
  Build, cross-compile and package Go binaries for release: version stamping,
  target matrix, checksums. Use when producing binaries to hand to someone or
  attach to a release.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/building_binaries.md
external: []
---

# Build and Release Go Binaries

**Use this when:** a Go program is built for anyone other than the machine it was written on (releases, other platforms, CI artifacts).

## Rules
- **Pure Go by default:** release builds set `CGO_ENABLED=0`. A dependency that needs cgo is a decision to raise, not to accept silently.
- **Always `-trimpath`** on release builds.
- **Version comes from the build,** not the source: `var version = "dev"` in `main`, set with `-ldflags "-X main.version=$VERSION"`. The variable must be a plain string, uninitialised or a constant.
- **`-s -w`** only for release artifacts, never for the build used with a debugger or profiler.
- **Output names:** `<name>-<os>-<arch>`, with `.exe` appended for `windows`, written to `dist/` (git-ignored).
- **The target list is written once,** in the Makefile, and holds only platforms someone will run or test. Check each pair against `go tool dist list`.
- **No `go get` or `go mod tidy` inside a build target;** dependencies change in their own commit.
- **A checksum file** (`SHA256SUMS`) ships with every release.

## Steps
1. Clean tree, tests green: `go vet ./... && go test -race ./...`.
2. Set the version: `VERSION=$(git describe --tags --always --dirty)`.
3. Build each target, for example:
   `GOOS=linux GOARCH=arm64 CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -X main.version=$VERSION" -o dist/app-linux-arm64 ./cmd/app`
4. `make release` loops that command over the target list.
5. Check one binary per platform you can run; for the rest, `file dist/*` shows the right format and `go version -m dist/app-linux-arm64` shows the Go version and settings.
6. `cd dist && shasum -a 256 * > SHA256SUMS`.
7. Run `go run golang.org/x/vuln/cmd/govulncheck@latest ./...` before tagging.

## Decisions
- If a dependency needs cgo → look for a pure Go one first; otherwise set `CC` for each target, build in a container, and say so in the README.
- If two builds of the same commit must match byte for byte → keep `-trimpath`, `CGO_ENABLED=0`, a fixed Go version (`go.mod` `toolchain` line) and no build time in the binary.
- If the version should be the commit and nothing else → skip `-X`; `go version -m` shows the stamped `vcs.revision`.
- If a target pair is rejected by `go build` → it was removed from Go; delete it from the list (for example `windows/arm` is gone since Go 1.26).
- If unsure → grill the maintainer.
