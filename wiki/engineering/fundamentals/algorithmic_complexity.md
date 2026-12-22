---
title: Algorithmic Complexity
summary: What big-O, big-Theta, worst case, average case and amortized cost mean, how to read them off code, and why a constant factor can still decide the matter.
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/choose_data_structure/SKILL.md
external: []
last_verified: 2026-12-11
---

# Algorithmic Complexity

> **In short:** Complexity describes how the work an algorithm does grows with the size of its input. Big-O is an upper bound on that growth, big-Theta a tight one. Count steps in a model, say which case you mean (worst, average, amortized), and remember that the notation hides constants and memory effects that sometimes matter more than the exponent.

## What is being measured

Clock time depends on the machine, the language and the input. Complexity sets those aside and asks how the *amount of work* changes as the input grows. Jeff Erickson's algorithms text makes the point with a song: singing a longer version takes about twice as long when the length doubles, whatever technology does the singing, and that is what a bound like linear time captures.[^erickson] The work is counted as executions of some chosen operation, such as comparisons or memory reads, in a simple model of a computer.[^erickson]

The same text insists on the *worst case* as the default: it wants algorithms that run efficiently on every input, not only on "reasonable" ones.[^erickson] That is a design choice for a textbook. A service handling inputs it controls may reasonably care about the typical case; one handling inputs from strangers should care about the worst (see [Hashing](hashing.md) for a real attack).

## The notation

Let `f(n)` be the count of steps for an input of size `n`.

| Notation | Meaning | Informally |
|---|---|---|
| `f = O(g)` | There are constants `c > 0` and `n0` with `f(n) <= c*g(n)` for all `n >= n0` | At most as fast-growing as `g` |
| `f = Omega(g)` | The same with `f(n) >= c*g(n)` | At least as fast-growing as `g` |
| `f = Theta(g)` | Both of the above | The same growth as `g` |

Two consequences are easy to miss. "This is `O(n^2)`" is true of a linear algorithm too, because an upper bound need not be tight; say Theta when you mean "exactly this growth". And O describes growth, not a case: binary search is `O(log n)` in the worst case, and quicksort is `O(n log n)` on average — each names the case separately.

## Reading complexity from code

- A loop over `n` items doing constant work per item is `Theta(n)`.
- A loop nested in a loop over the same data is typically `Theta(n^2)`.
- Halving the remaining range each step is `Theta(log n)` steps.
- Sorting by comparison is `Theta(n log n)` in the worst case for any comparison sort; Go's `sort.Sort` documents `O(n*log(n))` calls to `Less` and `Swap`.[^gosort]
- The cost hides inside calls. `x in some_list` in Python is a scan; inside a loop it is the nested loop you did not write.

<!-- check: run -->
```python
def dup_pairs(xs):
    """Compare every pair: about n*n/2 comparisons."""
    comparisons = 0
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            comparisons += 1
            if xs[i] == xs[j]:
                return True, comparisons
    return False, comparisons


def dup_set(xs):
    """Remember what has been seen: one set lookup per element."""
    seen = set()
    lookups = 0
    for x in xs:
        lookups += 1
        if x in seen:
            return True, lookups
        seen.add(x)
    return False, lookups


for n in (1_000, 2_000):
    xs = list(range(n))
    print(n, dup_pairs(xs)[1], dup_set(xs)[1])
```

<!-- check: output -->
```text
1000 499500 1000
2000 1999000 2000
```

Doubling the input quadrupled the pair count and only doubled the set version's lookups. Counting operations like this is a good way to *see* growth without timing anything.

## Cases

| Case | Question it answers |
|---|---|
| Worst | What is the most work any input of size `n` can cause? |
| Best | The least (rarely useful) |
| Average | The expected work over some stated distribution of inputs |
| Amortized | The average cost per operation over a whole sequence, with no probability involved |

Amortized cost explains dynamic arrays. Appending to a Go slice whose capacity is full allocates a new, larger array and copies the elements over, so that one append is `O(n)`.[^spec] If capacity grows by a multiplicative factor, as the Go slices article's own example does when it allocates double what is needed "for future growth",[^slices] the expensive appends are rare enough that the cost per append, averaged over many, is constant. A single append can still be slow; if you have a hard latency bound per call, amortized cost is the wrong guarantee.

