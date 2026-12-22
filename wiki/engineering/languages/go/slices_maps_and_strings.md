---
title: Slices, Maps and Strings in Go
summary: How slices share memory and when append overwrites, how maps behave, and how strings relate to bytes and runes, with the standard-library helpers that remove most hand-written loops.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Slices, Maps and Strings in Go

> **In short:** A slice is a window onto an array, so copies and sub-slices can share memory, and `append` may or may not allocate. A map has no defined order and cannot be written when nil. A string is immutable bytes, usually UTF-8, and indexing it gives bytes, not characters. The `slices`, `maps` and `strings` packages cover most routine work.

These three types make up most of the data in a Go program, and each has a behaviour that surprises programmers who come from other languages.

## Slices

A slice is a descriptor for a contiguous segment of an underlying array.[^spec] It has a length and a capacity, and the zero value is nil, for which both are 0.[^intro] Slicing (`s[2:5]`) makes a new descriptor over the *same* array. Writes through one are visible through the other.

### append and shared arrays

`append` adds elements. If the capacity is too small it allocates a new, larger array; otherwise it reuses the existing one.[^spec] The second case is the trap: two slices built by appending to the same base, with spare capacity, write into the same memory. Two ways to avoid this are to copy first (`slices.Clone`), or to cap the capacity so an append must allocate, with a full slice expression `s[:n:n]` or `slices.Clip`, which returns `s[:len(s):len(s)]`.[^spec][^slices]

Always assign the result: `s = append(s, x)`. The returned slice may point at a new array.

### Memory kept alive

A small slice of a large array keeps the whole array reachable. The Go blog's example is a function that returns a few bytes of a file's contents; the garbage collector can't release the file's array while the slice exists, and the fix is to copy the bytes into a new slice.[^intro] The same applies to substrings of large strings.

### The helpers

Since Go 1.21 the `slices` package holds the common operations: `Sort`, `BinarySearch`, `Contains`, `Index`, `Clone`, `Compact` (like Unix `uniq`), `Delete` and `Reverse`.[^slices][^go121] `Delete`, `DeleteFunc` and `Compact` zero the elements between the new length and the original length, so removed pointers don't keep objects alive.[^slices] Go 1.21 also added the built-in `min`, `max` and `clear`; `clear` empties a map and zeroes a slice's elements.[^go121][^spec] Since Go 1.23, functions like `slices.Collect` and `slices.Sorted` work with iterators.[^go123]

## Maps

A map is an unordered set of key-value pairs. Key types must have `==` and `!=` fully defined, so slices, maps and functions can't be keys.[^spec]

- **Order is not specified,** and need not be the same from one iteration to the next.[^spec] Never rely on it. For stable output, sort the keys, which `slices.Sorted(maps.Keys(m))` does in one line (since Go 1.23).[^slices][^maps]
- **A nil map** reads as empty, but no elements may be added.[^spec] Assigning panics, as the last lines of the program below show. Create maps with `make` or a literal.
- **Changing a map while ranging over it** is allowed: an entry removed before it is reached is not produced, and an entry created during iteration may or may not be.[^spec]
- **Concurrent use is not safe.** A map written by one goroutine and touched by another is a data race; see [The Go memory model and data races](memory_model_and_data_races.md) and [Concurrency in Go](concurrency.md).
- `maps.Clone` and `maps.Copy` make shallow copies.[^maps]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"maps"
	"slices"
)

