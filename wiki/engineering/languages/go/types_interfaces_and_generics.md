---
title: Types, Interfaces and Generics in Go
summary: How Go's interfaces are satisfied implicitly, how method sets and receivers interact, the nil-interface trap, and when generics and generic methods are worth using.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Types, Interfaces and Generics in Go

> **In short:** A type satisfies an interface by having the methods; nothing is declared. Define interfaces where they are used, keep them small, and return concrete types. Use generics for code that works the same on many types (containers and helpers over slices, maps and channels); when all you need is to call a method, use an interface.

Go has structs, named types and interfaces, and since 1.18 type parameters. The language is small, and most of the skill is in choosing between a few options.

## Interfaces are satisfied implicitly

An interface type defines a set of types. In its basic form it lists methods, and the set is the types that implement all of them.[^spec] A type never says it implements anything; if it has the methods, it does. That lets the code that *uses* a behaviour define the interface, after the fact, without the implementer knowing.

The Go code review guidance draws a rule from this: interfaces generally belong in the package that uses values of the interface type, and the implementing package should return concrete types, so that new methods can be added without large refactors. It also advises against defining interfaces on the implementor's side "for mocking".[^review] Small interfaces such as `io.Reader` (one method) are easy to satisfy and to fake in a test. In the Go team's words, if all you need to do with a value is call a method, use an interface type, not a type parameter.[^when]

## Methods, receivers and method sets

A method has a receiver, which behaves like a first argument. The FAQ gives the questions for choosing a pointer receiver:[^faq]

1. Does the method need to modify the receiver? Then it must be a pointer.
2. Is the receiver large enough that copying is costly? Then a pointer is cheaper.
3. Consistency: if some methods need pointer receivers, the rest should have them too, so the method set doesn't depend on how the type is used.

Method sets decide which types satisfy an interface. The method set of a defined type `T` has the methods declared with receiver `T`; the method set of `*T` has those declared with receiver `*T` or `T`.[^spec] So if `Close` has a pointer receiver, a plain `T` value does not implement `io.Closer`, but `*T` does.

## The nil interface trap

An interface value holds a pair: a dynamic type and a value. It is nil only when both are unset, so storing a nil pointer of type `*T` in an interface produces a non-nil interface.[^faq] The classic way to hit this is a function that returns a concrete error pointer through an `error` result:

<!-- check: run -->
```go
package main

import (
	"fmt"
)

type MyError struct{ Code int }

func (e *MyError) Error() string { return fmt.Sprintf("code %d", e.Code) }

// find returns a *MyError, which may be nil.
func find(ok bool) *MyError {
	if ok {
		return nil
	}
	return &MyError{Code: 404}
}

func wrong() error {
	return find(true) // nil *MyError stored in a non-nil error interface
}

func right() error {
	if err := find(true); err != nil {
		return err
	}
	return nil
}

func main() {
	fmt.Println(wrong() == nil)
	fmt.Println(right() == nil)
}
```

<!-- check: output -->
```text
false
true
```

`wrong` returns `false` for `== nil`, because the interface holds `(*MyError, nil)`. Declare a function's error result as `error` and return a literal `nil` on success.

## Generics

A function or type can take type parameters, each with a constraint: an interface that says which types are allowed.[^intro] A constraint can list methods, or a *type set* written as a union such as `~int | ~int64 | ~float64`, where `~T` means every type whose underlying type is `T`.[^spec] `any` allows everything, and `comparable` is the constraint for types whose values can be compared with `==`, as a map's key type must be.[^spec] Type inference usually lets the caller leave out the type arguments.[^intro]

<!-- check: run -->
```go
package main

import (
	"cmp"
	"fmt"
	"slices"
)

// Number is a constraint: a set of types, not a set of methods.
type Number interface {
	~int | ~int64 | ~float64
}

func Sum[T Number](xs []T) T {
	var total T
	for _, x := range xs {
		total += x
	}
	return total
}

// Stack is a generic type whose zero value is ready to use.
type Stack[T any] struct{ items []T }

func (s *Stack[T]) Push(v T) { s.items = append(s.items, v) }

func (s *Stack[T]) Pop() (T, bool) {
	var zero T
	if len(s.items) == 0 {
		return zero, false
	}
	v := s.items[len(s.items)-1]
	s.items = s.items[:len(s.items)-1]
	return v, true
}

type Celsius float64

func main() {
	fmt.Println(Sum([]int{1, 2, 3}))
	fmt.Println(Sum([]Celsius{1.5, 2.5})) // ~float64 admits Celsius

	var s Stack[string]
	s.Push("a")
	s.Push("b")
	v, _ := s.Pop()
	fmt.Println(v)

	// Standard-library generics cover most needs: no hand-written Max needed.
	fmt.Println(slices.MaxFunc([]string{"go", "gopher", "c"}, func(a, b string) int {
		return cmp.Compare(len(a), len(b))
	}))
}
```

