---
title: The Shell Language and Quoting
summary: "How a shell reads a command: quoting, the expansions and their order, word splitting and globbing, exit statuses, and the settings that make scripts fail loudly."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/shell/write_script/SKILL.md
external: []
last_verified: 2026-12-11
---

# The Shell Language and Quoting

> **In short:** A shell does not hand your text to a program. It rewrites it first: it expands variables, runs command substitutions, splits the results into words at whitespace, and expands wildcards, all before the program starts. Quoting is how you stop the rewriting. The one habit that prevents most shell bugs is putting double quotes around every expansion.

Shell is a command language that happens to have variables and control flow. Its model differs from the languages in the rest of this section: everything is text, and the shell transforms that text before anything runs. The standard that defines the portable core is the POSIX *Shell Command Language*, and this article follows it.[^posix] Bash adds more, covered in [Portable Scripts: POSIX and Bash](portable_scripts_posix_and_bash.md).

## Quoting

The POSIX shell has several quoting mechanisms: the escape character, single quotes, double quotes, and dollar-single-quotes. Here-documents are another form of quoting.[^posix]

| Form | What it does |
|---|---|
| `\x` | A backslash that is not quoted preserves the literal value of the next character; a backslash followed by a newline is a line continuation[^posix] |
| `'text'` | Preserves the literal value of every character. A single quote cannot occur inside single quotes[^posix] |
| `"text"` | Preserves the literal value of all characters except backquote, dollar sign and backslash, so `$var` and `$(cmd)` still expand[^posix] |

So single quotes for text that must reach the program untouched, double quotes for text containing an expansion. Neither stops the other from nesting inside a command substitution.

## What happens to an unquoted expansion

After parameter expansion, command substitution and arithmetic expansion, the shell scans the results that did not occur in double quotes for field splitting, using the characters in `IFS`; zero, one or many fields can result.[^posix] Then wildcard characters in each field are expanded against file names. That is why unquoted `$name` is a bug whenever the value can contain a space, an asterisk, or be empty.

<!-- check: run -->
```sh
dir=$(mktemp -d)
cd "$dir" || exit 1
touch "my file.txt" other.txt

echo "split:"
for f in $(ls); do echo "[$f]"; done

echo "glob:"
for f in *; do echo "[$f]"; done

show() { printf '%s args\n' "$#"; }
name="my file.txt"
show $name
show "$name"

cd / && rm -r "$dir"
```

<!-- check: output -->
```text
split:
[my]
[file.txt]
[other.txt]
glob:
[my file.txt]
[other.txt]
2 args
1 args
```

Three lessons are in that output. Looping over `$(ls)` splits file names at spaces; a glob does not. An unquoted variable becomes two arguments; a quoted one stays one. And an empty unquoted variable disappears entirely, which can turn `[ $x = yes ]` into a syntax error: always write `[ "$x" = yes ]`.

## `"$@"` and `"$*"`

`"$@"` expands to the positional parameters as separate words, which is the right way to pass your own arguments along: `exec prog "$@"`. The standard describes `$@` as producing one field for each positional parameter that is set, and says the special parameters `@` and `*` can create multiple fields or no fields from a single word.[^posix] Unquoted `$@` and `$*` are subject to field splitting and bring back the space problem.

## Exit statuses

Every command returns a number; zero means success. `if`, `&&`, `||` and `while` test it. `$?` holds the last one. Pipelines and `set -e` bend the rule; see [Pipelines and Text Tools](pipelines_and_text_tools.md).

The `-e` option tells the shell to exit immediately when a command fails, as POSIX describes it, but the details are subtle.[^posix] Bash's manual lists the cases where the option is ignored: the failing command is part of a test condition, or of a command list after `&&` or `||` other than the last, or its status is inverted with `!`.[^bash] Inside a function called in such a context, `-e` has no effect at all.[^bash] So `set -e` is a safety net, not a substitute for checking the commands that matter.

## Settings for scripts that fail loudly

- `set -e` as above, with its caveats.
- `set -u` (nounset): an unset variable is an error rather than an empty string. Bash notes the special parameters `@` and `*` are excepted.[^bash]
- `pipefail`: the exit status of a pipeline is that of the last command to fail, instead of the last command. POSIX lists it as an option of `set`, and Bash documents it among its pipeline rules.[^posix][^bash]
- `set -x` prints each command, after expansion, to standard error. Use it to see what the shell actually did.[^bash]
- `bash -n script` or `sh -n script` reads the script and checks syntax without running it.[^bash]

## Safer idioms

- **Defaults:** `${name:-default}` for a fallback value, and `: "${VAR:?must be set}"` to stop with a message if a required variable is empty.
- **Temporary files:** `mktemp`, then `trap 'rm -rf "$tmp"' EXIT` to clean up, as above. POSIX defines `trap` and treats `EXIT` as a condition you can set a trap action on.[^posix]
- **Data, not code:** never build a command by gluing user input into a string and feeding it to `eval` or `sh -c`. Pass values as arguments. See [Injection and Input Validation](../../secure_coding/injection_and_input_validation.md).
- **Option-like file names:** a file named `-rf` is an option to `rm *`. Use `rm -- "$file"` and `./*` for globs.
- **Printing:** `printf '%s\n' "$x"` is portable and predictable; `echo` varies in how it treats backslashes and options between shells.
- **Reading lines:** `while IFS= read -r line; do ...; done < file` keeps leading spaces and backslashes.
- **Arithmetic and strings** are awkward; when a script needs data structures, parsing, or more than a page or two of logic, move to Python or Go. See [Python Command-Line Programs](../python/command_line_programs.md).

## References

[^posix]: The Open Group, *The Open Group Base Specifications Issue 8 (POSIX.1-2024)*, Shell Command Language, sections 2.2 Quoting, 2.6.5 Field Splitting and the set utility. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html (accessed 2026-12-11).
[^bash]: Chet Ramey, *Bash Reference Manual*, Edition 5.3, The Set Builtin and Shell Parameters. https://www.gnu.org/software/bash/manual/bash.html (accessed 2026-12-11).
