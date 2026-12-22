---
title: Graphs and Dynamic Programming
summary: Representing graphs, choosing between breadth-first search, depth-first search, Dijkstra and Bellman-Ford, and the recipe for dynamic programming (subproblems, recurrence, memoization or a table).
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/choose_data_structure/SKILL.md
external: []
last_verified: 2026-12-11
---

# Graphs and Dynamic Programming

> **In short:** Many practical problems are graphs (dependencies, routes, networks, relationships) or recursions with repeated subproblems (diffs, scheduling, edit distance). Store a graph as adjacency lists, traverse it with a queue (breadth-first) or a stack (depth-first), and reach for a priority queue when edges have costs. Dynamic programming is recursion that remembers its answers.

## Graphs

A graph is a set of vertices and a set of edges between them; edges may be directed, and may carry weights. Jeff Erickson describes the two standard representations: adjacency lists and adjacency matrices.[^graphs]

| Representation | Space | Good at |
|---|---|---|
| Adjacency list: for each vertex, its neighbours | `O(V + E)`[^graphs] | Sparse graphs; walking a vertex's neighbours |
| Adjacency matrix: a `V x V` grid of 0s and 1s (or weights) | `O(V^2)` | Dense graphs; *is there an edge from `u` to `v`?* in constant time |

Most real graphs are sparse, so an adjacency list is the default. In Go that is `map[string][]string` or `[][]int` indexed by a vertex number; in Python a dict of lists or dicts, as below. The same text notes that the *is there an edge?* test can be made constant time with a hash table of neighbours, or logarithmic with a balanced tree.[^graphs]

### Traversal

Graph traversal keeps a "bag" of vertices still to visit. What the bag is decides the algorithm. With a stack it is depth-first search; with a queue it is breadth-first search. Both run in `O(V + E)` time.[^graphs] A *visited* set is essential: without one, a cycle makes the traversal loop forever.

- **Breadth-first** visits vertices in order of distance, counted in edges. The text points out that the spanning tree it builds contains shortest paths from the start to every other vertex in its component.[^graphs] Use it for "fewest hops" and for level-by-level processing.
- **Depth-first** goes as deep as it can before backing up. It is the tool for detecting cycles and for topological sorting. A topological order of a directed graph lists the vertices so that every edge points forward, and one exists exactly when the graph has no directed cycle.[^dfs] Build orders, import dependencies and task schedules are topological problems; a cycle is the error to report.

Recursion is the natural way to write depth-first search and the easy way to overflow a stack. Python caps interpreter recursion depth (see `sys.getrecursionlimit`),[^sys] and a deep recursion on a long chain exceeds it. Use an explicit stack for graphs that can be deep.

### Shortest paths

| Situation | Algorithm | Time |
|---|---|---|
| All edges cost the same | Breadth-first search | `O(V + E)`[^graphs] |
| Non-negative edge weights | Dijkstra with a binary heap | `O(E log V)`[^sssp] |
| Negative edge weights allowed | Bellman-Ford | `O(VE)`[^sssp] |

Dijkstra's algorithm is breadth-first search with the queue replaced by a priority queue keyed on tentative distance.[^sssp] Its correctness argument relies on every weight being non-negative; with negative edges the "expanding wavefront" intuition no longer holds, and distances may not be discovered in increasing order.[^sssp] Bellman-Ford handles negative edges at higher cost.[^sssp] With a negative cycle there is no cheapest path, because each lap lowers the cost; treat it as a data error to report.

<!-- check: run -->
```python
import heapq
from collections import deque

# An adjacency list: each vertex maps to its neighbours (and edge weights).
graph = {
    "a": {"b": 7, "c": 2},
    "b": {"d": 1},
    "c": {"b": 3, "d": 8},
    "d": {},
}


def bfs_hops(graph, start):
    """Fewest edges from start to each reachable vertex. O(V + E)."""
    hops = {start: 0}
    queue = deque([start])
    while queue:
        u = queue.popleft()
        for v in graph[u]:
            if v not in hops:  # mark when discovered, not when dequeued
                hops[v] = hops[u] + 1
                queue.append(v)
    return hops


def dijkstra(graph, start):
    """Cheapest cost to each vertex. Weights must be non-negative. O(E log V)."""
    dist = {start: 0}
    heap = [(0, start)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue  # a stale entry: a cheaper route was already found
        for v, w in graph[u].items():
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return dist


print(bfs_hops(graph, "a"))
print(dijkstra(graph, "a"))
```

<!-- check: output -->
```text
{'a': 0, 'b': 1, 'c': 1, 'd': 2}
{'a': 0, 'b': 5, 'c': 2, 'd': 6}
```

The two answers differ on purpose: `d` is two hops away but costs 6, and `b` is one hop away but cheaper to reach through `c` (cost 5) than directly (cost 7). Fewest edges and lowest cost are different questions, and using the wrong algorithm for the one you meant is the common error. The heap here holds stale entries instead of updating priorities, the same workaround the `heapq` documentation suggests (see [Choosing Data Structures](choosing_data_structures.md)).

When the graph lives in a database, it is often cheaper to query it there than to pull it all into memory; see [SQL Queries](../data/sql_queries.md).

## Dynamic programming

Erickson's one-line summary: dynamic programming is recursion without repetition.[^dp] Some recursions solve the same subproblem many times. The naive recursive Fibonacci recomputes the same values exponentially often. If you store each answer the first time and look it up afterwards, the repetition disappears. Erickson also warns that it is not really about filling in tables; it is about smart recursion.[^dp]

