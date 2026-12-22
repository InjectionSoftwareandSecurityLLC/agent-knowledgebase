---
title: Python's Data Model and Iteration
summary: How names, objects and mutability work in Python, how special methods hook your classes into the language, and how generators, context managers and dataclasses build on that.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/project_conventions/SKILL.md
  - ../../../../skills/engineering/languages/python/script_or_cli/SKILL.md
external: []
last_verified: 2026-12-11
---

# Python's Data Model and Iteration

> **In short:** Names refer to objects; assignment never copies. An object has an identity that never changes, a type, and a value that may. Most surprising Python behaviour comes from two objects being the same object, or from a default value created once. Special methods (`__eq__`, `__enter__` and the rest) are how your classes plug into operators, `with` and `for`. Generators, context managers and dataclasses are the three tools that remove the most boilerplate.

## Names and objects

The language reference says every object has an identity, a type and a value. The identity never changes once the object exists, and `is` compares identities. The type is unchangeable too. The value of some objects can change: those are mutable. Others, such as numbers, strings and tuples, are immutable.[^model]

Assignment binds a name to an object, and does not copy it. Passing an argument works the same way. The tutorial's footnote says "call by object reference" would describe it better than call by value or by reference: if you pass a mutable object, the caller sees changes the function makes to it.[^refs]

<!-- check: run -->
```python
a = [1, 2]
b = a
c = list(a)
b.append(3)
print(a, c, a is b, a is c, a == [1, 2, 3])

try:
    {[1]: 1}
except TypeError as e:
    print(e)
```

<!-- check: output -->
```text
[1, 2, 3] [1, 2] True False True
cannot use 'list' as a dict key (unhashable type: 'list')
```

`b` is the same list as `a`, so the append shows through both. `c` is a new list. `==` asks whether the values are equal, and `is` asks whether they are one object. Use `is` for `None` and for sentinel objects, and `==` for values. By default `==` falls back to identity: unless a class defines `__eq__`, two distinct instances are unequal.[^eq]

Mutable objects usually cannot be dictionary keys or set members. A class that defines `__eq__` without `__hash__` gets its `__hash__` set to `None`, so instances raise `TypeError` if hashed.[^hash]

## The default-argument trap

A default value is built once, when the `def` runs, and shared by every call. The tutorial warns that this matters when the default is a mutable object such as a list or dictionary.[^defaults]

<!-- check: run -->
```python
def add_tag(tag, tags=[]):
    tags.append(tag)
    return tags


def add_tag_fixed(tag, tags=None):
    if tags is None:
        tags = []
    tags.append(tag)
    return tags


print(add_tag("a"), add_tag("b"))
print(add_tag_fixed("a"), add_tag_fixed("b"))
```

<!-- check: output -->
```text
['a', 'b'] ['a', 'b']
['a'] ['b']
```

(The first line prints the same list twice, since both calls returned the one shared list.) Use `None` as the default and build the real value inside the function. Dataclasses have the same trap, and the answer there is `field(default_factory=list)`.[^dcdefault]

## Special methods

A class opts into language features by defining specially named methods. `==` calls `__eq__`, `<` calls `__lt__`, and `with` calls `__enter__` and `__exit__`.[^model] You rarely call these yourself. You define a few so your type behaves like a built-in one:

- `__repr__` for a debugging string, `__eq__` and `__hash__` for comparison and use as a key, `__iter__` and `__next__` for iteration, `__enter__` and `__exit__` for `with`.
- If `__exit__` is given an exception it may return a true value to suppress it. It should not re-raise the exception itself.[^model]

Do not rely on `__del__` for cleanup. The reference notes that objects are never explicitly destroyed, and an implementation may postpone garbage collection or omit it altogether.[^model] Use a context manager to release files, locks and connections.

## Generators

A generator is written like a function but uses `yield`. Each call to `next()` resumes it where it left off, with its local state intact.[^gen] The result is lazy: nothing runs until a value is asked for. That makes it the right shape for large inputs and for pipelines where each stage handles one item at a time.

<!-- check: run -->
```python
def read_numbers(lines):
    for line in lines:
        print("reading", line)
        yield int(line)


squares = (n * n for n in read_numbers(["1", "2", "3"]))
print("nothing read yet")
print(next(squares))
```

