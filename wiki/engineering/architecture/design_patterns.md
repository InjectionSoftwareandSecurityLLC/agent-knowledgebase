---
title: Design Patterns
summary: Which classic object-oriented design patterns still earn their place, which have dissolved into language features in Go and Python, and the idioms that replace them.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
external: []
last_verified: 2026-12-11
---

# Design Patterns

> **In short:** A design pattern is a named solution to a problem that keeps recurring. The 1990s catalogue of 23 object-oriented patterns was written around the limits of C++ and Smalltalk-era languages, and many of them shrink to a function, a module or a language feature in Go and Python. The names remain useful as shared vocabulary. The mistake to avoid is building the full class diagram when a function value would do.

The best-known catalogue is *Design Patterns* by Gamma, Helm, Johnson and Vlissides (1995).[^norvig] In 1996 Peter Norvig studied it and reported that 16 of the 23 patterns have qualitatively simpler implementations in Lisp or Dylan than in C++, for at least some uses of each, because those languages have first-class functions, first-class types, macros and similar features.[^norvig] His slides group them: Command, Strategy, Template-Method and Visitor become simpler with first-class functions; Abstract-Factory, Flyweight, Factory-Method, State, Proxy and Chain-of-Responsibility with first-class types; Interpreter and Iterator with macros.[^norvig]

Norvig was talking about Lisp and Dylan, not Go or Python. The conclusion that carries over is the general one: **a pattern is partly a workaround for a missing language feature, so check what your language already gives you.** Both Go and Python have first-class functions.

## Patterns that mostly dissolve

| Pattern | What to do instead | Language note |
|---|---|---|
| Strategy | Pass a function | Python: any callable. Go: a func value, or an interface with one method |
| Command | A function or closure, perhaps stored in a slice | Both |
| Template method | Pass the varying step as a function argument | Both |
| Iterator | Use the language's own iteration | Python's iteration protocol and generators; Go `range`, which can loop over functions since Go 1.23[^go123] (see [Go slices, maps and strings](../languages/go/slices_maps_and_strings.md) and [Python data model and iteration](../languages/python/data_model_and_iteration.md)) |
| Factory method | A plain constructor function, such as `NewServer(...)` | Both |
| Singleton | A module-level object (Python) or a value created in `main` and passed in (Go) | See below |

A Strategy in Python needs no class hierarchy, because a function is already an object:

<!-- check: run -->
```python
from dataclasses import dataclass

# Strategy: a family of interchangeable algorithms. In Python a function is
# already an object, so no interface or class hierarchy is needed.


def flat(total):
    return total


def member(total):
    return total * 0.9


@dataclass
class Checkout:
    pricing: object = flat  # any callable taking and returning a number

    def charge(self, total):
        return self.pricing(total)


print(Checkout().charge(100))
print(Checkout(pricing=member).charge(100))
print(Checkout(pricing=lambda t: t - 5).charge(100))
```

<!-- check: output -->
```text
100
90.0
95
```

### Singleton and global state

Norvig describes the Singleton pattern in dynamic languages as memoisation, creating the one object on first use.[^norvig] Python gives a simpler version: the first import of a module runs it and caches it in `sys.modules`, so later imports find the same object.[^import] A module-level instance is therefore a singleton without ceremony.

The harder question is whether you want one at all. A global that holds state makes tests depend on each other and hides what code needs. The usual better answer is to create the object once, at the program's entry point, and pass it to what needs it. That leads to the next pattern.

## Patterns that still earn their place

**Dependency injection.** Fowler's description: a separate object, an assembler, populates a field in a class with an appropriate implementation of the interface it needs.[^di] He distinguishes this from a service locator and says the choice between them is less important than the principle of separating service configuration from the use of services.[^di] In Go and Python this needs no framework: take the dependency as a constructor parameter. It is what makes the hexagonal style in [architectural styles](architectural_styles.md) work, and it makes tests simple: pass a fake.

