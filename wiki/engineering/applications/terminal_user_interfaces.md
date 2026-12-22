---
title: Terminal User Interfaces
summary: "How full-screen terminal programs work: line mode versus raw mode, escape sequences, the alternate screen, resizing, restoring the terminal, and the model-update-view shape of TUI frameworks."
sensitivity: public
skills:
  - ../../../skills/engineering/applications/design_cli/SKILL.md
external: []
last_verified: 2026-12-11
---

# Terminal User Interfaces

> **In short:** A terminal user interface (TUI) takes over the terminal: it reads keys one at a time instead of by line, draws by writing escape sequences, and must put everything back when it exits, even on a crash. Most programs should not be TUIs. When one is right, use a library for the escape sequences and keep the program's state in one model that a single update function changes.

A plain command-line program writes lines and exits; see [Command-Line Interface Design](command_line_interface_design.md). A TUI keeps the screen and reacts to keys as they arrive. That is a different contract with the terminal, and most of the traps come from forgetting what the program has changed.

## Line mode and raw mode

By default the terminal driver edits input for you. In canonical mode, input is processed in units of lines: a read does not return until a whole line has been typed or a signal has arrived, and the erase and kill characters edit the line before the program sees it.[^posix] A TUI needs each key immediately, so it switches to non-canonical mode, where input bytes are not assembled into lines and erase and kill processing does not occur.[^posix] Programs usually also turn echo off, because they draw the screen themselves.

Libraries name the result differently. Python's `curses` calls the middle setting cbreak mode: line buffering is off and characters are available one by one.[^curses] Go's `golang.org/x/term` has `MakeRaw`, which puts the terminal in raw mode and returns the previous state so it can be restored.[^xterm]

The consequence is that the program now owns the terminal's state. If it exits without restoring it, the user's shell is left without echo or line editing. Always restore in a `defer` or `finally`, and also on signals. Python's `curses.wrapper` does this for you: it sets up cbreak, no echo and the keypad before calling your function, and on exit, normal or by exception, it restores cooked mode and echo.[^curses]

## Escape sequences

Drawing is done by writing bytes that begin with the escape character. The xterm control sequences document, the de facto reference, lists them: for example `CSI Ps ; Ps H` moves the cursor to a row and column, and `CSI Ps J` erases part of the display.[^ctlseqs] Modes are switched on and off by number. Three that TUIs use:

| Mode | What it does |
|---|---|
| 1049 | Saves the cursor and switches to the alternate screen buffer, clearing it first[^ctlseqs] |
| 25 | Shows or hides the cursor[^ctlseqs] |
| 2004 | Bracketed paste: pasted text arrives wrapped in markers, so it is not mistaken for typing[^ctlseqs] |

The alternate screen is what lets an editor or pager leave the shell's scrollback untouched. Entering it and leaving it again are a pair; a program that dies between them leaves the terminal on the wrong screen.

Terminals differ, and the sequences are not equally supported. The curses family looks up the terminal's capabilities (its terminfo entry) and chooses what to send; Python's `curses` exposes those lookups directly.[^curses] A small program that only needs colour and cursor movement can write the common sequences itself, but anything bigger is better served by a library.

## Size and resizing

A TUI needs to know how big the screen is, and to hear when it changes. `x/term` has `GetSize` for the first.[^xterm] For the second, the xterm documentation records that the operating system sends a `SIGWINCH` signal when the window is resized.[^ctlseqs] Redraw from the model on that signal instead of patching the screen.

## Know whether you are on a terminal

A program can be run with its output redirected, in a pipe, or from a script. Check before using any of the above. `x/term.IsTerminal(fd)` and Python's `stream.isatty()` answer it. The command-line guidelines list the cases where colour should be off: output is not a terminal, `NO_COLOR` is set and not empty, or `TERM` is `dumb`.[^clig] The same check should decide whether to show a progress bar or print plain lines.

The example does this with a pure function and three scenarios, so it runs identically anywhere.

