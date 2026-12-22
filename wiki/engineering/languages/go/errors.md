---
title: Errors in Go
summary: How Go's error values work, when to wrap them, how to check for a specific one, and where panic belongs.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Errors in Go

> **In short:** A Go error is an ordinary value that a function returns and its caller checks. Wrap it with `%w` when callers may depend on the cause, and with `%v` when the cause is an internal detail. Check with `errors.Is` (a particular value) or `errors.AsType` (a particular type), never by comparing text.

Go has no exceptions for everyday failures. A function that can fail returns an `error` as its last result, and the caller decides what to do. That makes failure paths visible in the code, and it turns a design question into a daily one: how much should this error tell the caller?

## An error is a value

Anything with an `Error() string` method is an error. There are three usual ways to make one:

| Kind | Looks like | Use it when |
|---|---|---|
| Plain | `errors.New("empty name")` or `fmt.Errorf(...)` | The caller only needs to know that it failed, and a person will read why |
| Sentinel | `var ErrNotFound = errors.New("not found")` | Callers need to recognise this one case |
| Type | `type ParseError struct { Line int; Err error }` | Callers need data from the failure, such as a line number |

The Go project's review guide asks that errors be checked rather than discarded with `_`, and that error strings not be capitalised or end with punctuation, "since they are usually printed following other context".[^review]

## Adding context

Each layer usually knows something the one below didn't: which file, which user. `fmt.Errorf` adds it. With `%w` the result also *wraps* the original, so code further up can still find it. With `%v` only the text survives.[^fmt]

<!-- check: run -->
```go
package main

import (
	"errors"
	"fmt"
	"io/fs"
	"os"
)

func readConfig(path string) ([]byte, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("read config: %w", err)
	}
	return data, nil
}

func main() {
	_, err := readConfig("missing.toml")
	fmt.Println(err)
	fmt.Println(errors.Is(err, fs.ErrNotExist))

	if pathErr, ok := errors.AsType[*fs.PathError](err); ok {
		fmt.Println("path:", pathErr.Path)
	}
}
```

<!-- check: output -->
```text
read config: open missing.toml: no such file or directory
true
path: missing.toml
```

## To wrap or not to wrap

Wrapping is a promise. The Go blog puts it plainly: "wrapping an error makes that error part of your API".[^wrap] If a lookup function wraps `sql.ErrNoRows`, callers may start checking for it, and the function can't later move to a different database package without breaking them.[^wrap]

The same article gives the test: "Wrap an error to expose it to callers. Do not wrap an error when doing so would expose implementation details."[^wrap] So:

- **The caller supplied the thing that failed** (a path, a reader): wrap with `%w`. They know about it already.
- **The failure comes from something you chose internally** (a database, a library): translate it into your own sentinel or type, or use `%v`.

## Checking for a particular error

A wrapped error isn't equal to the one inside it, so `err == ErrNotFound` fails as soon as someone adds context. Three functions search the whole chain instead:

| Function | Answers |
|---|---|
| `errors.Is(err, target)` | Is this particular value anywhere in there? |
| `errors.As(err, &target)` | The same, through a pointer you declare first |

`AsType` arrived in Go 1.26. The release notes call it "a generic version of As. It is type-safe, faster, and, in most cases, easier to use."[^go126] Code that must build with an older Go uses `As`.

## Several errors at once

`errors.Join` combines errors, drops the nil ones, and returns nil if nothing is left.[^errors] That suits work that should carry on after a failure and report everything at the end, such as validating every field of a form. `Is`, `As` and `AsType` look inside each joined error, depth first.[^errors]

## Where panic belongs

A panic unwinds the goroutine, running its deferred functions, and ends the whole program if nothing recovers it.[^panic] The review guide says not to use it for normal error handling.[^review] Some packages do use it internally, to jump out of deep recursion, but by convention a package's "external API still presents explicit error return values".[^panic]

A panic can only be recovered by a deferred function in the same goroutine. Starting a goroutine therefore means deciding what happens if it panics: a recover in the caller won't catch it.

<!-- check: fails -->
```go
package main

import "time"

func main() {
	defer func() { _ = recover() }() // doesn't help: different goroutine
	go func() { panic("boom") }()
	time.Sleep(time.Second)
}
```

## Will the syntax change?

The repeated `if err != nil` is a common complaint, and the Go team considered several designs to shorten it. In 2025 it announced that "[f]or the foreseeable future, the Go team will stop pursuing syntactic language changes for error handling".[^syntax]

## Further reading

- Damien Neil and Jonathan Amsterdam, [*Working with Errors in Go 1.13*](https://go.dev/blog/go1.13-errors): the full reasoning behind wrapping, and the best next read.
- The Go Authors, [*Package errors*](https://pkg.go.dev/errors): short, with runnable examples of each function.

## References

[^review]: The Go Authors, *Go Wiki: Go Code Review Comments*, sections Error Strings, Handle Errors and Don't Panic. https://go.dev/wiki/CodeReviewComments (accessed 2026-12-11).
[^fmt]: The Go Authors, *Package fmt*, Errorf. https://pkg.go.dev/fmt#Errorf (accessed 2026-12-11).
[^wrap]: Damien Neil and Jonathan Amsterdam, *Working with Errors in Go 1.13*, The Go Blog, 2019. https://go.dev/blog/go1.13-errors (accessed 2026-12-11).
[^errors]: The Go Authors, *Package errors*. https://pkg.go.dev/errors (accessed 2026-12-11).
[^go126]: The Go Authors, *Go 1.26 Release Notes*, 2026. https://go.dev/doc/go1.26 (accessed 2026-12-11).
[^panic]: Andrew Gerrand, *Defer, Panic, and Recover*, The Go Blog, 2010. https://go.dev/blog/defer-panic-and-recover (accessed 2026-12-11).
[^syntax]: Robert Griesemer, *[ On | No ] syntactic support for error handling*, The Go Blog, 2025. https://go.dev/blog/error-syntax (accessed 2026-12-11).