<!-- check: output -->
```text
6
4
b
gopher
```

### When to use them

The Go team's advice is to write code, not types: if you start by defining constraints, you are probably on the wrong path; start with functions, and add type parameters when it's clear they'd help.[^when] Cases where they help:[^when]

- Functions over the language's container types (slices, maps, channels) whose code doesn't depend on the element type.
- General-purpose data structures, such as a tree or set, where a type parameter avoids storing values as interfaces.
- Several types that would otherwise share identical method bodies.

And cases where they don't: where an interface already says what you need, as with `io.Reader`, and where each type needs a different implementation, which is a job for a method or a type switch.[^when] The `slices`, `maps` and `cmp` packages already hold the common generic helpers, so check them before writing one.

### Recent changes

- Go 1.24 fully supports generic type aliases.[^go124]
- Go 1.26 lifted the restriction that a generic type may not refer to itself in its own type parameter list. It also lets `new` take an expression, such as `new(yearsSince(born))`, which suits optional pointer fields in JSON structs.[^go126]
- **Go 1.27 supports generic methods:** a method may declare its own type parameters. Interface methods can't, and a generic method can't implement an interface method.[^go127] A module must say `go 1.27` or later; with an older `go` line the compiler reports an error that generic methods require go1.27 or later. Before this, such a function had to be a package-level function.

<!-- check: skip: needs go 1.27 in go.mod; the checker's module says go 1.26. Compiled and run separately with Go 1.27.2 -->
```go
package main

import "fmt"

type Set[T comparable] struct{ m map[T]struct{} }

func NewSet[T comparable]() *Set[T] { return &Set[T]{m: map[T]struct{}{}} }

func (s *Set[T]) Add(v T) { s.m[v] = struct{}{} }

// Map is a generic method: it declares its own type parameter U.
func (s *Set[T]) Map[U comparable](f func(T) U) *Set[U] {
	out := NewSet[U]()
	for v := range s.m {
		out.Add(f(v))
	}
	return out
}

func main() {
	s := NewSet[int]()
	s.Add(1)
	s.Add(2)
	s.Add(3)
	parity := s.Map(func(n int) string {
		if n%2 == 0 {
			return "even"
		}
		return "odd"
	})
	fmt.Println(len(parity.m))
}
```

The program prints `2`, since `1` and `3` map to "odd" and `2` to "even".

## Smaller points

- **Zero values:** Effective Go advises designing data structures so the zero value of each type can be used without further initialization, as with `sync.Mutex` or the `Stack` above.[^effective]
- **Don't pass pointers to interfaces or strings** to save copying; the review guidance notes that the value itself is a fixed size.[^review]
- **Embedding** promotes the embedded type's methods into the outer type's method set.[^spec]

## References

[^spec]: The Go Authors, *The Go Programming Language Specification*, Interface types and Method sets. https://go.dev/ref/spec (accessed 2026-12-11).
[^review]: The Go Authors, *Go Wiki: Go Code Review Comments*, Interfaces and Pass Values. https://go.dev/wiki/CodeReviewComments (accessed 2026-12-11).
[^when]: Ian Lance Taylor, *When To Use Generics*, The Go Blog, 2022. https://go.dev/blog/when-generics (accessed 2026-12-11).
[^effective]: The Go Authors, *Effective Go*, Allocation with new. https://go.dev/doc/effective_go (accessed 2026-12-11).
[^faq]: The Go Authors, *Go FAQ*. https://go.dev/doc/faq (accessed 2026-12-11).
[^intro]: Robert Griesemer and Ian Lance Taylor, *An Introduction To Generics*, The Go Blog, 2022. https://go.dev/blog/intro-generics (accessed 2026-12-11).
[^go124]: The Go Authors, *Go 1.24 Release Notes*, 2025. https://go.dev/doc/go1.24 (accessed 2026-12-11).
[^go126]: The Go Authors, *Go 1.26 Release Notes*, 2026. https://go.dev/doc/go1.26 (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, 2026. https://go.dev/doc/go1.27 (accessed 2026-12-11).
