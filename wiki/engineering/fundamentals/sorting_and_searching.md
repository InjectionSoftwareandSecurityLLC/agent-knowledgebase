---
title: Sorting and Searching
summary: Which sorts the standard libraries give you, what stability and a valid comparator mean, how binary search works and where it breaks, and when not to sort at all.
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/choose_data_structure/SKILL.md
external: []
last_verified: 2026-12-11
---

# Sorting and Searching

> **In short:** Use the language's built-in sort, give it a comparison that defines a consistent order, and check whether you need a *stable* sort. Binary search finds an item in sorted data in logarithmic steps, but only if the data really is sorted by the same order, and a careless midpoint calculation can overflow. Sorting costs `n log n`, so it pays off when many lookups share it.

## Do not write your own sort

Every mainstream language ships a good general-purpose sort. Your job is to supply the ordering and to know the guarantees.

| Library | Stable? | Notes |
|---|---|---|
| Python `list.sort()`, `sorted()` | Yes, guaranteed | The documentation says the `sort()` method is guaranteed to be stable;[^stdtypes] the Timsort algorithm benefits from existing order[^sorthowto] |
| Go `slices.Sort`, `slices.SortFunc` | No | "This sort is not guaranteed to be stable" for `SortFunc`;[^slices] use `slices.SortStableFunc` when it matters |
| Go `sort.Sort`, `sort.Slice` | No | `sort.Sort` makes `O(n*log(n))` calls to `Less` and `Swap` and is not guaranteed stable; its documentation points to `slices.SortFunc` as often more convenient[^sort] |
| C `qsort` | Not mentioned by POSIX | The specification does not define the algorithm, and the comparison must define a total ordering across calls[^qsort] |

A sort is *stable* if elements that compare equal keep their original relative order.[^stdtypes] That matters whenever you sort in several passes, or when the input already has a meaningful order (say, by time) that ties should preserve.

Comparison sorting needs `Theta(n log n)` comparisons in the worst case. The library routines give an `O(n log n)` worst case or close to it; textbook quicksort, by contrast, degrades to `O(n^2)` when pivots are unbalanced, for example on already sorted input with a naive pivot choice, which is why libraries pick pivots carefully.[^erickson]

## A valid comparator

A comparison function must define a consistent order: if `a < b` and `b < c` then `a < c`, equal things are equal both ways round, and the same two items always compare the same. POSIX requires `qsort`'s comparison, when the same objects are passed more than once, to give consistent results that define a total ordering on the array.[^qsort] A comparator that breaks this, say by subtracting two ints that can overflow, or by comparing floats when NaN is present, can produce a wrong order or, in some languages, an error. Return the sign of the comparison, not a difference.

Go's `cmp.Compare` gives a correct three-way result for ordered types, and `cmp.Or` returns the first of its arguments that is not zero, which makes a multi-key comparison a flat list.[^cmp] In Python, give `sorted` a `key` function rather than a comparison: the key is computed once per element, and for multi-key sorts the stability guarantee lets you sort by the minor key first, then the major one.[^sorthowto]

<!-- check: run -->
```go
package main

import (
	"cmp"
	"fmt"
	"slices"
	"strings"
)

type person struct {
	Name string
	Dept string
	Age  int
}

func main() {
	people := []person{
		{"Zed", "ops", 31}, {"Amy", "dev", 45}, {"Bob", "ops", 31}, {"Cy", "dev", 28},
	}

	// Several keys: compare the first, and fall through to the next on a tie.
	slices.SortFunc(people, func(a, b person) int {
		return cmp.Or(
			strings.Compare(a.Dept, b.Dept),
			cmp.Compare(b.Age, a.Age), // older first
			strings.Compare(a.Name, b.Name),
		)
	})
	fmt.Println(people)

	// Binary search on sorted data: the position, and whether it was found.
	ages := []int{20, 25, 31, 40}
	fmt.Println(slices.BinarySearch(ages, 31))
	fmt.Println(slices.BinarySearch(ages, 30)) // where it would be inserted

	// The classic midpoint bug, shown with a type small enough to overflow.
	var lo, hi uint8 = 200, 250
	fmt.Println((lo+hi)/2, lo+(hi-lo)/2)
}
```

<!-- check: output -->
```text
[{Amy dev 45} {Cy dev 28} {Bob ops 31} {Zed ops 31}]
2 true
2 false
97 225
```

Because the last tie-break is the name, the order here is total and no stability is needed. Without it, ties could appear in any order from `SortFunc`.

## Binary search

Binary search compares the target with the middle of a sorted range and discards half. It needs random access and an ordering identical to the one the data was sorted with; searching case-insensitively in data sorted case-sensitively gives wrong answers, not errors.

Go's `slices.BinarySearch` returns the position where the target is or would be inserted, plus whether it was found, and requires increasing order.[^slices] Python's `bisect_left` locates the insertion point that keeps a list sorted.[^bisect] Returning an insertion point rather than a bare "found" is the useful design: it answers range questions ("everything below 30") as well as lookups.

