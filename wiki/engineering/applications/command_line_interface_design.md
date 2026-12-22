---
title: Command-Line Interface Design
summary: "The conventions that make a command-line program predictable: arguments and options, stdout versus stderr, exit codes, help, interactivity, colour, and config and secrets."
sensitivity: public
skills:
  - ../../../skills/engineering/applications/design_cli/SKILL.md
external: []
last_verified: 2026-12-11
---

# Command-Line Interface Design

> **In short:** A command-line program is used by people and by scripts, and the conventions are what let both trust it. Put results on stdout and everything else on stderr, return zero only on success, accept `--` to end options, answer `-h` and `--help`, ask questions only when a person is there, and never take a secret from a flag.

A well-made command line program behaves the way every other one does, so that nobody has to read its manual to pipe it. The *Command Line Interface Guidelines* put it as "Where possible, a CLI should follow patterns that already exist."[^clig] This page covers the patterns. How to wire them in Go or Python is in [Command-Line Programs in Python](../languages/python/command_line_programs.md) and the Go [cli_tool skill](../../../skills/engineering/languages/go/cli_tool/SKILL.md); a program that takes over the whole screen is a different design, covered in [Terminal User Interfaces](terminal_user_interfaces.md).

## Arguments and options

Three written sources agree on the core. POSIX's Utility Syntax Guidelines say each option name should be a single alphanumeric character, that options should precede operands, and that "The first -- argument that is not an option-argument should be accepted as a delimiter indicating the end of options."[^posix] The GNU Coding Standards add long names for each short option, and say all programs should support `--version` and `--help`.[^gnu]

| Convention | Why it matters |
|---|---|
| `-v` short, `--verbose` long | Short flags are quick to type; long ones are readable in scripts |
| Options before operands | `prog -x file` is the portable form |
| `--` ends options | It is the only way to pass a file called `-rf` |
| `-` as a file name for stdin | Go's `flag` package treats a lone `-` as a non-flag argument, so programs can use it this way[^goflag] |
| Output file by option (`-o`, `--output`) | Operands stay as inputs[^gnu] |

The tools differ in one place worth knowing. GNU's `getopt` will accept options after operands unless `--` has been seen, which POSIX does not specify; the GNU standards call this a GNU extension.[^gnu] Go's `flag` package follows the stricter rule: parsing stops at the first non-flag argument.[^goflag] A program written with it will treat `prog file -v` as having no `-v` flag, which surprises people used to GNU tools.

## Subcommands

Once a tool does several distinct jobs, give it **subcommands** (`git commit`, `docker run`) rather than a pile of mutually-exclusive flags. The shape is a verb after the program name, each with its own flags, operands and help. Keep the tree shallow — deep `tool a b c d` nests are hard to discover and hard to document; one level of subcommand (optionally two) is almost always enough.

The implementation is a small dispatch: parse the global flags up to the first operand, take that operand as the subcommand name, and hand the rest of the argument list to that subcommand's own parser. In Go this is one `flag.FlagSet` per subcommand; in Python it is `argparse` subparsers (or Click/Typer groups). Keep each subcommand in the self-testing `run(args, streams) int` shape below, so the top-level dispatcher is just a lookup from name to function and each verb is tested on its own. Reserve one bare-word help path — `tool help <sub>` or `tool <sub> --help` — and make an unknown subcommand a usage error (exit 2) that lists the valid ones.

## Streams and exit codes

The guidelines are direct about the streams. "The primary output for your command should go to stdout", and "Log messages, errors, and so on should all be sent to stderr."[^clig] The reason is the pipe: stderr reaches the person even when stdout is feeding the next command.

Exit status is how a script learns what happened. The guidelines: "Return zero exit code on success, non-zero on failure."[^clig] Beyond that the conventions are loose. Two numbers are fixed by POSIX for shells: 127 when a command is not found and 126 when it is found but not executable.[^posixshell] Python's `argparse` ends a bad invocation with status 2,[^argparse] and Go's `flag` does the same when its default error handling is used.[^goflag] Using 1 for ordinary failures and 2 for misuse is a sensible house style that fits both; the codes beyond that are yours to document.

## Help

Display help for `-h` and `--help`, and for each subcommand too.[^clig] A command that expects piped input but finds an interactive terminal on stdin should show help at once instead of waiting; "this means it doesn't just hang, like cat."[^clig]

## Interactivity

Prompts are for humans. Check whether stdin is a terminal before asking anything, and when it is not, fail with a message that names the flag to pass.[^clig] Offer `--no-input` as a way to turn prompts off explicitly: "If --no-input is passed, don’t prompt or do anything interactive."[^clig] A prompt in a script that nobody is watching is a hung job.

## Machine-readable output

Stdout is also an API. The guidelines say to "have machine-readable output where it does not impact usability", and suggest `--json` for structured output and `--plain` when pretty formatting would break `grep` or `awk`.[^clig] Decide what is stable. Text meant for people can change between releases; the JSON shape and the exit codes are promises.

## Colour

Colour is for terminals. The guidelines list when to turn it off: stdout or stderr is not a terminal (checked per stream), `NO_COLOR` is set and not empty, `TERM` is `dumb`, or the user passed `--no-color`.[^clig] [Terminal User Interfaces](terminal_user_interfaces.md) shows the check in code.

