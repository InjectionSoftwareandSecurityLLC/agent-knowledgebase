---
title: Software Supply Chain
summary: How to keep other people's code and your own build pipeline from becoming the way in, covering lockfiles and pinning, checksums, install scripts, typosquatting, vulnerability scanning, SBOMs, SLSA provenance and signing.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/manage_dependencies/SKILL.md
external: []
last_verified: 2026-12-11
---

# Software Supply Chain

> **In short:** Your software is mostly code you did not write, built by tools you did not write. Make what goes into a build deterministic (lockfiles and hashes), make changes to it deliberate (reviewed updates, install scripts off), know what you ship (an inventory and vulnerability scanning), and make it provable where a build came from (provenance and signatures).

OWASP's 2025 Top 10 added *Software Supply Chain Failures* as its own category, A03.[^a03] The category covers dependencies, build systems and distribution, and the guidance is that the CI/CD pipeline should not be less secure than the systems it builds and deploys.[^a03]

## Make builds deterministic

A **lockfile** records the exact version, and ideally a hash, of every dependency, so that two builds of the same commit use the same code. Without one, a build can pick up whatever was published a minute ago.

| Ecosystem | What fixes the inputs | Install command that obeys it |
|---|---|---|
| Go | `go.mod` (versions) and `go.sum` (hashes) | `go build` itself fails if `go.mod` is incomplete[^gosc] |
| Python | A requirements file with pinned versions and `--hash` entries | `pip install --require-hashes -r requirements.txt`[^pip] |
| npm | `package-lock.json` | `npm ci`[^npmci] |

**Go** is the most automatic. Since Go 1.16, build commands fail if `go.mod` is incomplete, and only `go get` and `go mod tidy` change it, so changes to the dependency tree arrive as reviewable diffs. A dependency's own dependencies are taken at the versions its `go.mod` states, not the latest ones (minimal version selection). `go.sum` records hashes, and the Go checksum database, a global append-only log, makes it impossible to serve one user a different copy of a module version than everyone else.[^gosc] `go mod verify` checks that downloaded modules in the cache have not been modified since download.[^gomod]

**pip** by default performs no checks against remote tampering. Hash-checking mode, switched on by any `--hash` in a requirements file or by `--require-hashes`, is all-or-nothing: every requirement and every dependency must be pinned and hashed. Adding `--only-binary :all:` refuses source distributions, which would run arbitrary build code.[^pip]

**npm ci** installs exactly what the lockfile says and exits with an error if `package.json` and the lockfile disagree, instead of updating the lockfile; it never writes to either.[^npmci] OWASP points out that plain `npm install` and `yarn install` quietly compensate for such inconsistencies, which defeats the lockfile.[^npmsec]

<!-- check: skip: command lines for tools not run here, shown for the flags -->
```sh
go mod verify
pip install --require-hashes --only-binary :all: -r requirements.txt
npm ci --ignore-scripts
```

## Install-time code and look-alike names

Installing a package can run code. The npm security sheet recommends installing with `--ignore-scripts` (or `ignore-scripts=true` in `.npmrc`), vetting packages, and holding off on adopting brand-new versions so the ecosystem has time to notice a bad one.[^npmsec]

**Typosquatting** is publishing a malicious package under a name close to a popular one; OWASP notes cases on npm and says similar attacks have been seen on PyPI.[^npmsec] **Slopsquatting** is the AI-era variant: an assistant suggests a package name that does not exist, an attacker registers it, and a developer installs it unchecked.[^npmsec] Before adding a dependency, confirm it exists, has a real repository with real history, and has a plausible number of downloads and age.[^npmsec]

## Know what you ship

OWASP's prevention list for A03 asks for a centrally generated software bill of materials (SBOM), tracking transitive dependencies, removing unused ones, continuous monitoring of CVE, NVD and OSV sources, and obtaining components only from official sources over secure links, preferring signed packages.[^a03]

An SBOM is a machine-readable inventory of components. SPDX is an open standard for exchanging SBOM information;[^spdx] CycloneDX is another format.[^cdx] Which one you emit matters less than emitting one per release and storing it next to the artifact.

For Go, `govulncheck` reads the Go vulnerability database (entries in the OSV format) and reports only vulnerabilities your code actually reaches, by looking at which vulnerable functions it transitively calls.[^vuln] That makes its report short enough to act on.

### Perspectives: update quickly, or wait?

