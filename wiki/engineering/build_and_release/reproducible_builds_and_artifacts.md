---
title: Reproducible Builds and Artifacts
summary: "What it means for a build to be reproducible, why timestamps, paths and ordering break it, how to check it with Go and Python examples, and how checksums, provenance and attestations let others trust an artifact."
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/cut_release/SKILL.md
external: []
last_verified: 2026-12-11
---

# Reproducible Builds and Artifacts

> **In short:** A build is reproducible if anyone with the same source, build environment and instructions can produce bit-for-bit identical artifacts. That lets others verify a binary was made from the source it claims. The usual enemies are timestamps, absolute paths, unordered file listings and unpinned tools. Even when you cannot get there, build once, record how, and publish checksums.

Why care? An artifact is what users run, but a repository is what they review. Unless the link between them can be checked, they trust the build machine. The Reproducible Builds project's definition is: a build is reproducible if, given the same source code, build environment and build instructions, any party can recreate bit-by-bit identical copies of all specified artifacts.[^def] Verification is by comparing hashes.[^def]

## What breaks it

Anything that varies between two runs and ends up in the output. The common sources:

- **Timestamps.** Build time recorded in a binary, or file modification times stored in an archive. The project advises avoiding recording the time of the build at all. If a date is needed, use one relevant to the source, since old software can always be built later.[^time]
- **Absolute paths.** The directory the build ran in, embedded in debug information or error messages.
- **File order.** A directory listing is not guaranteed to come back in the same order on every machine, so an archive built from it may differ.
- **User, group and permissions** stored in archives.
- **The environment.** Locale, time zone, environment variables, the compiler and linker versions, and installed libraries.
- **Randomness.** Embedded random identifiers, or unordered maps iterated while writing output.

The Go team's account of making Go toolchains reproducible shows how easily unintended inputs leak in: its post says it is very easy for them to leak into builds.[^gorebuild]

### SOURCE_DATE_EPOCH

When a build must record a date, take it from an agreed variable instead of the clock. `SOURCE_DATE_EPOCH` is a standardised environment variable that distributions can set centrally and build tools consume. It holds the last modification of something, usually the source, in seconds since the Unix epoch.[^sde] Set it from the commit time of the commit being built, for example `SOURCE_DATE_EPOCH=$(git log -1 --pretty=%ct)`.

## A reproducible Go build

For Go programs that don't need cgo, the Go team says a reproducible build is as simple as `CGO_ENABLED=0 go build -trimpath`. Disabling cgo removes the host C toolchain as a relevant input, and `-trimpath` removes the current directory from the output.[^gorebuild] This script builds the same program in two different directories, with and without `-trimpath`:

<!-- check: run -->
```sh
set -e
mk() {
  d=$(mktemp -d)
  cd "$d"
  printf 'module example.com/demo\n\ngo 1.27\n' > go.mod
  printf 'package main\n\nimport "fmt"\n\nfunc main() { fmt.Println("hi") }\n' > main.go
  CGO_ENABLED=0 go build "$@" -o demo . && shasum -a 256 demo | cut -c1-16
}
a=$(mk); b=$(mk)
echo "without -trimpath: $([ "$a" = "$b" ] && echo same || echo different)"
a=$(mk -trimpath); b=$(mk -trimpath)
echo "with -trimpath: $([ "$a" = "$b" ] && echo same || echo different)"
```

<!-- check: output -->
```text
without -trimpath: different
with -trimpath: same
```

The directory name leaks into the binary until `-trimpath` removes it. See [Building Go Binaries](../languages/go/building_binaries.md) for the rest of the build flags, and [Build Systems](../languages/c/build_systems.md) for the equivalent concerns in C.

## A reproducible archive

Archives cause many differences. This Python program builds a tar file twice after touching a file's modification time. Raw, the archives differ; after sorting the names and fixing time, owner and group, they match.

<!-- check: run -->
```python
import hashlib
import io
import os
import tarfile
import tempfile
import time


def build_archive(src_dir, normalise):
    """Return the bytes of a tar archive of src_dir."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        names = os.listdir(src_dir)
        if normalise:
            names.sort()  # directory order is not guaranteed
        for name in names:
            info = tar.gettarinfo(os.path.join(src_dir, name), arcname=name)
            if normalise:
                info.mtime = int(os.environ.get("SOURCE_DATE_EPOCH", "0"))
                info.uid = info.gid = 0
                info.uname = info.gname = ""
            with open(os.path.join(src_dir, name), "rb") as f:
                tar.addfile(info, f)
    return buf.getvalue()


def digest(data):
    return hashlib.sha256(data).hexdigest()[:12]


with tempfile.TemporaryDirectory() as d:
    for name in ("b.txt", "a.txt"):
        with open(os.path.join(d, name), "w") as f:
            f.write(name)

    first = digest(build_archive(d, normalise=False))
    time.sleep(1.1)
    os.utime(os.path.join(d, "a.txt"))  # same content, new modification time
    second = digest(build_archive(d, normalise=False))
    print("raw archives identical:", first == second)

    first = digest(build_archive(d, normalise=True))
    os.utime(os.path.join(d, "a.txt"), (time.time() + 5, time.time() + 5))
    second = digest(build_archive(d, normalise=True))
    print("normalised archives identical:", first == second)
```

