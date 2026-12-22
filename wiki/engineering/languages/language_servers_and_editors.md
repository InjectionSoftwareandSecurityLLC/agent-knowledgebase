---
title: Language Servers and Editors
summary: "What the Language Server Protocol is, how editors and servers talk, the main servers for the languages in this section, and what to do when the editor's diagnostics are wrong."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Language Servers and Editors

> **In short:** Completion, go-to-definition, hover documentation and live errors used to be rebuilt for every pair of editor and language. The Language Server Protocol (LSP) splits the work: one *language server* per language understands the code, and any editor with an LSP client can use it. When the editor shows wrong errors, the cause is nearly always the server's view of the project, not the editor.

The protocol's own overview explains the problem: implementing features like autocomplete, goto definition, or documentation on hover for a language is a significant effort that traditionally had to be repeated for each development tool. The idea of a language server is to provide the language-specific smarts in a server that communicates with tooling over a protocol, so a single server can be re-used in multiple development tools, and tools can support languages with minimal effort.[^overview]

## How it works

Messages are JSON-RPC: the specification's base protocol has a header part and a content part, and the content part uses JSON-RPC to describe requests, responses and notifications, encoded as UTF-8.[^spec] The server usually runs as a child process of the editor, and servers can support several communication channels such as stdio and pipes.[^spec] The specification's current version, 3.18, is marked *Current* on the specification site, with 3.19 upcoming.[^spec] The editor sends what the user has open and changed; the server answers with diagnostics, completions and locations.

The server needs to see your project the way the compiler does. That is the source of most problems.

## Servers for the languages in this section

| Language | Server | Notes |
|---|---|---|
| Go | `gopls`, the language server for Go | Integrated into LSP-compatible editors; you should not need to interact with it directly[^gopls] |
| Rust | `rust-analyzer` | Wants the standard library source; it tries to install it, or you can run `rustup component add rust-src`[^ra] |
| C and C++ | `clangd` | Needs `compile_commands.json`, which provides compile commands for every source file; CMake writes it with `-DCMAKE_EXPORT_COMPILE_COMMANDS=1`[^clangd] |
| Python | Several; Pyright is a static type checker for Python[^pyright] | Point it at the project's virtual environment. See [Python Virtual Environments](python/python_virtual_environments.md) |

Other languages in this section have servers too (Kotlin, C#, Swift, Zig, Lua); look them up in each language's own documentation and do not assume an editor bundles one.

## Editors

VS Code documents a language server extension guide for extension authors.[^vscode] Neovim documents a built-in LSP client and framework.[^nvim] The point is that the server is the same in both: pick the editor you like, then install the server for each language.

## Troubleshooting checklist

1. **Wrong errors for C or C++:** the server has no compile commands, or stale ones. Regenerate `compile_commands.json` and check it is where clangd looks.[^clangd]
2. **Wrong errors for Python:** the server is using a different interpreter than your project. Select the project's virtual environment.
3. **Missing standard library in Rust:** install `rust-src`.[^ra]
4. **Editor and CI disagree:** the editor's server version differs from the build's toolchain version. Pin both. See [Rust](rust.md) and [C++](cpp.md) for the version notes.
5. **Slow or stuck:** a server indexes the whole project. Exclude build output and vendored directories, and restart the server after large changes such as switching branches.
6. **Crashing server:** clients are expected to restart a server that exits unexpectedly, but not endlessly;[^spec] read the server's log before blaming the editor.

## Habits

- Treat the server's diagnostics as a convenience, not as the build. The compiler and CI are the authority.
- Keep formatter and linter configuration in the repository so every editor behaves the same.
- Format on save with the language's standard formatter (`gofmt`, `rustfmt`, `clang-format`, `ruff format`), and keep that setting out of personal editor config where the project can enforce it.

## References

[^overview]: Microsoft, *Language Server Protocol Overview*. https://microsoft.github.io/language-server-protocol/overviews/lsp/overview/ (accessed 2026-12-11).
[^spec]: Microsoft, *Language Server Protocol Specification 3.18*. https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/ (accessed 2026-12-11).
[^gopls]: The Go Authors, *Gopls: The language server for Go*. https://go.dev/gopls/ (accessed 2026-12-11).
[^ra]: rust-analyzer team, *rust-analyzer*, Installation. https://rust-analyzer.github.io/book/installation.html (accessed 2026-12-11).
[^clangd]: LLVM project, *clangd*, Installation. https://clangd.llvm.org/installation.html (accessed 2026-12-11).
[^pyright]: Microsoft, *Pyright*, GitHub. https://github.com/microsoft/pyright (accessed 2026-12-11).
[^vscode]: Microsoft, *Language Server Extension Guide*, Visual Studio Code Extension API. https://code.visualstudio.com/api/language-extensions/language-server-extension-guide (accessed 2026-12-11).
[^nvim]: Neovim contributors, *LSP client/framework*, Neovim documentation. https://neovim.io/doc/user/lsp/ (accessed 2026-12-11).