## Config and secrets

Flags, environment variables and config files form a precedence chain; the guidelines give the order from highest to lowest as flags, the running shell's environment, project-level configuration, user-level configuration, then system-wide configuration.[^clig] Where a user-level file lives, the guidelines recommend following the XDG Base Directory Specification.[^clig]

Secrets are the exception to all of it. "Do not read secrets directly from flags": a `--password` value leaks into `ps` output and shell history.[^clig] Read them from a file, a stdin pipe, or a prompt that does not echo. The guidelines also warn that environment variables are weaker than they look, since they "can often be read by other users" and end up in debug logs.[^clig] Secret handling in general is in [Secrets Management](../secure_coding/secrets_management.md).

## A program that tests itself

Keep the whole program in a function that takes its arguments and streams as parameters and returns the exit status; `main` only passes in the real ones. Tests then call it directly and read the buffers, with no subprocess. This is the same shape as Python's `main()` returning a status.

<!-- check: run -->
```go
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"
)

// run is the whole program. main only passes in the real argv and streams,
// so a test can call run directly and read the buffers.
func run(args []string, stdin io.Reader, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("linecount", flag.ContinueOnError)
	fs.SetOutput(stderr)
	asJSON := fs.Bool("json", false, "print the result as JSON")
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		return 2 // usage error: the flag package has already explained it
	}

	var in io.Reader = stdin
	if fs.NArg() > 1 {
		fmt.Fprintln(stderr, "linecount: too many arguments")
		return 2
	}
	if fs.NArg() == 1 && fs.Arg(0) != "-" {
		f, err := os.Open(fs.Arg(0))
		if err != nil {
			fmt.Fprintf(stderr, "linecount: %v\n", err)
			return 1 // runtime failure
		}
		defer f.Close()
		in = f
	}

	n := 0
	sc := bufio.NewScanner(in)
	for sc.Scan() {
		n++
	}
	if err := sc.Err(); err != nil {
		fmt.Fprintf(stderr, "linecount: %v\n", err)
		return 1
	}

	if *asJSON {
		json.NewEncoder(stdout).Encode(map[string]int{"lines": n})
	} else {
		fmt.Fprintln(stdout, n)
	}
	return 0
}

func main() {
	// A real program is: os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr))
	// This demo drives run with several argument lists instead.
	input := "a\nb\nc\n"
	for _, args := range [][]string{{}, {"--json"}, {"--bogus"}, {"missing.txt"}, {"-h"}} {
		var out, errb strings.Builder
		code := run(args, strings.NewReader(input), &out, &errb)
		fmt.Printf("args=%q exit=%d stdout=%q stderr-lines=%d\n", args, code, out.String(), strings.Count(errb.String(), "\n"))
	}
}
```

<!-- check: output -->
```text
args=[] exit=0 stdout="3\n" stderr-lines=0
args=["--json"] exit=0 stdout="{\"lines\":3}\n" stderr-lines=0
args=["--bogus"] exit=2 stdout="" stderr-lines=4
args=["missing.txt"] exit=1 stdout="" stderr-lines=1
args=["-h"] exit=0 stdout="" stderr-lines=3
```

Results go to stdout, every complaint and the usage text go to stderr, and the exit status separates success, misuse and failure. Note the `-h` case: help was requested, so it is a success even though the text went to stderr in this version.

## Traps

- **Printing results with `log` or a diagnostic stream.** The next command in the pipe gets nothing.
- **Different meanings for the same flag across subcommands.** Pick `-f` once.
- **Prompting with no terminal.** The job hangs instead of failing.
- **Changing human-readable output and breaking scripts that parsed it.** Offer a structured format and keep it stable.
- **Letting Ctrl-C hang.** If a program waits on the network, interrupt must still work.[^clig]

## Further reading

- Aanand Prasad and others, [*Command Line Interface Guidelines*](https://clig.dev/): the long form of everything above, with examples.
- The Open Group, [*Utility Conventions*](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html): the twelve syntax guidelines, short enough to read in full.

## References

[^clig]: Aanand Prasad, Ben Firshman, Carl Tashian and Eva Parish, *Command Line Interface Guidelines*, sections on Philosophy, Basics, Help, Output, Interactivity, Configuration, Secrets and Robustness. https://clig.dev/ (accessed 2026-12-11).
[^posix]: The IEEE and The Open Group, *The Open Group Base Specifications Issue 8 (IEEE Std 1003.1-2024)*, 12. Utility Conventions, 12.2 Utility Syntax Guidelines. https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html (accessed 2026-12-11).
[^gnu]: Free Software Foundation, *GNU Coding Standards*, 4.8 Standards for Command Line Interfaces. https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html (accessed 2026-12-11).
[^goflag]: The Go Authors, *Package flag*. https://pkg.go.dev/flag (accessed 2026-12-11).
[^posixshell]: The IEEE and The Open Group, *The Open Group Base Specifications Issue 8 (IEEE Std 1003.1-2024)*, Shell Command Language, 2.9.1.4 Command Search and Execution. https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html (accessed 2026-12-11).
[^argparse]: Python Software Foundation, *argparse: Parser for command-line options, arguments and subcommands*, ArgumentParser.error. https://docs.python.org/3/library/argparse.html (accessed 2026-12-11).
