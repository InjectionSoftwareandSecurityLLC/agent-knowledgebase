---
name: rust_project
description: >
  Start or work on a Rust project: Cargo layout, editions, error types, the
  checks to run, and where unsafe is allowed. Use whenever Rust is written,
  reviewed or added to a project.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/languages/rust.md
  - ../../../../wiki/engineering/languages/error_handling_compared.md
  - ../../../../wiki/engineering/languages/memory_management_compared.md
  - ../../../../wiki/engineering/languages/calling_between_languages.md
external: []
---

# Rust Project

**Use this when:** Rust code is written, changed or reviewed, or a new Rust crate is started. Scope: universal, but an existing project's edition, layout and lint settings win.

## Rules
- **New project:** `cargo new <name>` (add `--lib` for a library). It writes the 2024 edition by default; never leave `edition` out of `Cargo.toml`, since a missing key means 2015.
- **Pin the minimum Rust version** with `rust-version` in `Cargo.toml`, and build with that version in CI.
- **Commit `Cargo.lock`** for applications and when in doubt; the Cargo guide recommends it.
- **Errors:** return `Result<T, E>`; use `?` to propagate. A library defines an error enum with `Display` and `From` impls so callers can match. `panic!`, `unwrap()` and `expect()` are for bugs and tests, not for expected failures.
- **Ownership first:** pass `&T` or `&mut T` unless the callee must keep the value; clone a small value rather than fight lifetimes; use indices instead of references in graph-like data.
- **`unsafe`:** only for FFI or a proven need, in the smallest block, behind a safe function, with a comment saying why it is sound. `unsafe extern "C"` for foreign declarations (edition 2024), `#[unsafe(no_mangle)]` for exports.
- **Integer overflow panics in debug and wraps in release.** Use `checked_`, `wrapping_`, `saturating_` or `overflowing_` operations where overflow is possible, and do not rely on wrapping by accident.
- **Dependencies:** each one is added deliberately; check how it is maintained before depending on it.

## Steps
1. Edit loop: `cargo check`. Before commit: `cargo fmt`, `cargo clippy -- -D warnings`, `cargo test`.
2. Release build: `cargo build --release`; run the tests in release mode too (`cargo test --release`) if overflow or optimisation could change behaviour.
3. For a crate that exposes a C interface: a `cdylib` or `staticlib` crate type, `extern "C"` functions, and a header written or generated and committed.
4. CI runs the same four commands as step 1 and 2 on the pinned Rust version and on stable.

## Decisions
- If the borrow checker rejects a design repeatedly → change the data shape (indices, owned values, a small clone) before adding `Rc<RefCell<...>>` or lifetimes everywhere.
- If an error type must hold many causes → an enum for libraries, a boxed trait object in application `main` code.
- If a project needs C or Go interop → read the calling-between-languages article first; keep the boundary to plain numbers and pointers.
- If the project is on an older edition → keep it, and migrate as its own change.
- If unsure → grill the maintainer.
