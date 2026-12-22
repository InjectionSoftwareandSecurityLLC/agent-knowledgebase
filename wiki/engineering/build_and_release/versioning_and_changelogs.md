---
title: Versioning and Changelogs
summary: "How version numbers carry meaning (Semantic Versioning, Go and Python conventions, calendar versions), what a version tag promises, and how to keep a changelog people can use."
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/cut_release/SKILL.md
external: []
last_verified: 2026-12-11
---

# Versioning and Changelogs

> **In short:** A version number is a promise to the people who depend on you. Semantic Versioning ties the number to compatibility: a breaking change bumps the major, a compatible feature the minor, a fix the patch. A released version never changes. A changelog tells users what changed, in words, for each version.

A version names one exact state of your software so that others can depend on it, reproduce a bug against it, and decide when to upgrade. Without a convention, a number tells nobody anything.

## Semantic Versioning

SemVer 2.0.0 is the most widely used convention. A version has the form `X.Y.Z` of non-negative integers with no leading zeroes: major, minor, patch.[^semver] The rules, in the specification's own terms:[^semver]

- The patch number is incremented for backward-compatible bug fixes only.
- The minor number is incremented for new backward-compatible functionality, and it must be incremented if public API functionality is marked as deprecated. The patch resets to 0.
- The major number is incremented for any backward-incompatible change to the public API. Minor and patch reset to 0.
- Version `0.y.z` is for initial development: anything may change at any time, and the public API should not be considered stable.
- Once a versioned package has been released, the contents of that version "MUST NOT be modified", and any modification must be released as a new version.
- A pre-release is marked by a hyphen and dot-separated identifiers (`1.0.0-alpha.1`), and has lower precedence than the associated normal version. Build metadata follows a plus sign (`1.0.0+001`) and is ignored when determining precedence.

SemVer starts with a requirement that is easy to miss: software using it must declare a public API, precise and comprehensive.[^semver] "Breaking" is defined against that API. If you never said what the API is, nobody can tell whether a change broke it.

Precedence is compared field by field, left to right, numerically for numbers. Numeric identifiers in a pre-release rank lower than alphanumeric ones, and a longer set of pre-release fields ranks higher when the earlier ones match.[^semver] Sorting by plain text gets this wrong: `1.10.0` sorts before `1.9.0` as text. This small implementation shows the ordering the specification defines:

<!-- check: run -->
```python
import re
from functools import cmp_to_key

SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)


def key_parts(v):
    m = SEMVER.match(v)
    if not m:
        raise ValueError(f"not a SemVer 2.0.0 version: {v}")
    major, minor, patch, pre = m.groups()
    return (int(major), int(minor), int(patch)), (pre.split(".") if pre else None)


def compare(a, b):
    (na, pa), (nb, pb) = key_parts(a), key_parts(b)  # build metadata is ignored
    if na != nb:
        return -1 if na < nb else 1
    if pa is None and pb is None:
        return 0
    if pa is None:  # a release outranks its own pre-releases
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        if x == y:
            continue
        if x.isdigit() and y.isdigit():
            return -1 if int(x) < int(y) else 1
        if x.isdigit() != y.isdigit():
            return -1 if x.isdigit() else 1  # numeric identifiers rank lower
        return -1 if x < y else 1
    return (len(pa) > len(pb)) - (len(pa) < len(pb))


versions = ["1.0.0", "1.0.0-rc.1", "1.0.0-beta.11", "1.0.0-beta.2",
            "1.0.0-alpha", "1.0.0-alpha.1", "0.9.9", "1.10.0", "1.2.0+build.7"]
print(*sorted(versions, key=cmp_to_key(compare)), sep="\n")
print(compare("1.0.0+a", "1.0.0+b"))
```

<!-- check: output -->
```text
0.9.9
1.0.0-alpha
1.0.0-alpha.1
1.0.0-beta.2
1.0.0-beta.11
1.0.0-rc.1
1.0.0
1.2.0+build.7
1.10.0
0
```

The final `0` shows two versions that differ only in build metadata compare as equal.

## Versions in the ecosystems

**Go.** Module versions start with `v` followed by a semantic version, and pre-release versions sort before the release they precede.[^gomod] The Go documentation maps the stages: `v0.x.x` signals a module still in development with no stability guarantees; a major bump signals incompatible API changes; minor and patch releases guarantee compatibility. Going past `v1` also changes the module path: a `v2` module declares `module example.com/mymodule/v2`, which makes it a new module with a separate history, so importers must update their import paths.[^gover] See [Go Modules and Project Layout](../languages/go/modules_and_project_layout.md). A version is a Git tag on the commit, such as `v1.4.2`.