The midpoint bug is famous. Joshua Bloch reported in 2006 that the line `mid = (low + high) / 2`, which appeared in the binary search he wrote for the JDK and in a version proved correct in *Programming Pearls*, fails when the sum of two `int`s exceeds the largest `int`, which can happen for arrays of about a billion elements or more.[^bloch] Writing `low + (high - low) / 2` avoids it, as the last line of the program above shows with 8-bit values: the naive form gives 97, the safe form 225. Any language with fixed-width integers can hit this; Python's integers cannot overflow. See [integers and conversions in C](../languages/c/integers_and_conversions.md).

Maintaining sorted order under constant insertion is a different job: `bisect.insort` is `O(n)` because the search is dominated by the insertion.[^bisect] See [Choosing Data Structures](choosing_data_structures.md).

<!-- check: run -->
```python
from bisect import bisect_left, insort

rows = [("dev", "Cy"), ("ops", "Zed"), ("dev", "Amy"), ("ops", "Bob")]

# sorted() is stable: sort by name first, then by department, and the names
# stay in order within each department.
by_name = sorted(rows, key=lambda r: r[1])
by_dept = sorted(by_name, key=lambda r: r[0])
print(by_dept)

xs = [10, 20, 30, 40]
print(bisect_left(xs, 30), bisect_left(xs, 35))
insort(xs, 35)
print(xs)

# Sorting mixed types fails rather than guessing an order.
try:
    sorted([3, "a"])
except TypeError as e:
    print(e)
```

<!-- check: output -->
```text
[('dev', 'Amy'), ('dev', 'Cy'), ('ops', 'Bob'), ('ops', 'Zed')]
2 3
[10, 20, 30, 35, 40]
'<' not supported between instances of 'str' and 'int'
```

## When not to sort

- **Only the smallest few are needed.** A heap, or a single pass keeping the best, is cheaper than sorting everything. See [Choosing Data Structures](choosing_data_structures.md).
- **One lookup.** A linear scan is `O(n)`; sorting first is `O(n log n)`.
- **Equality, not order.** Grouping or de-duplicating needs a hash map or set, not a sort.
- **Data in a database.** Let the database sort, with an index when the order is repeated; see [Indexes and Query Plans](../data/indexes_and_query_plans.md).
- **Text for people.** Byte order is not alphabetical order in most languages. Locale-aware collation is a separate problem; see [Unicode and Text](../data/unicode_and_text.md).

## Traps

- **Float keys with NaN.** NaN is unordered with respect to everything, which breaks the total ordering sorts rely on. Filter it out first. See [Numbers in Computers](numbers_in_computers.md).
- **Sorting while iterating** or changing keys that feed the comparator mid-sort.
- **Assuming stability** from Go's non-stable sorts. Tests that pass by luck on small inputs fail later.
- **A comparator that is not a strict weak ordering** (for example `<=` instead of `<`) in languages that rely on it.
- **Searching unsorted data** with binary search. It returns garbage, not an error.

## References

[^stdtypes]: Python Software Foundation, *Built-in Types*, "Mutable Sequence Types", `list.sort`. https://docs.python.org/3/library/stdtypes.html (accessed 2026-12-11).
[^sorthowto]: Python Software Foundation, *Sorting Techniques*, "Sort Stability and Complex Sorts". https://docs.python.org/3/howto/sorting.html (accessed 2026-12-11).
[^slices]: The Go Authors, *Package slices*, `SortFunc`, `SortStableFunc`, `BinarySearch`. https://pkg.go.dev/slices (accessed 2026-12-11).
[^sort]: The Go Authors, *Package sort*, `Sort`. https://pkg.go.dev/sort (accessed 2026-12-11).
[^qsort]: The Open Group, *POSIX.1-2024: qsort*. https://pubs.opengroup.org/onlinepubs/9799919799/functions/qsort.html (accessed 2026-12-11).
[^erickson]: Jeff Erickson, *Algorithms*, Chapter 1, "Recursion", sections on mergesort and quicksort. https://jeffe.cs.illinois.edu/teaching/algorithms/book/01-recursion.pdf (accessed 2026-12-11).
[^cmp]: The Go Authors, *Package cmp*. https://pkg.go.dev/cmp (accessed 2026-12-11).
[^bisect]: Python Software Foundation, *bisect: Array bisection algorithm*. https://docs.python.org/3/library/bisect.html (accessed 2026-12-11).
[^bloch]: Joshua Bloch, *Extra, Extra - Read All About It: Nearly All Binary Searches and Mergesorts are Broken*, Google Research Blog, 2006. https://research.google/blog/extra-extra-read-all-about-it-nearly-all-binary-searches-and-mergesorts-are-broken/ (accessed 2026-12-11).