OWASP's guidance contains both pulls. The Top 10 asks for a patch-management process, to "[d]eliberately choose which version of a dependency you use and upgrade only when there is need", and for staged rollouts so that a compromised vendor does not hit every system at once.[^a03] The npm sheet says to hold off on upgrading immediately to new versions.[^npmsec] Against that, known vulnerabilities in old versions are exactly what A03's monitoring is for. A workable balance, which is a judgement and not a rule from these sources: take security fixes promptly after reviewing the diff, take feature upgrades on a schedule, and never auto-merge unreviewed updates to a lockfile.

## Prove where it came from

**SLSA** (Supply-chain Levels for Software Artifacts) defines build levels. In v1.2, the Build track has Build L1 (provenance exists, which helps prevent mistakes but is trivial to bypass or forge), L2 (signed provenance generated by a hosted build platform, which addresses tampering after the build) and L3 (a hardened build platform, addressing tampering during the build). Version 1.2 also adds a Source track.[^slsa]

**Sigstore** signs without long-lived keys. The client generates a key pair, asks the Fulcio certificate authority for a short-lived certificate bound to an OpenID Connect identity (for a CI job, its workflow identity), signs, and records the digest, signature and certificate in the Rekor transparency log; the private key is discarded after one use.[^sigstore] Verifying then checks the identity and issuer, not a key you must distribute:[^cosign]

<!-- check: skip: cosign is not installed here; flags taken from the Sigstore documentation -->
```sh
cosign verify-blob app.tar.gz --bundle app.sigstore.json \
  --certificate-identity=release-bot@example.com \
  --certificate-oidc-issuer=https://accounts.example.com
```

Go gets part of this for free: the checksum database means a module version cannot differ between users.[^gosc]

## Traps that really bite

- **Unpinned build tools.** `go run tool@latest`, `curl | sh` and a floating CI image tag are dependencies too. Go resolves `@latest` once but then pins the tool's dependencies via its `go.mod`.[^gosc]
- **Lockfile in `.gitignore`.** Then nothing is locked.
- **Updating the lockfile in CI.** Only reviewed commits should change what builds consume.
- **Pipeline credentials.** Long-lived publishing tokens are a target; npm's trusted publishing replaces them with short-lived workflow-specific ones.[^npmsec] See [secrets management](secrets_management.md).
- **Counting scans as safety.** A vulnerability scanner knows only reported issues.

**Defending it in operation:** [Supply Chain Integrity](../../defensive_security/devsecops/supply_chain_integrity.md) (Defensive Security).

## References

[^a03]: OWASP Top 10 Team, *A03:2025 Software Supply Chain Failures*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A03_2025-Software_Supply_Chain_Failures/ (accessed 2026-12-11).
[^gosc]: Filippo Valsorda, *How Go Mitigates Supply Chain Attacks*, The Go Blog, 31 March 2022. https://go.dev/blog/supply-chain (accessed 2026-12-11).
[^gomod]: The Go Authors, *Go Modules Reference*, go mod verify. https://go.dev/ref/mod (accessed 2026-12-11).
[^pip]: The pip developers, *Secure installs*, pip documentation. https://pip.pypa.io/en/stable/topics/secure-installs/ (accessed 2026-12-11).
[^npmci]: npm, Inc., *npm-ci*, npm CLI documentation. https://docs.npmjs.com/cli/v11/commands/npm-ci (accessed 2026-12-11).
[^npmsec]: OWASP Cheat Sheet Series Team, *NPM Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/NPM_Security_Cheat_Sheet.html (accessed 2026-12-11).
[^spdx]: SPDX Project, *SPDX Overview*. https://spdx.dev/about/overview/ (accessed 2026-12-11).
[^cdx]: OWASP Foundation, *CycloneDX Specification Overview*. https://cyclonedx.org/specification/overview/ (accessed 2026-12-11).
[^vuln]: The Go Authors, *Go Vulnerability Management*. https://go.dev/doc/security/vuln/ (accessed 2026-12-11).
[^slsa]: OpenSSF SLSA project, *SLSA v1.2: Build: Track Basics*. https://slsa.dev/spec/v1.2/build-track-basics (accessed 2026-12-11).
[^sigstore]: Sigstore, *Sigstore overview*, Sigstore documentation. https://docs.sigstore.dev/about/overview/ (accessed 2026-12-11).
[^cosign]: Sigstore, *Verifying signatures*, Cosign documentation. https://docs.sigstore.dev/cosign/verifying/verify/ (accessed 2026-12-11).
