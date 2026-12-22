---
name: choose_data_structure
description: >
  Pick the data structure from the operations the code performs most and their
  complexity, not from habit. Use when a structure choice affects performance,
  or a loop or lookup has become a bottleneck.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/fundamentals/choosing_data_structures.md
  - ../../../../wiki/engineering/fundamentals/algorithmic_complexity.md
  - ../../../../wiki/engineering/fundamentals/hashing.md
  - ../../../../wiki/engineering/fundamentals/sorting_and_searching.md
  - ../../../../wiki/engineering/fundamentals/graphs_and_dynamic_programming.md
external: []
last_verified: 2026-12-11
---

# Choose a Data Structure

**Use this when:** a structure choice will affect performance, or a hot loop/lookup has become the bottleneck.

## Rules
- **Start from the operations, by frequency.** List what the code does most (lookup by key, iterate in order, take the smallest, append/pop, membership) and pick the structure whose cheap operations are your frequent ones.
- **Contiguous array/slice is the default.** Cache-friendly, fast to iterate and append; O(n) membership and middle-insert. Use it unless an operation's cost rules it out.
- **Keyed lookup / dedup → hash map or set** (average O(1)); accept no order and worst-case degradation on adversarial keys.
- **Smallest/largest repeatedly → heap** (O(log n) push/pop). Don't sort the whole thing each time.
- **FIFO/LIFO → deque/stack/queue**, not a list you shift from the front (O(n) each).
- **Range queries / ordered iteration / "next key after x" → an ordered structure** (sorted array for load-once-read-many; a balanced tree or a DB index once it changes or must persist).
- **Measure before optimizing a "slow" structure;** confirm it's the bottleneck and that n is large enough for complexity to matter (small n: the array usually wins regardless).

## Steps
1. Write the operation mix (which operations, how often, expected n).
2. Match frequent operations to a structure whose complexity makes them cheap ([algorithmic complexity](../../../../wiki/engineering/fundamentals/algorithmic_complexity.md)).
3. Prefer a standard-library type; reach for a custom/third-party structure only when a profiled need demands it.
4. Re-check against real data sizes once it runs.

## Decisions
- If n is small and the code isn't hot → use the array; don't over-engineer.
- If you need both ordered iteration and fast updates at scale → a tree/index, not a sorted array.
- If unsure → grill the maintainer.
