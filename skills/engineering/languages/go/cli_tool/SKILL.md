---
name: cli_tool
description: >
  Structure a Go command-line tool: flags, arguments, exit codes, output
  streams, signals and the version flag. Use when writing or reviewing a Go
  program that is run from a terminal.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/building_binaries.md
external: []
---

# Go Command-Line Tool

**Use this when:** a Go program is run from a shell with flags and arguments. A single small tool is one `main.go`; larger ones follow [project_conventions](../project_conventions/SKILL.md).

## Rules
- **Standard `flag` package** unless the tool has subcommands with their own flags; then a `flag.FlagSet` per subcommand. Add a third-party CLI library only for a stated need.
- **`main` is three lines:** it calls `run(ctx, args, stdin, stdout, stderr) error` and exits. All logic lives in `run`, so tests call it directly.
- **Only `main` calls `os.Exit`.** Exit codes: `0` success, `1` runtime failure, `2` bad usage (what `flag` uses).
- **Results go to stdout; messages, errors and logs go to stderr.** A tool whose output is piped must stay clean on stdout.
- **Errors printed once,** as `name: message`, lower case, from `main` only. Library code returns errors, it doesn't print.
- **Required positional arguments are validated** with a usage message: `len(flag.Args())` checked, never indexing `os.Args` blindly.
- **Flags come before positional arguments:** `flag` stops at the first non-flag or at `--`. Say so in the usage text.
- **`-version` prints the stamped `version`** (see build_release) and exits 0.
- **Ctrl-C cancels cleanly:** `ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)` passed down to everything that waits.
- **Timeouts are flags,** with a default, for anything that touches the network.
- **No prompts when stdin isn't a terminal;** fail with a message naming the flag to use.
- **Logging:** `log/slog` to stderr, text format by default, `-v` for debug level.

## Steps
1. `func main() { ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt); defer stop(); if err := run(ctx, os.Args[1:], os.Stdin, os.Stdout, os.Stderr); err != nil { fmt.Fprintln(os.Stderr, "name:", err); os.Exit(1) } }`.
2. In `run`: `fs := flag.NewFlagSet("name", flag.ContinueOnError)`, `fs.SetOutput(stderr)`, define flags, `fs.Parse(args)`. A parse error returns a usage error that `main` maps to exit code 2; `flag.ErrHelp` exits 0.
3. Test `run` with a `strings.Builder` for each stream and a table of argument lists.
4. Build with the build_release steps; put a short usage example in the README.

## Decisions
- If the tool needs a config file → flag `-c path`, a documented default name, and flags override the file.
- If output is for machines too → `-json` flag, one JSON value per line.
- If a flag takes a secret → read it from an environment variable or a file, never an argument (visible in `ps`).
- If unsure → grill the maintainer.