<!-- check: run -->
```python
ESC = "\x1b"


def use_color(stream, env):
    """Colour only for a terminal, and never when NO_COLOR is set non-empty."""
    if env.get("NO_COLOR"):
        return False
    if env.get("TERM") == "dumb":
        return False
    return stream.isatty()


def bar(done, total, width, color):
    filled = width * done // total
    cells = "#" * filled + "." * (width - filled)
    text = f"[{cells}] {done}/{total}"
    return f"{ESC}[32m{text}{ESC}[0m" if color else text


class Fake:
    def __init__(self, tty):
        self._tty = tty

    def isatty(self):
        return self._tty


# The same function, three situations.
print(repr(bar(3, 8, 16, use_color(Fake(False), {}))))
print(repr(bar(3, 8, 16, use_color(Fake(True), {}))))
print(repr(bar(3, 8, 16, use_color(Fake(True), {"NO_COLOR": "1"}))))
```

<!-- check: output -->
```text
'[######..........] 3/8'
'\x1b[32m[######..........] 3/8\x1b[0m'
'[######..........] 3/8'
```

The first line is a pipe: plain text. The second is a terminal: the same text wrapped in the green and reset sequences. The third is a terminal where `NO_COLOR` is set, which wins.

## The model, update, view shape

A TUI that handles many keys and several panels is easiest to keep correct when state lives in one place. Bubble Tea, a Go framework, is built on The Elm Architecture: a program is a model describing the state, plus `Init` (returns an initial command), `Update` (handles incoming events and updates the model) and `View` (renders the UI from the model).[^bubble] The same shape appears in other languages. Its benefit is that drawing is a pure function of state, so a resize, a key press and a timer all reach the screen the same way.

The project's README gives its current install path as `charm.land/bubbletea/v2`.[^bubble] The framework has changed major version, so check the repository before copying an older tutorial.

## Traps

- **Not restoring the terminal.** Deferred restore, and a handler that restores before re-raising on interrupt.
- **Writing diagnostics to the screen.** Log to a file or stderr redirected elsewhere, or the display fills with garbage.
- **Drawing from several threads.** Python's curses documentation warns that in many implementations, including the default build of ncurses, the screen state is shared and not thread-safe.[^curses] Funnel drawing through one thread.
- **Blocking in the update path.** A slow call freezes the interface; run it as a command whose result returns as an event.
- **Assuming width.** Wide characters and combining marks make byte length, character count and cell width three different numbers; see [Unicode and Text](../data/unicode_and_text.md).
- **No non-interactive mode.** Anything a TUI does should also be reachable by flags, so scripts and tests can use it.

## Further reading

- Thomas E. Dickey, [*XTerm Control Sequences*](https://invisible-island.net/xterm/ctlseqs/ctlseqs.html): the full list, with the history of each sequence.
- The Open Group, [*General Terminal Interface*](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap11.html): what canonical and non-canonical mode, `MIN` and `TIME` mean.

## References

[^posix]: The IEEE and The Open Group, *The Open Group Base Specifications Issue 8 (IEEE Std 1003.1-2024)*, 11. General Terminal Interface, 11.1.6 and 11.1.7. https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap11.html (accessed 2026-12-11).
[^curses]: Python Software Foundation, *curses: Terminal handling for character-cell displays*, cbreak() and wrapper(). https://docs.python.org/3/library/curses.html (accessed 2026-12-11).
[^xterm]: The Go Authors, *Package term (golang.org/x/term)*. https://pkg.go.dev/golang.org/x/term (accessed 2026-12-11).
[^ctlseqs]: Edward Moy, Stephen Gildea, Thomas E. Dickey and others, *XTerm Control Sequences*. https://invisible-island.net/xterm/ctlseqs/ctlseqs.html (accessed 2026-12-11).
[^clig]: Aanand Prasad, Ben Firshman, Carl Tashian and Eva Parish, *Command Line Interface Guidelines*, Output. https://clig.dev/ (accessed 2026-12-11).
[^bubble]: Charm, *Bubble Tea* (repository README). https://github.com/charmbracelet/bubbletea (accessed 2026-12-11).
