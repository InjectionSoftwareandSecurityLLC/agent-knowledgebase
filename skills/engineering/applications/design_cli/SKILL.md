---
name: design_cli
description: >
  Design a command-line or terminal program that's predictable to use and easy
  to script: argument shape, output to stdout/stderr, exit codes, and when a
  full-screen TUI is worth it. Use when building or reshaping a CLI or TUI.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/applications/command_line_interface_design.md
  - ../../../../wiki/engineering/applications/terminal_user_interfaces.md
external: []
---

# Design a CLI or TUI

**Use this when:** you're building a command-line tool, or deciding whether it should be a plain CLI or a full-screen terminal UI. Language-specific conventions: [go/cli_tool](../../languages/go/cli_tool/SKILL.md), [python/command_line_programs](../../languages/python/script_or_cli/SKILL.md).

## Default to a plain CLI

Most tools should be a plain, non-interactive CLI — it composes, scripts, and runs in CI. Reach for a TUI only when the task is genuinely interactive and continuous (a dashboard, a picker, a live monitor). See [terminal user interfaces](../../../../wiki/engineering/applications/terminal_user_interfaces.md) for that choice.

## Rules for a CLI
- **Results to stdout, everything else to stderr.** Logs, progress and prompts go to stderr so a pipe carries only the data. This is what lets your tool sit in a pipeline.
- **Exit 0 on success, non-zero on failure.** Scripts branch on the exit code; getting this wrong breaks `&&`, `set -e` and CI.
- **Flags over prompts.** Every input should have a flag so the tool can run unattended. Prompt only as a convenience when a terminal is attached (`isatty`), never as the only way in.
- **Follow the platform grammar:** `-v`/`--verbose`, `--` ends options, `-` means stdin/stdout, subcommands for multi-command tools. Don't invent a new argument style.
- **Offer `--json` (or similar) for machine output** when anything will consume it, and keep the default human output stable enough to not break scripts casually.
- **`--help` is documentation.** Usage, every flag, and an example or two.
- **Colour and fancy output only when attached and wanted.** Detect a non-TTY and honour `NO_COLOR`; never emit escape codes into a pipe or a log file.

## If it's a TUI
- Build on a real TUI library (Bubble Tea, `textual`, ncurses), not hand-rolled escape codes.
- Restore the terminal on exit **and on crash/signal** — leave cooked mode and the normal screen, or you wedge the user's shell.
- Keep a non-interactive path for the same job so it still scripts and tests.
- Redraw from state; don't assume you know what's on screen.

## Checklist
1. Can it run with zero prompts, all input via flags/args/stdin?
2. Does `tool ... | other` carry only data (stderr clean of noise)?
3. Does it exit non-zero on every failure path?
4. Is there `--help`, and machine output if something will parse it?
5. TUI only: does the terminal come back clean after Ctrl-C and after a crash?

If unsure whether CLI or TUI, or about the argument shape → grill the maintainer.
