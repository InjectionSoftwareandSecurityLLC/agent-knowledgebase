---
title: Make as a Task Runner
summary: "How make decides what to run, the rules for targets, prerequisites and recipes, phony targets, the recipe-per-shell and dollar-sign traps, and when a Makefile is the right front door for a project."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/shell/write_script/SKILL.md
external: []
last_verified: 2026-12-11
---

# Make as a Task Runner

> **In short:** `make` runs named recipes, and it re-runs a recipe only when a file it depends on has changed. That makes it a build tool, and because every project has a few commands worth naming (`build`, `test`, `clean`), it also works as a uniform front door: `make test` means the same thing whatever the project is written in. Mark non-file targets `.PHONY`, remember that each recipe line is its own shell, and keep logic out of the Makefile.

The GNU make manual describes the tool as controlling the generation of executables and other non-source files of a program from its source files.[^home] A Makefile is a list of rules:

```text
target: prerequisites
<TAB>recipe
```

A target is usually the name of a file to produce. A prerequisite is a file used as input to create it. make compares modification times, and runs the recipe only if the target is missing or older than a prerequisite.[^gnu]

## A small Makefile

<!-- check: skip: no checker for Makefiles -->
```make
.POSIX:
.PHONY: all build test clean

all: build test

build: bin/app

bin/app: main.c
	mkdir -p bin
	cc -Wall -Wextra -o $@ main.c

test: bin/app
	./bin/app | grep -q hello

clean:
	rm -rf bin
```

Running `make` runs the first target, `all`; the manual calls that the default goal.[^gnu] `$@` is an automatic variable holding the target's name. `make -n` prints the recipes without running them.[^gnu] This Makefile was run with make 3.81 and a C compiler and builds and tests a small program.

## Rules that matter

- **Recipes need a tab.** Each line in a recipe must start with a tab, or with the value of `.RECIPEPREFIX`.[^gnu] An editor that converts tabs to spaces breaks a Makefile.
- **Phony targets.** A phony target is one that is not really the name of a file. It is just a name for a recipe, and declaring it with `.PHONY` avoids a conflict with a file of the same name and improves performance.[^gnu] Without `.PHONY: clean`, a file named `clean` in the directory means `make clean` does nothing. POSIX also defines `.PHONY`.[^posix]
- **Each recipe line is its own shell.** The manual describes the `.ONESHELL` special target as giving all lines of the recipe to a single invocation of the shell rather than each line being invoked separately, which means separate invocations are the default.[^gnu] So `cd dir` on one line does not affect the next line. Join them: `cd dir && make`. Or use a backslash continuation.
- **The shell is `/bin/sh`.** The manual says recipes are interpreted by `/bin/sh` unless the makefile specifies otherwise.[^gnu] Write POSIX shell in recipes, not Bash. See [Portable Scripts: POSIX and Bash](portable_scripts_posix_and_bash.md).
- **Dollar signs.** make uses `$` for its own variables, so a literal dollar sign must be written `$$`.[^gnu] A shell variable in a recipe is therefore `$$name`.
- **`.POSIX:`** as the first line puts make in POSIX-conforming mode, in which recipes are invoked as if the shell had been passed the `-e` flag, so the first failing command fails the recipe.[^gnu]

## Variables and flags

`CC ?= cc` and `CFLAGS ?= -Wall -Wextra` give defaults that the caller can override with `make CC=clang`. Keep flags in variables so one change reaches every rule. `make -j N` runs recipes in parallel; the manual has a section on parallel execution and its output.[^gnu] A Makefile that works with `-j` states its dependencies completely: a rule that uses a file must list it.

## When make fits, and when it doesn't

make is a good front door in these cases:

- The project needs a few memorable verbs (`build`, `test`, `lint`, `clean`, `release`) across any language.
- C and C++ builds, where make's file-level dependency tracking is the point. See [Build Systems](../c/build_systems.md).
- A project that wants one entry point shared by developers and CI. See [Build Automation](../../build_and_release/build_automation.md).

It is a poor fit when:

- Tasks need real data handling, arguments with defaults, or branching logic. Move that into a script and call it from a one-line recipe.
- The language already has an authoritative build tool (Cargo, `go build`). A Makefile there should be a thin alias for the tool's own commands.
- The team works on native Windows without a POSIX environment.

## Traps

- **Different makes differ.** GNU make has features such as `.ONESHELL` and pattern rules that other implementations may lack, and the make supplied by an operating system can be old. Check `make --version` before using a GNU-only feature, and say which make a project needs.
- **Stale builds from missing prerequisites.** If a header changes and the Makefile does not list it, nothing rebuilds. For C and C++, have the compiler generate dependency files.
- **Spaces in file names** break make's word-based rules; avoid them in a project.
- **Secrets in recipes** are echoed to the terminal and CI logs. Do not put secrets on command lines at all. See [Secrets Management](../../secure_coding/secrets_management.md).

## References

[^gnu]: Free Software Foundation, *GNU Make Manual*, Edition 0.77 for GNU make 4.4.1, sections on Rules, Phony Targets, Recipe Execution, Special Targets and Parallel Execution. https://www.gnu.org/software/make/manual/make.html (accessed 2026-12-11).
[^home]: Free Software Foundation, *Make*, GNU Project. https://www.gnu.org/software/make/ (accessed 2026-12-11).
[^posix]: The Open Group, *make*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/make.html (accessed 2026-12-11).
