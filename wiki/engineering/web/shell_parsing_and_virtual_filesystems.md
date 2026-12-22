---
title: Shell Parsing and Virtual Filesystems
summary: How a POSIX shell turns a line into commands, and how to model files in memory, as the basis for a convincing terminal in a web page.
sensitivity: public
skills:
  - ../../../skills/engineering/web/browser_terminal/SKILL.md
external: []
last_verified: 2026-12-06
---

# Shell Parsing and Virtual Filesystems

> **In short:** A shell works in layers: tokens, then lists joined by `;`, `&&` and `||`, then pipelines, then single commands with redirections. A simulated terminal that copies those layers behaves the way users expect. Files can live in a tree of plain objects, with a writable overlay on top, the way Linux's overlay filesystem works.

A fake terminal in a web page (for a game, a portfolio, a teaching tool) convinces people only if it reacts like a real shell: `a && b` should stop when `a` fails, `ls | grep x` should filter, `> file` should write. The rules for all of that are written down in the POSIX standard, so a simulation can follow them instead of guessing.

## Front end and shell are separate problems

A terminal on screen and a shell behind it are different pieces of software. **xterm.js**, the terminal component used by VS Code, describes itself as "[a] terminal for the web" and is only a front end; it needs a real shell process behind it.[^xterm] A static site has no server process, so the simulation must provide the shell itself. The rest of this article is about that half.

## How a POSIX shell reads a line

POSIX.1-2024 describes the shell's work in order: it breaks input "into tokens: words and operators", parses them "into simple commands … and compound commands", performs expansions and redirections, executes, and collects the exit status.[^posix-2.1]

The grammar nests in a clear order, from the outside in:

| Layer | Joined by | Behaviour |
|---|---|---|
| Sequential list | `;` | Run one after another; status is the last one's.[^posix-lists] |
| AND list | `&&` | Run the next only if the previous exit status is zero.[^posix-lists] |
| OR list | `\|\|` | Run the next only if the previous exit status is non-zero.[^posix-lists] |
| Pipeline | `\|` | Each command's standard output connects to the next command's standard input; the pipeline's status is the last command's.[^posix-pipe] |
| Simple command | | A name, arguments, and redirections such as `>`, `>>`, `<` |

`&&` and `||` have equal precedence and are evaluated left to right.[^posix-lists]

**Exit statuses** carry meaning: a command that isn't found exits with **127**; one that is found but can't be executed exits with **126**.[^posix-status] Returning the right numbers makes `cmd || echo failed` behave correctly.

## Modelling it in the browser

The layering suggests the structure of a simulator:

1. **Tokenize** the line, honouring quotes and backslash escapes, and separating operators (`;`, `&&`, `||`, `|`, `>`, `>>`).
2. **Split into lists**, then pipelines, then simple commands, mirroring the table above.
3. **Run each simple command with an output sink.** A command writes lines to whatever it's given: the screen, a buffer that becomes the next command's input, or a file. Pipes and redirections then work for every command without each one handling them.
4. **Return exit statuses** from every command, and let the list layer decide what runs next.

What to leave out is a judgment call. Variables, globbing, subshells and job control add realism but also a lot of code; a game usually needs far less than a full shell.

## Files in memory

A **virtual filesystem** can be a tree of plain objects: directories hold children, files hold content. Two refinements keep it small and lively:

- **Lazy nodes.** A file's content can be a function, computed when read (a clock, a fake `/proc` entry, a log), or fetched from the server when first opened.
- **A writable overlay.** Keep the shipped tree read-only and store the user's files separately, merging them into listings.

The overlay is the same idea Linux uses. The kernel's overlay filesystem "combines two filesystems – an 'upper' filesystem and a 'lower' filesystem"; when a name exists in both, the upper object is visible, and directories present in both are merged.[^overlay] Writing to a lower file first copies it up, and deletions are recorded as "whiteouts" in the upper layer so the lower one never changes.[^overlay] A browser version can borrow exactly that: the shipped files are the lower layer, `localStorage` holds the upper layer, and the shipped content stays intact no matter what the user does.

## Further reading

- The Open Group, *Shell Command Language* (POSIX.1-2024, chapter 2): the authoritative grammar, quoting rules and expansions.
- Linux kernel documentation, *Overlay Filesystem*: the layering model, including whiteouts and copy-up.

## References

[^xterm]: *xterm.js*, GitHub. https://github.com/xtermjs/xterm.js (accessed 2026-12-06).
[^posix-2.1]: The Open Group / IEEE, *Shell Command Language*, POSIX.1-2024 (IEEE Std 1003.1-2024), §2.1 "Shell Introduction". https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html (accessed 2026-12-06).
[^posix-lists]: Ibid., §2.9.3 "Lists" (2.9.3.2 sequential, 2.9.3.3 AND, 2.9.3.4 OR).
[^posix-pipe]: Ibid., §2.9.2 "Pipelines".
[^posix-status]: Ibid., §2.8.2 "Exit Status for Commands".
[^overlay]: The Linux Kernel documentation, *Overlay Filesystem*. https://docs.kernel.org/filesystems/overlayfs.html (accessed 2026-12-06).
