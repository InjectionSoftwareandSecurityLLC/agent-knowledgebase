---
title: Rust
summary: "What Rust is for, how ownership, borrowing and Result work, what Cargo and the toolchain do, and the traps that cost new users the most time."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/rust_project/SKILL.md
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Rust

> **In short:** Rust is a compiled language with no garbage collector. A set of ownership and borrowing rules, checked at compile time, replaces both manual freeing and a collector. The price is a steeper start; the return is that the compiler rejects dangling references and data races in safe Rust. The current stable release is 1.100.1.[^home]

The Rust project describes the language as one for building reliable and efficient software, and notes that having no runtime or garbage collector lets it power performance-critical services and run on embedded devices.[^home] It sits in the same niche as C and C++, with the compiler taking over much of the checking that a C programmer does by hand. For comparison with the others see [Choosing a Language](choosing_a_language.md).

## Ownership and borrowing

The three rules (one owner per value, one owner at a time, drop at end of scope) and the borrowing rule (either one mutable reference or any number of shared ones at any given time) are explained in [Memory Management Compared](memory_management_compared.md).[^own] The Rust book says the borrowing rule is what lets Rust prevent data races at compile time.[^borrow] Lifetimes are the compiler's tracking of how long a reference stays valid; their main aim, the book says, is to prevent dangling references.[^life]

Here the compiler refuses a program that mutates a vector while holding a reference into it:

<!-- check: fails -->
```rust
fn main() {
    let mut v = vec![1, 2, 3];
    let first = &v[0];
    v.push(4);
    println!("{first}");
}
```

The `push` may reallocate and leave `first` pointing at freed memory, so the borrow checker rejects it. Copying the value out first (`let first = v[0];`) fixes it.

Types that are not safe to share between threads are rejected the same way: the `Send` and `Sync` traits mark which types may move or be shared across threads, and the compiler enforces them.[^send] That is the basis of the book's chapter on fearless concurrency, and it is explained for all languages in [Concurrency Models](../fundamentals/concurrency_models.md).

## Errors

Rust has no exceptions. Recoverable errors are `Result<T, E>` values and unrecoverable ones use `panic!`.[^err] The `?` operator returns an error to the caller early and otherwise gives the success value.[^q] A library defines its own error type so callers can match on it:

<!-- check: run -->
```rust
use std::fmt;
use std::num::ParseIntError;

#[derive(Debug)]
enum ConfigError {
    Missing(&'static str),
    BadPort(ParseIntError),
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            ConfigError::Missing(key) => write!(f, "missing key {key}"),
            ConfigError::BadPort(e) => write!(f, "bad port: {e}"),
        }
    }
}

impl From<ParseIntError> for ConfigError {
    fn from(e: ParseIntError) -> Self {
        ConfigError::BadPort(e)
    }
}

fn port(text: Option<&str>) -> Result<u16, ConfigError> {
    let text = text.ok_or(ConfigError::Missing("port"))?;
    Ok(text.parse::<u16>()?)
}

fn main() {
    for input in [Some("8080"), Some("http"), None] {
        match port(input) {
            Ok(p) => println!("port {p}"),
            Err(e) => println!("error: {e}"),
        }
    }
}
```

<!-- check: output -->
```text
port 8080
error: bad port: invalid digit found in string
error: missing key port
```

The `From` implementation is what lets `?` convert a `ParseIntError` into the function's own error type. For the style comparison with other languages see [Error Handling Compared](error_handling_compared.md).

## Toolchain

| Tool | Does |
|---|---|
| `rustup` | Installs and switches Rust versions and components; the book's installation route[^install] |
| `cargo new`, `cargo build`, `cargo run` | Create, build and run a project |
| `cargo check` | Compiles to check the code without producing an executable, which is faster[^cargo] |
| `cargo build --release` | An optimized build |
| `cargo test` | Runs unit, integration and doc tests |
| `cargo fmt`, `cargo clippy` | Formatting, and a collection of lints that catch common mistakes[^clippy] |

