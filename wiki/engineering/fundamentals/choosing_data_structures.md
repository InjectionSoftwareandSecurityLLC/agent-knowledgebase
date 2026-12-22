---
title: Choosing Data Structures
summary: How to pick between arrays, lists, hash maps, sets, heaps, queues and sorted structures by the operations you need, with what Go and Python really provide.
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/choose_data_structure/SKILL.md
external: []
last_verified: 2026-12-11
---

# Choosing Data Structures

> **In short:** Pick the structure from the operations your code performs most, not from habit. Contiguous arrays (Go slices, Python lists) are the default; a hash map or set answers *have I seen this key?*; a heap answers *give me the smallest*; a double-ended queue answers "first in, first out". Everything else needs a reason you can state.

## Start from the operations

List what the code does to the collection: add at the end, add anywhere, look up by key, look up by position, remove, iterate in order, find the smallest, find the neighbours of a key. Then match.

| You need | Use | Go | Python |
|---|---|---|---|
| Indexed sequence, add and remove at the end | Dynamic array | slice | `list` |
| FIFO queue | Double-ended queue (deque) | slice with a head index, or a ring buffer | `collections.deque` |
| Lookup by key | Hash map | `map[K]V` | `dict` |
| Membership, no duplicates | Hash set | `map[K]struct{}` | `set` |
| Always take the smallest (or largest) next | Binary heap | `container/heap` | `heapq` |
| Ordered iteration, range queries, neighbours | Sorted array, or a balanced tree | `slices.Sort` plus binary search; no tree in the standard library | `sorted` plus `bisect`; no tree in the standard library |
| Remove from the middle by handle, in constant time | Doubly linked list | `container/list` | `deque` is closest; no list type |

The sentence that carries most of this table is in Python's own tutorial: appends and pops at the end of a list are fast, but inserting or popping at the beginning is slow because every other element must shift by one. It recommends `collections.deque` for queues.[^tutorial] The deque documentation gives constant-time appends and pops at both ends, and notes that indexing is constant at the ends but slows to linear in the middle.[^collections]

## Arrays and slices

A dynamic array stores elements side by side and grows by copying. Indexing is constant time, iteration is fast because neighbours share cache lines (see [Memory Hierarchy and Caches](memory_hierarchy_and_caches.md)), and appending is amortized constant time (see [Algorithmic Complexity](algorithmic_complexity.md)). Inserting or deleting in the middle moves the tail. For most collections under a few thousand items, a plain slice that you scan will beat anything cleverer; check before building more.

In Go, `append` returns a slice that may point to a new array when capacity runs out, so always keep its result.[^spec]

## Hash maps and sets

A hash map gives expected constant-time lookup by key, at the price of no useful order and a requirement that keys have a stable hash and equality. See [Hashing](hashing.md) for how they work and fail.

- Go map keys must be comparable with `==`; a function, map or slice cannot be a key.[^spec] A struct of comparable fields can, which makes a grid coordinate a convenient key.
- Go's iteration order over a map is not specified and not guaranteed to repeat between runs of the same loop.[^spec] If output must be stable, sort the keys.
- Python dictionaries preserve insertion order, a guarantee since Python 3.7.[^stdtypes] Sets do not record order.[^stdtypes] Set elements and dict keys must be hashable, which excludes lists.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"slices"
)

type point struct{ X, Y int }

func main() {
	// A struct of comparable fields works as a map key: a grid of visited cells.
	seen := map[point]bool{}
	seen[point{1, 2}] = true
	fmt.Println(seen[point{1, 2}], seen[point{2, 1}])

	// A set is a map to an empty struct; sorted keys give a stable order.
	set := map[string]struct{}{"b": {}, "a": {}, "c": {}}
	keys := make([]string, 0, len(set))
	for k := range set {
		keys = append(keys, k)
	}
	slices.Sort(keys)
	fmt.Println(keys)
}
```

<!-- check: output -->
```text
true false
[a b c]
```

## Heaps and priority queues

A binary heap keeps its smallest element at the root and supports push and pop-smallest in logarithmic time. Python's `heapq` is a min-heap on an ordinary list where `heap[0]` is the smallest item.[^heapq] Go's `container/heap` documents `Pop` and `Push` as `O(log n)`.[^goheap]

Two traps are in the Python documentation itself. A sort built from `heappush` and `heappop` is not stable, and getting equal priorities out in insertion order takes extra work. And a `(priority, task)` tuple fails to compare when priorities tie and the tasks cannot be ordered. The documented fix is an entry counter between the two.[^heapq]

<!-- check: run -->
```python
import heapq
from collections import deque
from itertools import count