<!-- check: output -->
```text
raw archives identical: False
normalised archives identical: True
```

Compressing adds its own variation, such as a timestamp in a gzip header, so check what your compressor records.

## Pin the inputs

You cannot reproduce a build whose inputs move. Pin dependencies with a lockfile, and make the tool versions part of the build definition. Go's `go.sum` records hashes of module content; after a download the go command computes a cryptographic hash and checks it against `go.sum`, and falls back to the public checksum database for a module not yet listed.[^gomod] `go mod verify` checks that downloaded dependencies in the module cache have not been modified since they were downloaded.[^gomod] Container base images and CI actions are inputs too; see [Containers and Images](../infrastructure/containers_and_images.md) and [GitHub Actions](github_actions.md).

## Build once, promote the artifact

Even without bit-for-bit reproducibility, a good habit gets most of the value: build the release artifact once, in CI, from a tagged commit, and promote that exact file through test, staging and production. Do not rebuild per environment, since the thing you tested would not be the thing you shipped. DORA makes the same point for CI: the packages built should be authoritative and used by all downstream processes, numbered and repeatable.[^dora]

## Checksums, provenance and attestations

A checksum published beside a download lets users detect corruption, and detect tampering if the checksum comes through a different channel than the file. It does not say who built the file or how.

**Provenance** answers that. In the SLSA framework, provenance describes what entity built the artifact, what process they used and what the inputs were.[^slsa] SLSA's build track has levels: L1 requires that provenance exists; L2 requires signed provenance generated by a hosted build platform, which addresses tampering after the build; L3 requires a hardened build platform, which addresses tampering during the build.[^slsabasics]

GitHub implements this as *artifact attestations*. GitHub states that artifact attestations by themselves provide SLSA v1.0 Build Level 2, and they can include a software bill of materials (SBOM).[^attest] A workflow with `id-token: write` and `attestations: write` permissions can use `actions/attest` with a path to the artifact, which by default generates a SLSA build provenance attestation.[^attestaction] Consumers check it with `gh attestation verify`.[^attest] Publish attestations for what people will run or download: binaries, packages and manifests with hashes.[^attest]

Attestations are signed using short-lived identity from the CI system. Sigstore's identity-based, or keyless, signing works the same way; see [Packaging and Distribution](packaging_and_distribution.md).

A reproducible build and an attestation are different assurances. Reproducibility lets anyone re-derive the artifact; an attestation lets them check that a trusted builder produced it. Together they are stronger than either. See also [Software Supply Chain](../secure_coding/software_supply_chain.md).

## Traps

- **It builds the same on my machine.** Check on another machine and in another directory; that is where path leaks show.
- **Reproducible but wrong.** Identical bytes from the wrong source prove nothing. Tie the build to a tagged commit.
- **Build date in the version string.** It breaks reproducibility and tells users little. Use the commit or `SOURCE_DATE_EPOCH`.
- **Unpinned tools in CI.** A new compiler release changes your output without any code change.
- **cgo and system libraries.** Go says if your program needs cgo, you must arrange for a specific host C toolchain, such as by building in a pinned container image.[^gorebuild]

## References

[^def]: Reproducible Builds project, *Definitions*. https://reproducible-builds.org/docs/definition/ (accessed 2026-12-11).
[^time]: Reproducible Builds project, *Timestamps*. https://reproducible-builds.org/docs/timestamps/ (accessed 2026-12-11).
[^sde]: Reproducible Builds project, *SOURCE_DATE_EPOCH*. https://reproducible-builds.org/docs/source-date-epoch/ (accessed 2026-12-11).
[^gorebuild]: Russ Cox, *Perfectly Reproducible, Verified Go Toolchains*, The Go Blog. https://go.dev/blog/rebuild (accessed 2026-12-11).
[^gomod]: The Go Authors, *Go Modules Reference*, sections go mod verify and Authenticating modules. https://go.dev/ref/mod (accessed 2026-12-11).
[^dora]: DORA, *Capabilities: Continuous integration*. https://dora.dev/capabilities/continuous-integration/ (accessed 2026-12-11).
[^slsa]: SLSA project, *SLSA: Security levels*, version 1.0. https://slsa.dev/spec/v1.0/levels (accessed 2026-12-11).
[^slsabasics]: SLSA project, *SLSA: Build Track Basics*, version 1.2. https://slsa.dev/spec/v1.2/build-track-basics (accessed 2026-12-11).
[^attest]: GitHub, *Artifact attestations*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/artifact-attestations (accessed 2026-12-11).
[^attestaction]: GitHub, *actions/attest*, README. https://github.com/actions/attest (accessed 2026-12-11).