func main() {
	// append may write into the array that another slice still uses.
	base := make([]int, 3, 10)
	a := append(base, 1)
	b := append(base, 2) // same spare capacity: overwrites a[3]
	fmt.Println(a[3], b[3])

	// A full slice expression (or slices.Clip) caps the capacity,
	// so append must allocate a new array.
	base2 := make([]int, 3, 10)
	c := append(base2[:3:3], 1)
	d := append(base2[:3:3], 2)
	fmt.Println(c[3], d[3])

	// Map iteration order is unspecified; sort the keys for stable output.
	ages := map[string]int{"carol": 31, "alice": 29, "bob": 40}
	for _, name := range slices.Sorted(maps.Keys(ages)) {
		fmt.Println(name, ages[name])
	}

	// Reading from a nil map is fine; writing panics.
	var m map[string]int
	fmt.Println(m["missing"], len(m))
	defer func() { fmt.Println("recovered:", recover()) }()
	m["x"] = 1
}
```

<!-- check: output -->
```text
2 2
1 2
alice 29
bob 40
carol 31
0 0
recovered: assignment to entry in nil map
```

The first line shows the sharing bug: `a[3]` and `b[3]` are the same memory, so both read 2. The second line shows the full slice expression fixing it.

## Strings

A string is an immutable sequence of bytes: once created, its contents can't be changed.[^spec] The Go blog's article on strings stresses that a string may hold arbitrary bytes, not necessarily Unicode or UTF-8 text, and is equivalent to a read-only slice of bytes.[^strings] Source code is UTF-8, so string literals usually are too.

- `len(s)` is the number of **bytes**, and `s[i]` is a byte.
- `for i, r := range s` iterates over code points: `i` is the byte index where each starts, and `r` is a `rune`. An invalid UTF-8 sequence yields U+FFFD and advances one byte.[^spec]
- To count characters use `utf8.RuneCountInString`, or convert to `[]rune` when you need indexing. Note that a user-perceived character can span several runes, and Go makes no guarantee that strings are normalised.[^strings]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"strings"
	"unicode/utf8"
)

func main() {
	s := "héllo, 世界"
	fmt.Println(len(s), utf8.RuneCountInString(s))

	for i, r := range "aé世" {
		fmt.Printf("byte %d: %c (%d bytes)\n", i, r, utf8.RuneLen(r))
	}

	// Indexing gives bytes, not characters.
	fmt.Println(s[1], string([]rune(s)[1]))

	// Build a string in a loop with a Builder, not repeated +=.
	var sb strings.Builder
	for i := range 3 {
		fmt.Fprintf(&sb, "[%d]", i)
	}
	fmt.Println(sb.String())

	before, after, found := strings.Cut("key=value=more", "=")
	fmt.Println(before, after, found)
}
```

<!-- check: output -->
```text
14 9
byte 0: a (1 bytes)
byte 1: é (2 bytes)
byte 3: 世 (3 bytes)
195 é
[0][1][2]
key value=more true
```

### Building and splitting

`strings.Builder` builds a string efficiently with `Write` methods and minimises copying; its zero value is ready to use.[^stringspkg] Use it instead of `+=` in a loop. `strings.Cut` splits around the first separator and reports whether it was found,[^stringspkg] which replaces most `Index` plus slicing code. `strings.Fields` splits around runs of white space. Go 1.24 added iterator forms, `strings.Lines` and `strings.SplitSeq`, that avoid building the whole slice.[^go124] For bytes, the `bytes` package mirrors `strings`.

## References

[^spec]: The Go Authors, *The Go Programming Language Specification*, Slice types, Appending to and copying slices, For statements, Map types, Strings. https://go.dev/ref/spec (accessed 2026-12-11).
[^intro]: Andrew Gerrand, *Go Slices: usage and internals*, The Go Blog, 2011. https://go.dev/blog/slices-intro (accessed 2026-12-11).
[^slices]: The Go Authors, *Package slices*. https://pkg.go.dev/slices (accessed 2026-12-11).
[^maps]: The Go Authors, *Package maps*. https://pkg.go.dev/maps (accessed 2026-12-11).
[^go121]: The Go Authors, *Go 1.21 Release Notes*, 2023. https://go.dev/doc/go1.21 (accessed 2026-12-11).
[^go123]: The Go Authors, *Go 1.23 Release Notes*, 2024. https://go.dev/doc/go1.23 (accessed 2026-12-11).
[^go124]: The Go Authors, *Go 1.24 Release Notes*, 2025. https://go.dev/doc/go1.24 (accessed 2026-12-11).
[^strings]: Rob Pike, *Strings, bytes, runes and characters in Go*, The Go Blog, 2013. https://go.dev/blog/strings (accessed 2026-12-11).
[^stringspkg]: The Go Authors, *Package strings*. https://pkg.go.dev/strings (accessed 2026-12-11).