# A priority queue where equal priorities come out in insertion order.
tie = count()
heap = []
for priority, task in [(2, "email"), (1, "deploy"), (2, "backup"), (1, "test")]:
    heapq.heappush(heap, (priority, next(tie), task))

order = []
while heap:
    _, _, task = heapq.heappop(heap)
    order.append(task)
print(order)

# A FIFO queue: deque pops from the left in constant time.
q = deque(["a", "b", "c"])
q.append("d")
print(q.popleft(), q.popleft(), list(q))
```

<!-- check: output -->
```text
['deploy', 'test', 'email', 'backup']
a b ['c', 'd']
```

A heap does not support "find this item" or "change its priority" cheaply. The `heapq` notes suggest marking entries as removed and skipping them when popped.[^heapq]

## Sorted structures

If you need the smallest, a heap suffices. If you need *everything between `a` and `b`* or *the next key after `x`*, you need order. Keeping a sorted array and using binary search gives logarithmic lookup, but inserting is linear: the Python `bisect` documentation warns that the logarithmic search is dominated by the linear insertion step.[^bisect] That is fine for data that is loaded once and read many times, and poor for data that changes constantly. Balanced trees fix the update cost; neither language's standard library ships one, and a database index (a B-tree) is usually the right tool once data is large or must persist. See [Indexes and Query Plans](../data/indexes_and_query_plans.md).

## Linked lists

Go's `container/list` is a doubly linked list.[^golist] Its strength is constant-time insert and remove at a node you already hold, which is what an LRU cache needs: a map from key to list node, with the list ordered by recency. Its weakness is that each element is a separate allocation, so iterating chases pointers instead of walking memory. Drepper's measurements of walking a linked list laid out randomly in memory found that the processor cannot reliably prefetch the next element.[^drepper] Unless you hold node handles and splice often, a slice is usually the better default; measure on your own workload.

## Traps

- **Mutable keys.** Mutating something after using it as a key (or after putting it in a set) breaks lookups. Python's lists are unhashable and Go's slices cannot be keys.
- **Hidden linear scans.** `x in list` and `list.remove(x)` in Python, and `slices.Contains` in Go, scan. In a loop they become the quadratic code the [complexity article](algorithmic_complexity.md) warns about.
- **Relying on map order.** In Go it is deliberately unspecified.[^spec] In Python it is insertion order, so output may look stable and still depend on how the data was built.
- **Float and NaN keys.** NaN is not equal to itself, so it is a poor key. See [Numbers in Computers](numbers_in_computers.md).
- **Premature cleverness.** A struct you wrote to save a map lookup costs reading time forever. Choose the simple structure, then measure.

## References

[^tutorial]: Python Software Foundation, *The Python Tutorial*, section 5.1.2, "Using Lists as Queues". https://docs.python.org/3/tutorial/datastructures.html (accessed 2026-12-11).
[^collections]: Python Software Foundation, *collections: Container datatypes*, `deque` objects. https://docs.python.org/3/library/collections.html (accessed 2026-12-11).
[^spec]: The Go Authors, *The Go Programming Language Specification*, sections "Map types", "For statements with range clause" and "Appending to and copying slices". https://go.dev/ref/spec (accessed 2026-12-11).
[^stdtypes]: Python Software Foundation, *Built-in Types*, "Mapping Types" and "Set Types". https://docs.python.org/3/library/stdtypes.html (accessed 2026-12-11).
[^heapq]: Python Software Foundation, *heapq: Heap queue algorithm*, including "Priority Queue Implementation Notes". https://docs.python.org/3/library/heapq.html (accessed 2026-12-11).
[^goheap]: The Go Authors, *Package container/heap*. https://pkg.go.dev/container/heap (accessed 2026-12-11).
[^bisect]: Python Software Foundation, *bisect: Array bisection algorithm*. https://docs.python.org/3/library/bisect.html (accessed 2026-12-11).
[^drepper]: Ulrich Drepper, *What Every Programmer Should Know About Memory*, 2007, section 3.3. https://www.akkadia.org/drepper/cpumemory.pdf (accessed 2026-12-11).
[^golist]: The Go Authors, *Package container/list*. https://pkg.go.dev/container/list (accessed 2026-12-11).
