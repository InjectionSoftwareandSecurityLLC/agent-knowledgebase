---
title: Packaging and Distribution
summary: "How software reaches users: registries (PyPI, Go modules), GitHub Releases with checksums, Homebrew taps, installers and containers, and how signing and trusted publishing let users trust what they get."
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/cut_release/SKILL.md
external: []
last_verified: 2026-12-11
---

# Packaging and Distribution

> **In short:** Pick the channel your users already use, publish from CI with short-lived credentials instead of stored tokens, and ship checksums and provenance so a download can be verified. Registries and package managers give versions and updates; a GitHub Release gives a place for raw binaries.

Building a program is half the job; users still need to get it, trust it and update it. The right channel depends on the language and the audience. A library goes to its language's registry. A command-line tool may go to a package manager and to a release page. A service goes to a container registry; see [Containers and Images](../infrastructure/containers_and_images.md).

## Channels

| Channel | For | What the user runs | Notes |
|---|---|---|---|
| Language registry (PyPI, Go module proxy) | Libraries, and tools in that language | `pip install`, `go get`, `go install` | Versioned, cached, updatable |
| GitHub Releases | Prebuilt binaries and archives | Download and run | A release is based on a Git tag[^releases] |
| Homebrew tap | macOS and Linux command-line tools | `brew install` | You maintain a formula |
| System packages (deb, rpm) | Linux distributions | The distribution's package manager | Often needs a distribution's own process |
| Container registry | Services | `docker pull`, a cluster deploy | Image and tag or digest |
| Source only | Anything | Build it | Hardest for users |

## Language registries

**Python.** PyPI hosts two formats: source distributions, or sdists, and built distributions, commonly called wheels.[^formats] Publish both when you can, since a wheel installs without a build step. The Python Packaging Authority's guide describes publishing from GitHub Actions.[^ppa] For project layout and `pyproject.toml`, see [Python Packaging and Project Layout](../languages/python/packaging_and_project_layout.md).

**Go.** There is no upload step. A module's version is a tag in its repository, and the go command fetches modules through a proxy; `GOPROXY` defaults to `https://proxy.golang.org,direct`, meaning it tries the proxy first and then the repository directly.[^gomod] Hashes are checked against `go.sum` and, for new modules, the public checksum database.[^gomod] So releasing a Go library means tagging a version; see [Versioning and Changelogs](versioning_and_changelogs.md). End users can install a command with `go install example.com/tool@v1.4.2`; the binary goes to the directory named by `GOBIN`, which defaults to `$GOPATH/bin` or `$HOME/go/bin`.[^gomod] See [Building Go Binaries](../languages/go/building_binaries.md).

**Versions are permanent.** Treat a published version as final: SemVer says a released version must not be modified, and caches and mirrors may already hold the old content. Fix a bad release by publishing a new version, not by overwriting.

## Publishing without stored secrets

Registry tokens in CI secrets are long-lived and can leak. PyPI's *trusted publishing* replaces them: it uses OpenID Connect to exchange short-lived identity tokens between a trusted third-party service and PyPI, and removes the need for manually generated API tokens in automated environments.[^pypi] CI services such as GitHub Actions are OIDC identity providers that issue credentials a third party can verify came from that service, and from which repository and workflow.[^pypi] You register the repository and workflow with PyPI once, and the publish job needs only `permissions: id-token: write`. See [GitHub Actions](github_actions.md) for the same idea applied to cloud credentials.

## GitHub Releases

A release attaches files to a tag. The GitHub CLI's `gh release create` can generate notes (`--generate-notes`), abort if the tag does not already exist (`--verify-tag`), and mark a release as a prerelease.[^ghrelease] When you attach assets it creates a draft, uploads each asset, then publishes, and these are separate requests and not one atomic operation. If a repository enables *immutable releases*, tags and assets of a published release can no longer be modified or deleted; while the release is still a draft they can.[^ghrelease]

A release workflow that builds, checksums, attests and publishes on a tag push looks like this:

```yaml
name: Release
on:
  push:
    tags: ["v*"]

permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    permissions:
      contents: write       # create the release
      id-token: write       # sign the attestation
      attestations: write
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-go@v7
        with:
          go-version-file: go.mod
      - run: go test ./...
      - name: Build
        run: |
          mkdir dist
          for target in linux/amd64 linux/arm64 darwin/arm64; do
            os=${target%/*}
            arch=${target#*/}
            GOOS=$os GOARCH=$arch CGO_ENABLED=0 \
              go build -trimpath -o "dist/tool-$os-$arch" .
          done
          (cd dist && sha256sum * > SHA256SUMS)
      - uses: actions/attest@v4
        with:
          subject-path: dist/*
      - name: Publish
        env:
          GH_TOKEN: ${{ github.token }}
          TAG: ${{ github.ref_name }}
        run: gh release create "$TAG" dist/* --verify-tag --generate-notes
```

Points worth copying: tests run before building; the tag name goes through an environment variable instead of straight into the script (see [GitHub Actions](github_actions.md)); the broad permissions are on the one job that needs them; `-trimpath` and `CGO_ENABLED=0` follow [Reproducible Builds and Artifacts](reproducible_builds_and_artifacts.md).

## Checksums

