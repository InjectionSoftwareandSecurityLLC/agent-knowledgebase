---
name: browser_terminal
description: >
  Simulate a POSIX-style shell in a web page: a virtual filesystem, quoting,
  pipes and redirection, && and ||, a command registry, history, tab
  completion, man pages, in-terminal editors, and saved user files. Use when
  building a terminal for a game, portfolio, or puzzle site.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/shell_parsing_and_virtual_filesystems.md
external: []
---

# Browser Terminal

**Use this when:** a site needs a believable shell. Scope: client-side only. It's a simulation and never executes anything for real.

## Rules
- **Never evaluate user input.** Every command is a function in a registry. **HTML-escape every byte of output.**
- **The virtual filesystem is a tree of plain objects** built with small helper functions:
  - `dir({children})`
  - `file(content)` for static text
  - `genFile(fn)` for content computed when it's read (clocks, logs, `/proc`)
  - fetched files, `{ fetch: url }`, for large text loaded on demand
  - per-node flags: `root` (unreadable until elevated), `bin`, `size`
- **The shipped tree is read-only.** The user's own files live in a separate `path → text` map in localStorage and are merged into listings. They're allowed only under writable directories (home, `/tmp`), and a user file may never shadow a shipped one.
- **Path resolution** handles absolute and relative paths, `.`, `..` and `~`, in one function that every command uses.
- **Parse in layers:**
  1. Tokenize: quotes, backslash escapes, and operators (`| ; && || > >> < 2>`) as separate tokens even when there's no space around them.
  2. Split into groups joined by `;`, `&&` or `||`.
  3. Split each group into a pipeline on `|`.
  4. Read each stage's redirections.
- **Commands write to an output sink, never directly to the screen.** The runner swaps sinks for pipes and redirection, so every command gets `|`, `>`, `2>` and stdin with no extra work. Each stage returns an exit status that drives `&&` and `||`.
- Unknown command → `<cmd>: command not found`, status 127.
- **A sub-shell is just a different registry**, e.g. a session shell inside the main one. Let a few core commands pass through.
- **Realism comes from consistent content.** Man pages, `/etc/passwd`- and `group`-style databases, `/proc`, logs, `.bash_history` and `which` output are all generated from the same data, so they never contradict each other.
- **Secret prompts** are masked, and the shell echoes the prompt text, never the value.
- Share the filesystem with GUI apps through a small **read-only** API. Privilege escalation is earned at the prompt, never in a window.

## Steps
1. Markup: an output area, a prompt, and an input. Clicking focuses the input, unless the user is selecting text.
2. Filesystem helpers, the tree, the user-file store (load and save), `resolve()` and `nodeAt()`.
3. Tokenizer, then parser, then runner (`run` → groups → `runPipeline` → `runStage`), with the sink mechanism.
4. Core commands: `help`, `ls`, `cd`, `pwd`, `cat`, `echo`, `grep`, `head`, `tail`, `wc`, `find`, `file`, `clear`, `history`, `man`, `whoami`, `uname`, `date`.
5. Input handling: Enter runs the command; ↑/↓ walk the history; Tab completes command names and paths relative to the *token's* directory.
6. Man pages as structured entries (short description, synopsis, body, see-also) rendered into one standard layout, with hand-written pages allowed as overrides.
7. Optional: modal editors (nano, vim or emacs keymaps) that take over the keyboard while open and save into the user-file store.
8. Expose the API for other modules.

## Decisions
- If the terminal drives a game → put the game logic in a separate engine ([hacking_sim_game](../hacking_sim_game/SKILL.md)). The terminal only renders.
- If adding a command → registry entry, `help` row, man entry, and the matching `/bin` listing.
- If unsure → grill the maintainer.
