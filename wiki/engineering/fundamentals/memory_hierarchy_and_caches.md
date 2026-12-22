---
title: Memory Hierarchy and Caches
summary: Why the cost of a memory access depends on where the data is, what a cache line and locality are, why array order and data layout matter, and what false sharing is.
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/estimate_capacity/SKILL.md
external: []
last_verified: 2026-12-11
---

# Memory Hierarchy and Caches

> **In short:** A processor is much faster than main memory, so it keeps recently used data in small, fast caches and moves memory in fixed-size chunks called cache lines. Code that touches nearby data in sequence is fast; code that jumps around, or that has several cores write to the same line, can be many times slower than the operation count suggests.

## The hierarchy

Registers are the fastest storage, then several levels of cache (L1, L2, often L3), then main memory (DRAM), then storage devices. Each level is larger and slower than the one before. Ulrich Drepper's paper, still the standard reading on the subject, gives the sizes of the problem with numbers measured on a Pentium M: a register access in at most one cycle, L1 data cache about 3 cycles, L2 about 14, and main memory about 240.[^drepper] Those are a 2007 machine's figures. Current hardware has more cache levels and different numbers, but the shape (a gap of one to two orders of magnitude between cache and RAM) is the point. Measure on the hardware you care about rather than quoting a table.

Caches work because programs have *locality*. The paper names two kinds: temporal locality (data used now will likely be used again soon) and spatial locality (data near what was just used will likely be used next).[^drepper]

## Cache lines

A cache does not fetch single bytes. When a processor needs memory, the entire cache line is loaded into the L1 data cache, and Drepper notes that 64 bytes is the norm for the line size.[^drepper] Consequences:

- Reading element `i` of an array brings in its neighbours for free. A sequential scan pays for one miss per line, then enjoys hits.
- A structure that spans two lines costs two fetches. Layout and padding therefore matter; see [Structs, Alignment and ABI](../languages/c/structs_alignment_and_abi.md).
- Hardware prefetching guesses the next lines of a sequential pattern. Drepper notes it cannot cross page boundaries,[^drepper] and in his tests with a linked list laid out randomly in memory, the processor could not reliably prefetch the next element.[^drepper]

## Why access order matters

The two loops below add up the same 4096 by 4096 grid of 32-bit integers, stored row after row in one block. One walks along rows, so successive reads are adjacent in memory. The other walks down columns, so each read is 16 KiB from the last and uses one value from each cache line it loads.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"time"
)

const n = 4096

func main() {
	grid := make([]int32, n*n) // one contiguous block, row after row
	for i := range grid {
		grid[i] = 1
	}

	start := time.Now()
	var rowSum int64
	for r := 0; r < n; r++ {
		for c := 0; c < n; c++ {
			rowSum += int64(grid[r*n+c]) // neighbours in memory: sequential
		}
	}
	rowTime := time.Since(start)

	start = time.Now()
	var colSum int64
	for c := 0; c < n; c++ {
		for r := 0; r < n; r++ {
			colSum += int64(grid[r*n+c]) // jumps 16 KiB each step
		}
	}
	colTime := time.Since(start)

	fmt.Println("same answer:", rowSum == colSum)
	fmt.Println("column order slower:", colTime > rowTime)
}
```

<!-- check: output -->
```text
same answer: true
column order slower: true
```

Both loops do exactly 16 million additions. On the machine this was written on, the column walk took roughly five times as long; the exact factor depends on the hardware, so the program prints only the comparison. The lesson is in [Algorithmic Complexity](algorithmic_complexity.md): counting operations is necessary and not sufficient. The same reasoning is why a slice or array usually beats a pointer-linked structure for scans (see [Choosing Data Structures](choosing_data_structures.md)).

## Working set size

If the data a loop touches fits in a cache, it runs from the cache. Once the working set grows past a cache's size, the miss rate rises and cost per access climbs towards main-memory latency. Drepper's measurements show each plateau as the working set outgrows one level.[^drepper] This is why a benchmark on a small test input can be misleadingly fast: the production data does not fit. Choose benchmark sizes that match real ones.

Virtual memory adds another cache, the TLB, which holds recent translations from virtual to physical addresses. Pages are commonly 4 KiB, and touching many different pages in a short time can miss in the TLB as well as the data caches.[^drepper]

## Shared data and false sharing

On a multi-core machine each core has its own caches, and the hardware keeps them coherent. Drepper summarizes the rules: a dirty (modified) line is in no other processor's cache, while clean copies may be in many.[^drepper] So when one core writes to a line, the other cores' copies must be invalidated.

*False sharing* follows. If two threads write to *different* variables that happen to share a cache line, each write invalidates the other core's copy, and the line bounces between them. Drepper's test had threads that did nothing but increment a memory location 500 million times; on a four-processor machine, moving the locations onto one cache line carried a large penalty compared with giving each its own line.[^drepper]

The usual remedy is to pad hot per-thread data to separate lines. This Go program keeps two counters on different 64-byte lines, using the line size above. Whether the padding is worth it must be measured; without contention it only wastes memory.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"sync"
)

// counters is padded so that each counter sits on its own 64-byte cache line.
// Without the padding, two goroutines updating neighbouring counters would
// keep taking the line from each other (false sharing).
type counters struct {
	a int64
	_ [56]byte
	b int64
	_ [56]byte
}

func main() {
	var c counters
	var wg sync.WaitGroup
	wg.Add(2)
	go func() {
		defer wg.Done()
		for i := 0; i < 1000; i++ {
			c.a++
		}
	}()
	go func() {
		defer wg.Done()
		for i := 0; i < 1000; i++ {
			c.b++
		}
	}()
	wg.Wait()
	fmt.Println(c.a, c.b)
}
```

<!-- check: output -->
```text
1000 1000
```

Padding changes speed, not correctness: the program is race-free because each goroutine owns one field. Truly shared data still needs atomics or locks; see [Go memory model and data races](../languages/go/memory_model_and_data_races.md) and [Threads and atomics in C](../languages/c/threads_and_atomics.md).

## Rules of thumb

- Prefer contiguous arrays, iterated in memory order. Arrays of arrays in C and Go are stored row by row, so make the last index the inner loop.
- Keep hot data small. Splitting a large record into a hot part and a cold part lets more of the hot part fit in cache.
- Avoid pointer-chasing in the hot path. Each pointer is a potential miss that cannot be prefetched.
- Do not share written data between threads unless you must; give each worker its own and combine at the end.
- Profile before tuning. See [performance and profiling in Go](../languages/go/performance_and_profiling.md), and for C [debugging native code](../languages/c/debugging_native_code.md).

## Capacity estimates

Memory also sets limits at the other end. Before building, estimate the size of the data you will hold: number of items times bytes per item, plus overhead for the structure itself, and compare that with the memory you have. See [Probability and Estimation for Engineers](probability_and_estimation_for_engineers.md) for how to do that arithmetic honestly.

## References

[^drepper]: Ulrich Drepper, *What Every Programmer Should Know About Memory*, Version 1.0, 21 November 2007, sections 3.1 to 3.3 and 6.4. https://www.akkadia.org/drepper/cpumemory.pdf (accessed 2026-12-11).
