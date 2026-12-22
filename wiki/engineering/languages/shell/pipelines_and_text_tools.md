---
title: Pipelines and Text Tools
summary: "How pipes connect small programs, how a pipeline's exit status works, and what grep, sed, awk, sort, xargs and jq are each for, with the portability and file-name traps."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/shell/write_script/SKILL.md
external: []
last_verified: 2026-12-11
---

# Pipelines and Text Tools

> **In short:** A pipe connects one program's output to the next one's input, so small tools that each do one thing can be chained. The tools to know are `grep` (select lines), `sed` (edit lines), `awk` (fields and arithmetic), `sort`, `cut`, `tr`, and `xargs` (turn lines into arguments). Two things go wrong most often: a pipeline's exit status hides failures, and file names with spaces or newlines break line-based pipes.

The standard defines a pipeline as a sequence of one or more commands separated by the control operator `|`; the shell connects each command's standard output to the standard input of the next.[^posix] The programs run at the same time, with the pipe buffering between them, so a pipeline can process data bigger than memory.

## The core tools

| Tool | Does | Notes |
|---|---|---|
| `grep` | Select lines matching a pattern | `-F` matches fixed strings instead of regular expressions;[^grep] exit status is 0 if lines were selected, 1 if none were, and greater than 1 on error[^grep] |
| `sed` | Edit a stream, line by line | POSIX `sed` takes `-E`, `-n`, `-e` and `-f`; it has no in-place option[^sed] |
| `awk` | Split lines into fields, compute, report | Programs are pattern-action rules; good for sums and group-by |
| `sort`, `uniq` | Order lines; collapse duplicates | `uniq` compares adjacent lines, so sort first[^uniq] |
| `cut`, `tr`, `head`, `tail`, `wc` | Slice columns, translate characters, count | |
| `xargs` | Build command lines from input | Use `-0` with `find -print0` for safe names |
| `jq` | Query and reshape JSON | Not part of POSIX; the jq project calls it a lightweight and flexible command-line JSON processor[^jq] |

Match the tool to the shape of the data. Lines and columns: `awk`. A pattern and a replacement: `sed`. JSON: `jq` or a real language, never `grep` on JSON. See [Regular Expressions](../../fundamentals/regular_expressions.md) for the pattern language the tools share, and [Serialization Formats](../../data/serialization_formats.md) for the formats.

## A counting example

Count occurrences with `awk`, then sort the result so the output is stable. Then see the exit-status trap and the safe way to handle odd file names:

<!-- check: run -->
```sh
printf '%s\n' b a b c b a | awk '{ n[$1]++ } END { for (k in n) print k, n[k] }' | sort

false | cat
echo "plain: $?"
set -o pipefail
false | cat
echo "pipefail: $?"

dir=$(mktemp -d)
touch "$dir/my file.txt" "$dir/other.txt"
find "$dir" -name '*.txt' -print0 | xargs -0 -n1 basename | sort
rm -r "$dir"
```

<!-- check: output -->
```text
a 2
b 3
c 1
plain: 0
pipefail: 1
my file.txt
other.txt
```

The POSIX `awk` iterates over an array's indexes in an unspecified order,[^awk] which is why the `sort` is there.

## The exit status of a pipeline

By default the status is that of the *last* command, so `false | cat` reports success. The POSIX standard says the exit status of a pipeline depends on whether the `pipefail` option is enabled.[^posix] With `set -o pipefail`, Bash's description is that the pipeline returns the value of the last (rightmost) command to exit with a non-zero status, or zero if all succeed.[^bash] Under `pipefail` every stage counts, so a stage that exits non-zero in normal use, such as `grep` finding nothing, now fails the whole pipeline; handle that stage explicitly.

## File names and `xargs`

A newline is a legal character in a file name, and so is a space. A line-based pipe like `ls | while read f` or `find ... | xargs rm` mis-reads them. The portable fix is to let `find` end each name with a null byte and have `xargs` split on it. POSIX specifies `find -print0` as writing the pathname followed by a null character,[^find] and `xargs -0` as splitting arguments on null bytes rather than blanks and newlines.[^xargs] Better still, avoid the pipe: `find . -name '*.log' -exec rm -- {} +` runs the command on batches of names directly, with no splitting step.

## Portability traps

- **In-place editing.** `sed -i` is not in the POSIX synopsis above, and implementations differ in how they take its argument. In scripts that must run on more than one system, write to a temporary file and move it over the original: `sed 's/a/b/' f > f.tmp && mv f.tmp f`.
- **Locale.** `sort` ordering depends on the locale (`LC_COLLATE`).[^sort] Setting `LC_ALL=C` in a script gives byte-order sorting.
- **`echo`.** Use `printf '%s\n'`. See [The Shell Language and Quoting](shell_language_and_quoting.md).
- **Regular expression dialects.** Basic and extended expressions differ; `-E` selects extended in `grep` and `sed`. Perl-style features such as `\d` are extensions.
- **`grep` in `set -e` scripts.** A no-match status of 1 is not an error. Write `grep ... || true` or test the status explicitly.

## When to stop using a pipeline

If a script needs a data structure beyond one array, error handling per record, or more than a few dozen lines of text processing, it is cheaper to write it in Python or Go than to extend the pipe. See [Python Files, Subprocesses and Text](../python/files_subprocesses_and_text.md).

## References

[^posix]: The Open Group, *The Open Group Base Specifications Issue 8 (POSIX.1-2024)*, Shell Command Language, 2.9.2 Pipelines and Exit Status. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html (accessed 2026-12-11).
[^grep]: The Open Group, *grep*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/grep.html (accessed 2026-12-11).
[^sed]: The Open Group, *sed*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/sed.html (accessed 2026-12-11).
[^find]: The Open Group, *find*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/find.html (accessed 2026-12-11).
[^xargs]: The Open Group, *xargs*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/xargs.html (accessed 2026-12-11).
[^bash]: Chet Ramey, *Bash Reference Manual*, Edition 5.3, Pipelines. https://www.gnu.org/software/bash/manual/bash.html (accessed 2026-12-11).
[^awk]: The Open Group, *awk*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/awk.html (accessed 2026-12-11).
[^uniq]: The Open Group, *uniq*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/uniq.html (accessed 2026-12-11).
[^sort]: The Open Group, *sort*, POSIX.1-2024. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/sort.html (accessed 2026-12-11).
[^jq]: The jq project, *jq*. https://jqlang.org/ (accessed 2026-12-11).