The recipe:

1. **State the problem as a recursion.** Say precisely what each subproblem asks, in words (*the edit distance between the first `i` characters of `a` and the first `j` of `b`*).
2. **Find the recurrence** that builds a larger answer from smaller ones, and the base cases.
3. **Count the distinct subproblems.** The running time is roughly that count times the work per subproblem.
4. **Evaluate each once**, either top-down with a cache (memoization) or bottom-up in an order that fills dependencies first.

<!-- check: run -->
```python
from functools import cache


def fib_slow(n, calls):
    calls[0] += 1
    return n if n < 2 else fib_slow(n - 1, calls) + fib_slow(n - 2, calls)


calls = [0]
print(fib_slow(25, calls), calls[0])

counter = [0]


@cache
def fib(n):
    counter[0] += 1
    return n if n < 2 else fib(n - 1) + fib(n - 2)


print(fib(25), counter[0])
```

<!-- check: output -->
```text
75025 242785
75025 26
```

The cached version evaluates each of the 26 distinct arguments (0 to 25) once. `functools.cache` is a simple, unbounded function cache.[^cache] Unbounded matters: a cache that holds every subproblem keeps its memory for as long as the function exists.

The bottom-up table version avoids recursion depth and often needs less memory, because a row that only depends on the previous one can be thrown away. This edit-distance program, the minimum number of single-character insertions, deletions and substitutions to turn one string into another, fills the table row by row.

<!-- check: run -->
```go
package main

import "fmt"

// editDistance returns the fewest single-character insertions, deletions and
// substitutions that turn a into b. Table cell d[i][j] is the answer for the
// first i bytes of a and the first j bytes of b: O(len(a)*len(b)) time.
func editDistance(a, b string) int {
	d := make([][]int, len(a)+1)
	for i := range d {
		d[i] = make([]int, len(b)+1)
		d[i][0] = i // delete i characters
	}
	for j := 0; j <= len(b); j++ {
		d[0][j] = j // insert j characters
	}
	for i := 1; i <= len(a); i++ {
		for j := 1; j <= len(b); j++ {
			sub := d[i-1][j-1]
			if a[i-1] != b[j-1] {
				sub++
			}
			d[i][j] = min(sub, d[i-1][j]+1, d[i][j-1]+1)
		}
	}
	return d[len(a)][len(b)]
}

func main() {
	fmt.Println(editDistance("kitten", "sitting"))
	fmt.Println(editDistance("", "abc"))
}
```

<!-- check: output -->
```text
3
3
```

It compares bytes, not characters, so for text with multi-byte characters it measures the wrong thing; see [Unicode and Text](../data/unicode_and_text.md).

## Greedy or dynamic programming?

A greedy algorithm makes the locally best choice at each step and never revisits it. It is simpler and faster when it is correct, and wrong when it is not. Erickson's chapter on greedy algorithms presents each correct one with a proof, for instance that swapping a mis-ordered pair of files cannot raise the cost.[^greedy] A greedy choice with no such argument is a guess; if you cannot explain why the local choice is globally best, use dynamic programming or search.

## Traps

- **Forgetting the visited set** in a graph with cycles.
- **Marking visited too late** in breadth-first search, so a vertex enters the queue many times.
- **Dijkstra on negative weights.** It will return an answer; the answer may be wrong.
- **Recursion depth** on deep graphs or long DP chains. Prefer an explicit stack or a bottom-up table.
- **Memoizing on mutable arguments.** A cache keyed on something that changes returns stale results.
- **Hidden state in the key.** If the answer depends on something not in the arguments (a global, the time), the cache is wrong.

## References

[^graphs]: Jeff Erickson, *Algorithms*, Chapter 5, "Basic Graph Algorithms", sections on representation and "Important Variants". https://jeffe.cs.illinois.edu/teaching/algorithms/book/05-graphs.pdf (accessed 2026-12-11).
[^dfs]: Jeff Erickson, *Algorithms*, Chapter 6, "Depth-First Search", sections "Detecting Cycles" and "Topological Sort". https://jeffe.cs.illinois.edu/teaching/algorithms/book/06-dfs.pdf (accessed 2026-12-11).
[^sssp]: Jeff Erickson, *Algorithms*, Chapter 8, "Shortest Paths", sections "Best-First: Dijkstra's Algorithm", "Negative Edges" and "Relax ALL the Edges: Bellman-Ford". https://jeffe.cs.illinois.edu/teaching/algorithms/book/08-sssp.pdf (accessed 2026-12-11).
[^dp]: Jeff Erickson, *Algorithms*, Chapter 3, "Dynamic Programming", section "The Pattern: Smart Recursion". https://jeffe.cs.illinois.edu/teaching/algorithms/book/03-dynprog.pdf (accessed 2026-12-11).
[^greedy]: Jeff Erickson, *Algorithms*, Chapter 4, "Greedy Algorithms". https://jeffe.cs.illinois.edu/teaching/algorithms/book/04-greedy.pdf (accessed 2026-12-11).
[^sys]: Python Software Foundation, *sys: System-specific parameters and functions*, `sys.getrecursionlimit`. https://docs.python.org/3/library/sys.html (accessed 2026-12-11).
[^cache]: Python Software Foundation, *functools: Higher-order functions*, `functools.cache`. https://docs.python.org/3/library/functools.html (accessed 2026-12-11).
