---
name: setup_dev_machine
description: >
  Set up or rebuild a development machine (Linux and macOS are co-equal
  targets; Windows too) so the language toolchains, shell and editor tooling
  match what the maintainer's projects expect. Use when a machine is new,
  wiped, or a project's toolchain is missing.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/shell/portable_scripts_posix_and_bash.md
  - ../../../../../wiki/engineering/languages/shell/make_as_a_task_runner.md
  - ../../../../../wiki/engineering/languages/language_servers_and_editors.md
  - ../../../../../wiki/engineering/languages/choosing_a_language.md
external: []
---

# Set Up a Development Machine

**Use this when:** a new or reset machine needs the toolchains for Go, Python, C and the other languages here, or an existing machine is missing one.

**Platform targets** (maintainer, 2026-12-11): **Linux and macOS are co-equal primary targets, and Windows compatibility matters too and is treated as equal.** But most work is *nix-based, so **first efforts always start on *nix** — write and verify the setup for Linux/macOS first, then make it work on Windows (native or WSL). The commands below are shown for macOS (Homebrew) and Linux (the distro's package manager) side by side; say which platform a given run used.

## Rules
- **Package manager first, then everything through it:** on macOS, Homebrew (installed from its homepage; Apple Silicon uses `/opt/homebrew`, no `sudo` after the first install); on Linux, the distro's package manager (`apt`/`dnf`/`pacman`) plus the languages' own installers where the distro lags. Start *nix-first, then mirror the list on Windows (winget/scoop or WSL).
- **The list of tools lives in a file in version control:** a `Brewfile` on macOS (`brew bundle dump` / `brew bundle`), or an equivalent install script/package list for Linux. Do not keep the list only in a shell history.
- **Install languages from their official routes:** Rust via `rustup` (rust-lang.org/tools/install), Go from go.dev/doc/install or Homebrew, Python as the project's pinned version. Read an install script before piping it to a shell.
- **Prefer the project's pinned toolchain** (`go.mod`'s `go` line, `rust-version` in `Cargo.toml`, `requires-python`, `global.json`) over whatever is newest.
- **Never put credentials in the Brewfile, dotfiles or shell profile** that gets committed. SSH keys stay in `~/.ssh` and are never copied into a repository.
- **Don't replace the system tools; add to them.** macOS ships old versions of `make` (3.81) and `bash` (3.2.57) on the maintainer's machine; scripts written for those must stay POSIX. See the portable-scripts article.

## Steps
1. Install the command-line developer tools: `xcode-select --install`.
2. Install Homebrew from its homepage instructions, then `brew doctor`.
3. Install the core tools — macOS: `brew install git go python shellcheck jq cmake`; Linux: the same set via the distro package manager (names vary, e.g. `apt install git golang python3 shellcheck jq cmake`) — plus `rustup` per its page on both. Add anything a project needs to the tool list, not just the machine.
4. Record them: `brew bundle dump` into the dotfiles repo on macOS (replay with `brew bundle`); on Linux keep the equivalent install script/package list in the same repo.
5. Git identity and defaults:
   - `git config --global user.name "Your Name"`
   - `git config --global user.email "you@example.com"`
   - `git config --global init.defaultBranch main`
6. SSH key: `ssh-keygen -t ed25519 -C "machine-name"`, then add the public key to the Git host. Set a passphrase.
7. Verify every toolchain reports a version: `go version`, `rustc --version`, `cargo --version`, `python3 --version`, `clang --version`, `make --version`, `bash --version`, `shellcheck --version`.
8. Editor: install the editor, then the language server for each language in use (gopls, rust-analyzer, clangd, the Python type checker). See the language servers article.
9. Open one real project, run its `make test` or equivalent, and fix what is missing before calling the machine done.

## Decisions
- If a project needs a different language version than the one installed → install it alongside (rustup toolchains, a versioned Python), do not upgrade the global one.
- If a tool is needed for one project only → put it in that project's setup instructions or Makefile, not the Brewfile.
- If the machine is Windows → mirror the same tool list through winget/scoop or WSL; since *nix is where work starts, treat Windows as the port to verify once Linux/macOS works, and say which was used.
- If a step needs `sudo` and Homebrew would not → stop and ask why.
- If unsure → grill the maintainer.
