---
name: write_script
description: >
  Write a shell script that fails loudly and quotes correctly, or decide that
  the job belongs in Python or Go instead. Use whenever a shell script or a
  Makefile recipe is written, changed or reviewed.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/shell/shell_language_and_quoting.md
  - ../../../../../wiki/engineering/languages/shell/pipelines_and_text_tools.md
  - ../../../../../wiki/engineering/languages/shell/portable_scripts_posix_and_bash.md
  - ../../../../../wiki/engineering/languages/shell/make_as_a_task_runner.md
external: []
---

# Write a Shell Script

**Use this when:** a shell script, a one-line `sh -c`, or a Makefile recipe is being written or edited. Scope: universal, but an existing script's interpreter and style win.

## Rules
- **Pick the interpreter first and name it on line 1:** `#!/bin/sh` for POSIX-only scripts, `#!/usr/bin/env bash` when arrays, `[[ ]]` or `pipefail` are used. A script with no shebang is not finished. `chmod +x` it.
- **Fail loudly:** start with `set -eu`; add `set -o pipefail` in Bash scripts. `set -e` is a net, not a guarantee: check commands whose failure matters.
- **Quote every expansion:** `"$var"`, `"$(cmd)"`, `"$@"`. Unquoted is allowed only where splitting is the intent, with a comment.
- **File names:** `--` before user-supplied names (`rm -- "$f"`), `./*` for globs, `find ... -print0 | xargs -0` or `find ... -exec ... {} +`, never `for f in $(ls)`.
- **Output:** `printf '%s\n' "$x"`, not `echo`.
- **Temp files:** `tmp=$(mktemp -d)` and `trap 'rm -rf "$tmp"' EXIT`; never a fixed name in `/tmp`.
- **No `eval` and no `sh -c "$user_input"`.** Pass data as arguments.
- **Scripts that delete or overwrite:** validate the variable first (`: "${DIR:?DIR must be set}"`) and echo what will be removed.
- **In a Makefile recipe:** POSIX shell only, `$$` for shell variables, joined lines for `cd`, targets declared `.PHONY`.
- **Size limit:** about a page of logic, or any need for a real data structure, error recovery per record, or JSON handling, means Python or Go instead.

## Steps
1. Write the script from this skeleton:

```sh
#!/bin/sh
set -eu

usage() { printf 'usage: %s FILE...\n' "$0" >&2; exit 2; }
[ "$#" -gt 0 ] || usage

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

for f in "$@"; do
    printf '%s\n' "$f"
done
```

2. Syntax-check: `sh -n script.sh` (or `bash -n` for Bash scripts).
3. Lint: `shellcheck script.sh` if installed. On the maintainer's Mac it was not installed when this was written; install it or say it was skipped.
4. Run it on a directory made with `mktemp -d` that contains a file with a space in its name and an empty file.
5. Run it with `sh -x script.sh` once, to see what the shell actually expanded.

## Decisions
- If the script must run on macOS and Linux → POSIX `sh`, and POSIX options of `sed`, `grep`, `find` and `xargs`; no `sed -i`.
- If `/bin/bash` is needed on macOS → check `bash --version` first; the system Bash there was 3.2.57 on the maintainer's machine, far older than the 5.3 in the current manual, so no associative arrays or other newer features.
- If a pipeline contains `grep` and `set -o pipefail` is on → handle grep's exit status 1 (no match) explicitly.
- If the job is "run these three commands in order" → a Makefile target or a script, not both.
- If an existing script has no `set -eu`, no shebang or unquoted variables → fix them in a separate commit from any behaviour change.
- If unsure → grill the maintainer.