`Cargo.toml` holds the manifest. Its `edition` key selects the language edition; `cargo new` currently writes 2024, and a manifest with no edition is treated as 2015.[^manifest] Editions are Rust's way of introducing changes that would not otherwise be backwards compatible.[^edition] The Cargo guide's advice when in doubt is to commit `Cargo.lock`.[^lock]

## Traps

- **Overflow differs between profiles.** In a debug build integer overflow panics. In a release build it wraps with two's complement behaviour, and relying on that wrapping is considered an error; use `checked_`, `wrapping_`, `saturating_` or `overflowing_` methods when the behaviour is intended.[^overflow]
- **`unsafe` does not mean *unchecked everything*.** It unlocks five specific actions, including dereferencing a raw pointer and calling an unsafe function; it does not turn off the borrow checker.[^unsafe] Keep it in small blocks behind a safe function whose contract you can state. See [Calling Between Languages](calling_between_languages.md).
- **`Rc` and cycles.** Reference-counted pointers can leak through cycles, just as in other reference-counted languages.[^rc]
- **Fighting the borrow checker** usually means the data structure wants a different shape: indices instead of references, or cloning a small value, rather than lifetimes everywhere.
- **Compile times** are longer than for Go. `cargo check` in the edit loop and the full build in CI is the usual compromise.

## References

[^home]: The Rust Project, *Rust Programming Language*, home page (Version 1.100.1). https://www.rust-lang.org/ (accessed 2026-12-11).
[^own]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 4.1, What Is Ownership? https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html (accessed 2026-12-11).
[^borrow]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 4.2, References and Borrowing. https://doc.rust-lang.org/book/ch04-02-references-and-borrowing.html (accessed 2026-12-11).
[^life]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 10.3, Validating References with Lifetimes. https://doc.rust-lang.org/book/ch10-03-lifetime-syntax.html (accessed 2026-12-11).
[^send]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 16.4, Extensible Concurrency with Send and Sync. https://doc.rust-lang.org/book/ch16-04-extensible-concurrency-sync-and-send.html (accessed 2026-12-11).
[^err]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 9, Error Handling. https://doc.rust-lang.org/book/ch09-00-error-handling.html (accessed 2026-12-11).
[^q]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 9.2, Recoverable Errors with Result. https://doc.rust-lang.org/book/ch09-02-recoverable-errors-with-result.html (accessed 2026-12-11).
[^install]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 1.1, Installation. https://doc.rust-lang.org/book/ch01-01-installation.html (accessed 2026-12-11).
[^cargo]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 1.3, Hello, Cargo! https://doc.rust-lang.org/book/ch01-03-hello-cargo.html (accessed 2026-12-11).
[^clippy]: The Rust Project, *Clippy Documentation*. https://doc.rust-lang.org/clippy/ (accessed 2026-12-11).
[^manifest]: The Cargo team, *The Manifest Format*, The Cargo Book. https://doc.rust-lang.org/cargo/reference/manifest.html (accessed 2026-12-11).
[^edition]: The Rust Project, *The Rust Edition Guide*, Introduction. https://doc.rust-lang.org/edition-guide/introduction.html (accessed 2026-12-11).
[^lock]: The Cargo team, *Cargo.toml vs Cargo.lock*, The Cargo Book. https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html (accessed 2026-12-11).
[^overflow]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 3.2, Data Types, Integer Overflow. https://doc.rust-lang.org/book/ch03-02-data-types.html (accessed 2026-12-11).
[^unsafe]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 20.1, Unsafe Rust. https://doc.rust-lang.org/book/ch20-01-unsafe-rust.html (accessed 2026-12-11).
[^rc]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 15.6, Reference Cycles Can Leak Memory. https://doc.rust-lang.org/book/ch15-06-reference-cycles.html (accessed 2026-12-11).