**Adapter and facade.** Wrapping a foreign API behind your own small interface keeps its vocabulary out of your code. This is the tactical form of the anti-corruption layer in [domain modeling](domain_modeling.md).

**Decorator and middleware.** Wrapping a function or handler to add behaviour such as logging, timing or retries. Python has decorator syntax for it; in Go, a function that takes a handler and returns a handler is the same idea.

**Observer.** Still needed when one thing changes and others must react. In Go, channels often replace the subscriber list; across processes it becomes event notification (see [architectural styles](architectural_styles.md)).

**State machine.** Not a catalogue pattern in the same sense, but the explicit table of legal transitions in [domain modeling](domain_modeling.md) is the most valuable pattern most business code is missing.

## Go idioms that replace patterns

**Interfaces belong to the consumer.** Go's review guidance says interfaces generally belong in the package that uses values of the interface type, not the package that implements them, and that the implementing package should return concrete types.[^review] It also says not to define interfaces before they are used, because without a realistic usage it is hard to see whether an interface is needed or what methods it should have.[^review] That is the opposite of the habit of writing an interface for every class.

**Functional options.** Instead of a builder or a constructor with many parameters, accept a variadic list of option functions. Rob Pike described the technique in 2014, with options as functions that set a value on the object being configured.[^pike]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"time"
)

type Server struct {
	addr    string
	timeout time.Duration
}

type Option func(*Server)

func WithTimeout(d time.Duration) Option { return func(s *Server) { s.timeout = d } }

func NewServer(addr string, opts ...Option) *Server {
	s := &Server{addr: addr, timeout: 30 * time.Second} // sensible default
	for _, opt := range opts {
		opt(s)
	}
	return s
}

func main() {
	fmt.Println(NewServer(":8080").timeout)
	fmt.Println(NewServer(":8080", WithTimeout(5*time.Second)).timeout)
}
```

<!-- check: output -->
```text
30s
5s
```

Options keep the common call short and let a library add settings later without breaking callers. For two or three parameters, a plain struct of settings is simpler.

## Using patterns well

- **Start from the problem, not the pattern.** If you cannot say what pain the pattern removes, leave it out.
- **Use the names for communication.** Saying *this is an adapter over the payment API* saves a paragraph.
- **Don't force a pattern across languages.** A Java-style abstract factory in Python is a sign of translation, not design.
- **Let a second use justify the abstraction.** One implementation behind an interface is usually indirection with no benefit.

## Further reading

- Peter Norvig, [*Design Patterns in Dynamic Languages*](https://norvig.com/design-patterns/design-patterns.pdf): the slides, with the pattern-by-pattern argument.
- Martin Fowler, [*Inversion of Control Containers and the Dependency Injection pattern*](https://martinfowler.com/articles/injection.html).

## References

[^norvig]: Peter Norvig, *Design Patterns in Dynamic Languages*, slides, Object World, 5 May 1996. https://norvig.com/design-patterns/design-patterns.pdf (accessed 2026-12-11).
[^import]: Python Software Foundation, *The import system*, section The module cache, Python 3.15 documentation. https://docs.python.org/3/reference/import.html (accessed 2026-12-11).
[^di]: Martin Fowler, *Inversion of Control Containers and the Dependency Injection pattern*. https://martinfowler.com/articles/injection.html (accessed 2026-12-11).
[^review]: The Go Authors, *Go Wiki: Go Code Review Comments*, section Interfaces. https://go.dev/wiki/CodeReviewComments (accessed 2026-12-11).
[^go123]: The Go Authors, *Go 1.23 Release Notes*. https://go.dev/doc/go1.23 (accessed 2026-12-11).
[^pike]: Rob Pike, *Self-referential functions and the design of options*, command center (blog), 24 January 2014. https://commandcenter.blogspot.com/2014/01/self-referential-functions-and-design.html (accessed 2026-12-11).
