---
title: "Portable Scripts: POSIX and Bash"
summary: "What POSIX sh guarantees, which Bash features fall outside it, how to choose the interpreter for a script, and how to check scripts before they ship."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/shell/write_script/SKILL.md
  - ../../../../skills/engineering/languages/shell/setup_dev_machine/SKILL.md
external: []
last_verified: 2026-12-11
---

# Portable Scripts: POSIX and Bash

> **In short:** Decide up front which shell a script is for. A `#!/bin/sh` script should use only POSIX features, because `/bin/sh` is a different program on different systems. A script that wants arrays, `[[ ]]` or process substitution should say `bash` in its first line and may then use Bash features, but must still check which Bash version it will meet. Check either kind with `-n`, and with ShellCheck if it is available.

"Shell script" covers several languages. POSIX defines a standard shell command language; Bash, a superset of it, adds features of its own.[^posix][^bash] macOS now uses zsh as the default login and interactive shell, which is a third dialect that matters for typing, not for scripts that name their interpreter.[^zsh]

## What `/bin/sh` is

`/bin/sh` is whatever the system links there. Debian's policy names bash, dash and ksh as the most common shells users may wish to use as `/bin/sh`.[^debian] A script that works only because `sh` happened to be Bash breaks the day it runs on another one.

Debian's policy is a useful written baseline. Scripts that start with `#!/bin/sh` may assume the shell implements the POSIX.1-2017 Shell Command Language plus a few extras: `echo -n` not printing a newline, `test` supporting `-a` and `-o`, and `local` for scoped variables in functions. It also says every script should use `set -e` or check the exit status of every command.[^debian] The `local` keyword is the telling one: even a baseline written for portability needed to add it to what POSIX provides.

## Bashisms and their POSIX forms

| Bash feature | Where documented | POSIX replacement |
|---|---|---|
| `[[ expr ]]`, which does no word splitting or filename expansion inside[^bash] | Bash only | `[ ... ]` with quoted variables; `case` for patterns |
| Arrays | Bash only | Positional parameters (`set --`, `"$@"`), or one item per line |
| `${var^^}`, `${var//a/b}` | Bash only | `tr`, `sed`, or `case` |
| `<(command)` process substitution | Bash only | A temporary file or a pipe |
| `local` | Not in POSIX, though Debian policy lets `/bin/sh` scripts assume it[^debian] | Name variables with a function prefix, or run the body in a subshell |
| `function name { ... }` | Bash/ksh | `name() { ... }` |
| `echo -e`, `echo -n` | Varies by shell | `printf` |
| `source file` | Bash | `. ./file` |
| `==` inside `[ ]` | Bash | `=` |

The same logic in portable form:

<!-- check: run -->
```sh
#!/bin/sh
name="release-1.2"

case $name in
    release-*) echo "release branch" ;;
    *) echo "other" ;;
esac

x=1 y=
if [ -n "$x" ] && [ -z "$y" ]; then echo "x set, y empty"; fi

printf '%s\n' "$name" | tr 'a-z-' 'A-Z_'

set -- one "two words" three
for item in "$@"; do printf '[%s]\n' "$item"; done
```

<!-- check: output -->
```text
release branch
x set, y empty
RELEASE_1.2
[one]
[two words]
[three]
```

Positional parameters are the only portable array, and they are replaced by `set --`, so they work for one list at a time, inside one function or script.

## Picking the interpreter

- **Portable and small, run by init systems, containers and CI:** `#!/bin/sh`, POSIX only.
- **Anything with arrays, associative arrays, `[[ ]]` or `pipefail` handled by a version you control:** `#!/usr/bin/env bash`. The Bash Reference Manual current at the time of writing is for version 5.3.[^bash] A script that uses recent features should check `BASH_VERSION` and say what it needs.
- **More than about a page of logic, structured data, or tricky error handling:** use Python or Go. A Go or Python program is a binary or a file with a known interpreter version. See [Python Command-Line Programs](../python/command_line_programs.md) and [Go Building Binaries](../go/building_binaries.md).

`env` in the shebang finds `bash` on the search path, which matters where Bash is installed outside `/bin`, but it also means the script uses whichever `bash` comes first for that user.

## Checking scripts

- `sh -n script` or `bash -n script` parses the script and runs nothing.[^bashset]
- `sh -x script` or `set -x` traces the commands as they run.[^bashset]
- **ShellCheck** is a static analysis tool for shell scripts.[^shellcheck] It flags unquoted variables, bashisms in `#!/bin/sh` scripts, and many other mistakes. Run it in CI.
- **Test on the target shell.** If a script claims `/bin/sh`, run it with `dash` where you can get it, not only with the Bash that happens to be your `sh`.
- **Fixtures.** For anything that deletes or overwrites, test in a directory made with `mktemp -d`.

## Traps

- **`set -e` is not a guarantee.** See [The Shell Language and Quoting](shell_language_and_quoting.md).
- **A Bash-only script with `#!/bin/sh`** works until `sh` is not Bash. Name the interpreter you wrote for.
- **Different tool versions.** `sed`, `grep`, `date`, `xargs` and `find` have GNU and BSD variants that differ in options. Stick to the POSIX options in the utilities' specifications where you can. See [Pipelines and Text Tools](pipelines_and_text_tools.md).
- **Windows.** Native Windows has no POSIX shell; scripts there run under WSL or Git Bash, or are rewritten in a language that runs everywhere.
- **Scripts that outgrow themselves.** Mixing business logic, argument parsing and error handling in shell is the usual way a script becomes a liability. Rewrite it in a general-purpose language at that point.

## References

[^posix]: The Open Group, *The Open Group Base Specifications Issue 8 (POSIX.1-2024)*, Shell Command Language. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html (accessed 2026-12-11).
[^bash]: Chet Ramey, *Bash Reference Manual*, Edition 5.3. https://www.gnu.org/software/bash/manual/bash.html (accessed 2026-12-11).
[^bashset]: Chet Ramey, *Bash Reference Manual*, Edition 5.3, The Set Builtin. https://www.gnu.org/software/bash/manual/bash.html (accessed 2026-12-11).
[^zsh]: Apple, *Use zsh as the default shell on Mac*, Apple Support. https://support.apple.com/en-us/102360 (accessed 2026-12-11).
[^debian]: The Debian Project, *Debian Policy Manual*, chapter 10, Files, section Scripts. https://www.debian.org/doc/debian-policy/ch-files.html (accessed 2026-12-11).
[^shellcheck]: Vidar Holen, *ShellCheck*, GitHub. https://github.com/koalaman/shellcheck (accessed 2026-12-11).