**Python.** Version identifiers follow PEP 440, with the public form `[N!]N(.N)*[{a|b|rc}N][.postN][.devN]`.[^pep440] That scheme is not SemVer's: a pre-release is written `1.0.0rc1`, and PEP 440 says semantic versions containing a hyphen (pre-releases) or a plus sign (builds) are not compatible with it and not permitted in the public version field. It does say the major.minor.patch aspects are fully compatible and that following them is encouraged.[^pep440] So the same release is `1.0.0-rc.1` in a Go tag and `1.0.0rc1` on PyPI. See [Python Packaging and Project Layout](../languages/python/packaging_and_project_layout.md).

## Calendar versioning

CalVer is a versioning convention based on the project's release calendar.[^calver] Its site defines components such as `YYYY` (full year), `YY` (short year), `M` (short month) and `0M` (zero-padded month), and shows real schemes like `YY.0M`.[^calver] Calendar versions suit projects that ship on a schedule and where "how old is this" matters more than "is it compatible", such as operating systems and tools. They tell you nothing about compatibility, so if you use one, document your compatibility policy elsewhere.

## Choosing

- **A library others compile or import against:** SemVer, or the ecosystem's convention (Go modules, PEP 440). Users need to know whether an upgrade can break them.
- **An application or service nobody imports:** the number is for humans and support. Any scheme works; a build or commit identifier is often more useful than a bump policy.
- **A project that ships on a calendar:** CalVer.

SemVer is judgement-heavy. The hard part is deciding what counts as breaking, since changes in behaviour, performance or error messages can break a user's code without touching the declared API. When unsure, treat it as breaking.

## Tags

A version is released by tagging a commit. Use annotated tags (`git tag -a v1.4.2 -m "Release 1.4.2"`), which are full objects with tagger, date and message, as described in [Git Internals](../practices/git_internals.md). Never move or reuse a tag for a published version; SemVer says a released version must not be modified, and package proxies and caches may already hold the old content.

## Changelogs

A changelog is a curated, chronologically ordered list of notable changes for each version.[^kac] The Keep a Changelog convention gives its guiding principles: changelogs are for humans, not machines; there should be an entry for every version; group the same types of change; make versions and sections linkable; put the latest version first; show each release date; and say whether you follow Semantic Versioning.[^kac] Its standard change types are Added, Changed, Deprecated, Removed, Fixed and Security, and it recommends an Unreleased section at the top that you move into a new version at release time.[^kac]

```markdown
## [Unreleased]

## [1.4.0] - 2026-12-11
### Added
- `--json` flag on `list`.
### Deprecated
- `--format=csv`; use `--json` and convert.
### Fixed
- `list` no longer panics on an empty store.
```

Dates in `YYYY-MM-DD` form sort from the largest unit to the smallest and are unambiguous across regions.[^kac] The same source says commit log diffs make bad changelogs, since they are full of noise, and that you should list deprecations, removals and breaking changes if you do nothing else.[^kac]

### Generated or written?

**Written by hand** reads better and is written for users. **Generated from commits** is cheaper and consistent if the commits are disciplined. The Conventional Commits convention supports the second: a commit's type `fix` correlates with a SemVer patch, `feat` with a minor, and a `BREAKING CHANGE:` footer or a `!` after the type with a major.[^cc] Tooling can then propose the next version and draft a changelog. The cost is that every contributor must follow the format, and the generated text is still commit-shaped, not user-shaped. A common compromise is to generate a draft and edit it. Keep a Changelog's own FAQ also notes that a host's release notes are not portable in the way a file in the repository is.[^kac]

## Traps

- **Calling a breaking change a patch.** The next user to upgrade finds out.
- **Never leaving 0.x.** Staying at `0.y.z` for years while everyone depends on you removes the signal the major number exists to give.
- **Re-tagging.** Moving `v1.4.2` after publishing means two people have different `v1.4.2`.
- **Deprecation without a path.** Mark deprecated in a minor release, say what to use instead, and remove only in a later major.
- **Version drift between files.** Keep the version in one place and derive the rest, or check them in CI.

## References

[^semver]: Tom Preston-Werner, *Semantic Versioning 2.0.0*. https://semver.org/ (accessed 2026-12-11).
[^gomod]: The Go Authors, *Go Modules Reference*, section Versions. https://go.dev/ref/mod (accessed 2026-12-11).
[^gover]: The Go Authors, *Module version numbering*. https://go.dev/doc/modules/version-numbers (accessed 2026-12-11).
[^pep440]: PEP 440, *Version Identification and Dependency Specification*. https://peps.python.org/pep-0440/ (accessed 2026-12-11).
[^calver]: *Calendar Versioning*, CalVer. https://calver.org/ (accessed 2026-12-11).
[^kac]: Olivier Lacan, *Keep a Changelog 1.1.0*. https://keepachangelog.com/en/1.1.0/ (accessed 2026-12-11).
[^cc]: *Conventional Commits 1.0.0*. https://www.conventionalcommits.org/en/v1.0.0/ (accessed 2026-12-11).