Average case needs a distribution, and an attacker can choose a different one. Crosby and Wallach showed that hash tables with `O(1)` average lookups can be driven to their worst case by crafted keys, turning a fast service into a slow one.[^crosby]

## Space and the model

Memory is a cost too, counted the same way: the extra space an algorithm needs as `n` grows. Trading space for time is the usual bargain, as in the set above.

The unit-cost model, where reading any memory location costs one step, is a simplification. Real machines have a [memory hierarchy](memory_hierarchy_and_caches.md): the same count of reads can differ by large factors depending on where the data sits.

## When the exponent is not the whole story

- **Constants and small `n`.** Two algorithms with the same growth can differ many times over, and a worse bound can win for small inputs. Measure with realistic sizes before replacing something simple. See [performance and profiling for Go](../languages/go/performance_and_profiling.md) and [for Python](../languages/python/performance_and_profiling.md).
- **Memory layout.** A scan over a contiguous array and a pointer-chasing walk over a linked list are both `Theta(n)`, yet they behave very differently on real hardware.
- **Input size is not always `n`.** For numbers, size is the number of digits, not the value. Trial division up to `sqrt(m)` is linear in the *value* `m` and so exponential in its digit count.
- **I/O dominates.** One database query per item turns a loop into `n` network round trips. See [indexes and query plans](../data/indexes_and_query_plans.md) for the data-layer version.

## Worked example: search

Linear search inspects up to every element; binary search needs a sorted array and halves the range each step.

<!-- check: run -->
```go
package main

import "fmt"

// linear returns the index of target and how many elements it looked at.
func linear(a []int, target int) (idx, steps int) {
	for i, v := range a {
		steps++
		if v == target {
			return i, steps
		}
	}
	return -1, steps
}

// binary needs a sorted slice. It halves the range on every step.
func binary(a []int, target int) (idx, steps int) {
	lo, hi := 0, len(a)
	for lo < hi {
		steps++
		mid := lo + (hi-lo)/2
		switch {
		case a[mid] == target:
			return mid, steps
		case a[mid] < target:
			lo = mid + 1
		default:
			hi = mid
		}
	}
	return -1, steps
}

func main() {
	for _, n := range []int{1_000, 1_000_000} {
		a := make([]int, n)
		for i := range a {
			a[i] = 2 * i
		}
		_, ls := linear(a, -1) // absent: the worst case
		_, bs := binary(a, -1)
		fmt.Printf("n=%d linear=%d binary=%d\n", n, ls, bs)
	}
}
```

<!-- check: output -->
```text
n=1000 linear=1000 binary=10
n=1000000 linear=1000000 binary=20
```

A thousand times more data cost the binary search ten more steps. But sorting the data first costs `Theta(n log n)`, so for a single lookup in unsorted data the scan wins; the sort pays off when many lookups share it. See [Sorting and Searching](sorting_and_searching.md).

## Further reading

- Jeff Erickson, [*Algorithms*](https://jeffe.cs.illinois.edu/teaching/algorithms/): free, rigorous, and the source for the chapters this set of articles leans on.

## References

[^erickson]: Jeff Erickson, *Algorithms*, Chapter 0, "Introduction", section "Running Time". https://jeffe.cs.illinois.edu/teaching/algorithms/book/00-intro.pdf (accessed 2026-12-11).
[^gosort]: The Go Authors, *Package sort*, `Sort`. https://pkg.go.dev/sort (accessed 2026-12-11).
[^spec]: The Go Authors, *The Go Programming Language Specification*, "Appending to and copying slices". https://go.dev/ref/spec (accessed 2026-12-11).
[^slices]: Andrew Gerrand, *Go Slices: usage and internals*, The Go Blog, 2011. https://go.dev/blog/slices-intro (accessed 2026-12-11).
[^crosby]: Scott A. Crosby and Dan S. Wallach, *Denial of Service via Algorithmic Complexity Attacks*, 12th USENIX Security Symposium, 2003. https://www.usenix.org/legacy/events/sec03/tech/full_papers/crosby/crosby.pdf (accessed 2026-12-11).
