---
title: Build Automation
summary: Why every project benefits from a one-command build, what makes a build trustworthy (idempotence, check modes, failure handling), and how to choose the tool.
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/build_automation/SKILL.md
external: []
last_verified: 2026-12-06
---

# Build Automation

> **In short:** One command should take a fresh checkout to a built (and, where relevant, deployed) project. A trustworthy build is idempotent (running it twice changes nothing the second time), has a check mode that reports drift without changing anything, and fails loudly on what matters while tolerating flaky outside services. What it *does* depends on what's being built; cache busting, packing and data fetching are examples of steps, not the whole topic.

## One command

Martin Fowler's description of continuous integration sets the bar: "anyone should be able to bring in a clean machine, check the sources out of the repository, issue a single command, and have a running system on their own environment." Manual steps are "a waste of time and a breeding ground for mistakes."[^fowler] The same holds for a one-person project: the build you run every few months is the one whose steps you've forgotten.

What the command does varies with the project:

| Project | Typical steps |
|---|---|
| Static site | Fetch data, generate files, pack or minify, cache-bust asset URLs, verify |
| Library | Lint, test, build the package, check metadata |
| Application | Install dependencies, compile, test, bundle, deploy |
| Documents or media | Render, convert formats, check links, publish |

[Cache Busting Strategies](../web/cache_busting_strategies.md) covers one such step in depth.

## Properties of a trustworthy build

**Idempotent.** Running the build again on unchanged inputs should change nothing. Make is built on this idea: when a program is rebuilt, "each changed C source file must be recompiled", and only then is everything relinked; unchanged work is reused.[^make-intro] A script gets the same property by computing outputs from content (for example content hashes) and writing files only when the result differs. Idempotence is what makes "just run the build" safe advice.

**A check mode.** It helps to ask "is anything stale?" without changing anything. Make has this built in: `make -q` "silently check[s] whether the targets are up to date, but do[es] not execute recipes"; its exit status is 0 if everything is up to date, 1 if something needs updating, and 2 on an error.[^make-q] Ansible's check mode works the same way at a larger scale: it "runs without making any changes" and reports "the changes [it] would have made".[^ansible] A `--check` flag on a build script gives a commit hook or CI job the same question to ask.

**Fast.** "Nothing sucks the blood of Continuous Integration more than a build that takes a long time"; Fowler cites the XP guideline of a ten-minute build.[^fowler] A fast mode that skips slow or network-dependent steps keeps the everyday loop quick, and the full build still runs before release.

**Fails in the right places.** In a shell script, `set -e` makes the shell exit "when any command fails", `set -u` makes expanding an unset variable an error, and `pipefail` derives a pipeline's status "from the exit statuses of all of the commands in the pipeline, not just the last".[^posix-set] These make silent failures loud. `-e` has deliberate exceptions: it's ignored for commands tested by `if`, `while` or `until`, and for every command of an `&&`/`||` list except the last,[^posix-set] so a check written as `test -f x && do_thing` won't stop the script. But not every failure should stop the build: a step that fetches third-party data can fail for reasons outside the project's control. A useful split:

- **Hard failure:** anything that produces the shipped result (generation, packing, verification).
- **Soft failure:** calls to outside services. Warn, keep the last good output, and carry on.

**Checks its own output.** Ending with sanity checks (generated code parses, embedded data is present, outputs are newer than their sources) catches mistakes that every individual step missed. Fowler's line on tests applies: "99.9% green is still red."[^fowler]

**Checks prerequisites first.** A build that needs a virtual environment, a browser binary or a CLI tool should say exactly what's missing and the command to fix it, before doing any work.

## Choosing the tool

| Tool | Good for | Watch out for |
|---|---|---|
| Makefile | File-to-file steps where rebuilding only what changed matters; `-n` and `-q` for free | Tab-sensitive syntax; awkward for logic and data handling |
| Shell script | Running a sequence of commands with a few conditions | Error handling needs care (`set -euo pipefail`); string handling gets messy |
| Python (or another scripting language) | Steps with real logic: parsing, merging data, retries | Needs its own environment ([Python Virtual Environments](../languages/python/python_virtual_environments.md)) |
| A language's own build tool (npm scripts, Cargo, Gradle…) | Projects already in that ecosystem | Ties the build to that ecosystem |

A common pattern combines them: a thin entry point (a script or Makefile) that runs the steps in order, with the logic of each complex step in a scripting language.

## Reproducible is a stronger goal

A build is *reproducible* if, "given the same source code, build environment and build instructions," anyone can produce bit-for-bit identical artifacts.[^repro] That goes beyond idempotence (it rules out timestamps, unpinned dependencies and live data in the output), and it matters most for software others install. Pinning dependencies is the first step for any project.

## Further reading

- Martin Fowler, *Continuous Integration*: the case for automated, self-testing, fast builds.
- GNU Make manual: how Make decides what to rebuild.

## References

[^fowler]: Martin Fowler, "Continuous Integration", martinfowler.com, revised version published 2024-01-18. https://martinfowler.com/articles/continuousIntegration.html (accessed 2026-12-06).
[^make-intro]: GNU Make Manual, *An Introduction to Makefiles*. https://www.gnu.org/software/make/manual/html_node/Introduction.html (accessed 2026-12-08).
[^make-q]: GNU Make Manual, *Instead of Executing Recipes*. https://www.gnu.org/software/make/manual/html_node/Instead-of-Execution.html (accessed 2026-12-08).
[^ansible]: Ansible documentation, *Validating tasks: check mode and diff mode*. https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html (accessed 2026-12-06).
[^posix-set]: The Open Group Base Specifications Issue 8 (POSIX.1-2024), *Shell Command Language*, "set". https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html (accessed 2026-12-06). `pipefail` is new in this edition; bash has had it far longer.
[^repro]: Reproducible Builds, *Definitions*. https://reproducible-builds.org/docs/definition/ (accessed 2026-12-06).