A checksum file is a list of hashes with file names that `sha256sum -c` can verify. It catches corruption. It protects against tampering only if the user got the checksum from somewhere an attacker could not also change; a checksum served beside the file proves little. A signature or an attestation closes that gap. This Python program writes and verifies a checksum file in the same format `sha256sum` uses:

<!-- check: run -->
```python
import hashlib
import os
import tempfile


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sums(folder, names):
    with open(os.path.join(folder, "SHA256SUMS"), "w") as out:
        for name in names:
            out.write(f"{sha256(os.path.join(folder, name))}  {name}\n")


def verify_sums(folder):
    bad = []
    with open(os.path.join(folder, "SHA256SUMS")) as f:
        for line in f:
            digest, name = line.rstrip("\n").split("  ", 1)
            if sha256(os.path.join(folder, name)) != digest:
                bad.append(name)
    return bad


with tempfile.TemporaryDirectory() as d:
    for name, data in (("tool-linux", b"binary one"), ("tool-mac", b"binary two")):
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)
    write_sums(d, ["tool-linux", "tool-mac"])
    print("clean download:", verify_sums(d) or "ok")
    with open(os.path.join(d, "tool-mac"), "ab") as f:
        f.write(b"!")  # simulate tampering
    print("after tampering:", verify_sums(d))
```

<!-- check: output -->
```text
clean download: ok
after tampering: ['tool-mac']
```

## Signing and provenance

Two modern approaches avoid long-lived signing keys.

- **GitHub artifact attestations** sign build provenance with the workflow's identity. Users check them with `gh attestation verify <file> --repo <owner/repo>` (or `--owner`), which verifies the integrity and provenance of an artifact using its signed attestations.[^verify] GitHub says to attest what you expect people to run `gh attestation verify` on: binaries, packages, and manifests that include hashes of contents.[^attest]
- **Sigstore Cosign** supports identity-based "keyless" signing: it associates an ephemeral signing key with an identity from an OpenID Connect provider. `cosign sign-blob` signs files and blobs, and a bundle holding signature and certificate is the recommended form.[^cosign]

Both bind an artifact to *who built it, and from what*, which a bare checksum cannot. For the levels and what they defend against, see [Reproducible Builds and Artifacts](reproducible_builds_and_artifacts.md).

Operating systems add their own trust layers for downloaded programs, and which checks apply differs by platform and changes over time, so follow the platform vendor's current documentation when you ship a desktop application.

## Homebrew

A Homebrew *tap* is a Git repository of formulae, usually hosted online, and on GitHub the repository name should start with `homebrew-` so the short `brew tap` command works.[^tap] `brew tap-new` creates one with template files.[^tap] Users can then install any formula directly with `brew install user/repository/formula`, and Homebrew adds the tap automatically.[^tap]

A formula names the release archive by URL and by its `sha256`, and should include a `test do` block that `brew test` runs.[^formula] Because the formula pins a hash, a release process must produce a stable archive: regenerating the tarball with different bytes breaks installs. This is another reason to build once and to publish checksums. Automate the formula update from the release workflow so the formula and the release cannot drift.

## Traps

- **Publishing from a laptop.** The artifact then depends on one machine. Publish from CI, from a tag.
- **Long-lived registry tokens.** Prefer trusted publishing or short-lived tokens.
- **Mutable tags in releases.** If a tag moves, checksums and formulae break.
- **Binary size and platforms.** Decide which operating systems and architectures you support, and build and test each.
- **No uninstall or update story.** Prefer a channel that handles both.
- **Shipping secrets or debug paths** inside the artifact. Inspect what you publish.
- **A checksum with no trust anchor.** Anyone who can replace the file can replace the checksum.

## References

[^releases]: GitHub, *About releases*, GitHub Docs. https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases (accessed 2026-12-11).
[^formats]: Python Packaging Authority, *Package Formats*, Python Packaging User Guide. https://packaging.python.org/en/latest/discussions/package-formats/ (accessed 2026-12-11).
[^ppa]: Python Packaging Authority, *Publishing package distribution releases using GitHub Actions CI/CD workflows*. https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/ (accessed 2026-12-11).
[^gomod]: The Go Authors, *Go Modules Reference*, and *go command*, install. https://go.dev/ref/mod (accessed 2026-12-11).
[^pypi]: PyPI, *Publishing to PyPI with a Trusted Publisher*, PyPI User Documentation. https://docs.pypi.org/trusted-publishers/ (accessed 2026-12-11).
[^ghrelease]: GitHub, *gh release create*, GitHub CLI manual. https://cli.github.com/manual/gh_release_create (accessed 2026-12-11).
[^verify]: GitHub, *gh attestation verify*, GitHub CLI manual. https://cli.github.com/manual/gh_attestation_verify (accessed 2026-12-11).
[^attest]: GitHub, *Artifact attestations*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/artifact-attestations (accessed 2026-12-11).
[^cosign]: Sigstore, *Signing Blobs*, Cosign documentation. https://docs.sigstore.dev/cosign/signing/signing_with_blobs/ (accessed 2026-12-11).
[^tap]: Homebrew, *How to Create and Maintain a Tap*, Homebrew Documentation. https://docs.brew.sh/How-to-Create-and-Maintain-a-Tap (accessed 2026-12-11).
[^formula]: Homebrew, *Formula Cookbook*, Homebrew Documentation. https://docs.brew.sh/Formula-Cookbook (accessed 2026-12-11).