<!-- check: output -->
```text
nothing read yet
reading 1
1
```

Two cautions follow from laziness. A generator can be consumed only once, so a second loop over it sees nothing. And an error inside it shows up when the value is requested, not where the generator was created.

## Context managers

A `with` block runs setup, then the body, then cleanup, even if the body raises. You can write one as a class with `__enter__` and `__exit__`, or more briefly with `@contextlib.contextmanager` on a generator function that yields once. The stdlib docs show the pattern: acquire before the `yield`, release after it, in a `try`/`finally`.[^ctx] `contextlib.ExitStack` handles a variable number of managers.[^ctx]

## Dataclasses

`@dataclass` generates `__init__`, `__repr__` and `__eq__` from annotated fields.[^dc] Options worth knowing:

- `frozen=True` makes assignment to a field raise `FrozenInstanceError`, which gives you a read-only value type.[^dc]
- `eq=True` with `frozen=False` (the defaults) sets `__hash__` to `None`: mutable dataclasses are unhashable.[^dc]
- `slots=True` generates `__slots__`.[^dc]
- Mutable defaults go through `field(default_factory=...)`.[^dcdefault]

<!-- check: run -->
```python
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Job:
    name: str
    tags: tuple[str, ...] = ()


@dataclass
class Queue:
    jobs: list[Job] = field(default_factory=list)


@contextmanager
def announce(name):
    print("enter", name)
    try:
        yield name
    finally:
        print("exit", name)


with announce("queue") as n:
    q = Queue()
    q.jobs.append(Job("build", ("ci",)))
    print(n, q)
    try:
        q.jobs[0].name = "x"
    except AttributeError as e:
        print(type(e).__name__)
```

<!-- check: output -->
```text
enter queue
queue Queue(jobs=[Job(name='build', tags=('ci',))])
FrozenInstanceError
exit queue
```

Note that `frozen=True` only freezes the dataclass's own attributes. A field holding a list can still be mutated, which is why `Job` uses a tuple.

Python 3.15 adds a built-in immutable `frozendict` and a built-in `sentinel` type for unique marker values. Both are described in the [3.15 release notes](versions_and_support.md).

## Traps

- **Shared mutable defaults** in functions and in classes. Use `None` or `default_factory`.
- **Aliasing instead of copying.** `b = a` shares the object. `list(a)` or `a.copy()` make a shallow copy: the new list is separate, but nested mutable items are still shared.
- **A generator reused.** Once exhausted, it stays exhausted. Build a list when you need two passes.
- **`is` on values.** `x is 5` or `s is "a"` tests identity and the result is an implementation detail, since operations on immutable values may return an existing object. Use `==`.[^model]
- **Relying on `__del__`.** Use `with`.

[^model]: Python documentation, [The Python Language Reference: Data model](https://docs.python.org/3/reference/datamodel.html) (accessed 2026-12-11).
[^refs]: Python documentation, [The Python Tutorial: More Control Flow Tools](https://docs.python.org/3/tutorial/controlflow.html), footnote on call by object reference (accessed 2026-12-11).
[^eq]: Python documentation, [Data model: Basic customization](https://docs.python.org/3/reference/datamodel.html#object.__eq__), `object.__eq__` (accessed 2026-12-11).
[^hash]: Python documentation, [Data model: Basic customization](https://docs.python.org/3/reference/datamodel.html#object.__hash__), `object.__hash__` (accessed 2026-12-11).
[^defaults]: Python documentation, [The Python Tutorial: More Control Flow Tools](https://docs.python.org/3/tutorial/controlflow.html#default-argument-values), "Default Argument Values" (accessed 2026-12-11).
[^dcdefault]: Python documentation, [dataclasses](https://docs.python.org/3/library/dataclasses.html), "Mutable default values" (accessed 2026-12-11).
[^dc]: Python documentation, [dataclasses: Data Classes](https://docs.python.org/3/library/dataclasses.html) (accessed 2026-12-11).
[^gen]: Python documentation, [The Python Tutorial: Classes](https://docs.python.org/3/tutorial/classes.html#generators), "Generators" (accessed 2026-12-11).
[^ctx]: Python documentation, [contextlib](https://docs.python.org/3/library/contextlib.html) (accessed 2026-12-11).
