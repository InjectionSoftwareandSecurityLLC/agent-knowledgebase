---
title: Python Performance and Profiling
summary: How to find where a Python program spends its time and memory, which tools to use for micro-benchmarks, tracing and sampling, and the changes that usually matter.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/script_or_cli/SKILL.md
external: []
last_verified: 2026-12-11
---

# Python Performance and Profiling

> **In short:** Measure before changing anything. Use `timeit` to compare two small snippets, a profiler to find where a whole program spends time, and `tracemalloc` for memory. Most real speed-ups come from a better algorithm or data structure, doing less work, or moving work out of the loop, not from rewriting expressions. Python 3.15 adds a sampling profiler that can attach to a running process.

## Measure first

Guessing which part of a program is slow is usually wrong. Profile a run that resembles real use, change one thing, and measure again. Three tools cover most needs.

| Question | Tool |
|---|---|
| Which of these two snippets is faster? | `timeit` |
| Where does the whole program spend its time? | a profiler: tracing (`cProfile`) or sampling (Tachyon) |
| Where is memory going? | `tracemalloc` |
| Why does startup take long? | `python -X importtime` |

## timeit

`timeit` runs a snippet many times. It temporarily turns off garbage collection during timing by default.[^timeit] Run it as `python -m timeit "..."` for one-liners or through `timeit.repeat` for several runs. The docs advise reporting the `min()` of several repeats rather than the mean, because the lowest value is a lower bound for how fast your machine can run the snippet, and higher values come from other processes interfering.[^timeit]

<!-- check: run -->
```python
import timeit

items = list(range(20_000))
as_set = set(items)

slow = min(timeit.repeat("19_999 in items", globals=globals(), number=200, repeat=5))
fast = min(timeit.repeat("19_999 in as_set", globals=globals(), number=200, repeat=5))
print("set lookup faster than list scan:", fast < slow)
```

<!-- check: output -->
```text
set lookup faster than list scan: True
```

The program prints a comparison rather than times, since times vary between machines. The result is the usual lesson: a membership test in a `list` scans, and a `set` finds the item by its hash. Choosing the right container often beats any amount of tuning. The tutorial makes a similar point about queues: use `collections.deque`, which was designed for fast appends and pops from both ends, rather than a list.[^deque]

## Profiling a program

**Tracing profiler.** `cProfile` records every function call and return, so it gives exact call counts and precise timing, at the cost of overhead on every call. Run a script under it with `python -m cProfile -s cumulative script.py`. From Python 3.15 the implementation lives in `profiling.tracing`, with `cProfile` kept as a backward-compatible alias, and the command is `python -m profiling.tracing [-o output_file] [-s sort_order] script.py`.[^tracing] [^profiling] Sorting by cumulative time shows which entry points cost most overall, and internal time shows the hot loops.[^tracing]

**Sampling profiler.** Python 3.15's `profiling.sampling` module is named Tachyon. It takes periodic snapshots of the call stack instead of instrumenting calls. It can run a script (`python -m profiling.sampling run script.py`) or attach to a process already running (`python -m profiling.sampling attach PID`), and can produce a flame graph with `--flamegraph`.[^sampling] The docs say overhead is virtually zero because sampling happens outside the target.[^sampling] Times are estimates from sample counts: with a 10 kHz sampling rate over 10 seconds, a function in 5% of samples is estimated at 5% of the time, and the figures vary slightly between runs.[^sampling] Sampling is a poor fit for very short scripts (under one second), for exact call counts, and for telling apart differences of 1-2%. The docs point to tracing or `timeit` for those.[^sampling]

The sample interpreter used for this page was Python 3.14, which has `cProfile` but not `profiling.sampling`, so the Tachyon commands above come from the 3.15 documentation and were not run here.

Read profiler output top-down: find the function with the largest cumulative time that you control, then look inside it. A function that is called a million times and takes microseconds each can matter more than a single slow call.

## Memory

`tracemalloc` traces allocations. Call `tracemalloc.start()`, run the code, then `tracemalloc.take_snapshot()` and `snapshot.statistics("lineno")` to list the lines that allocated the most. Taking two snapshots and comparing them shows what grew, which is how you look for a leak.[^tracemalloc]

## Startup time

For command-line tools, startup is often imports. `python -X importtime script.py` shows each module's cumulative and self time.[^cmdline] Importing a heavy module only inside the function that needs it is a long-standing workaround. Python 3.15 adds explicit lazy imports: `lazy import json` defers loading until the name is first used, and is allowed only at module scope.[^w315]

## Changes that usually matter

These are judgements, to be checked with a profile:

- **Better data structure:** `set` or `dict` for lookups, `deque` for queues.
- **Do less work:** read a file once, not once per record. Move invariant work out of loops.
- **Build strings with `"".join(parts)`** rather than repeated `+=` in a loop.
- **Avoid per-item Python overhead for bulk work:** use the standard library's built-ins (`sum`, `sorted`, `max`) and compiled libraries made for the job.
- **Concurrency for waiting, processes for computing.** See [Concurrency in Python](concurrency.md).

The release notes for Python 3.15 describe an experimental JIT compiler with geometric-mean gains of 7-8% on x86-64 Linux over the standard interpreter on the pyperformance suite.[^w315] The same notes say speedups for JIT builds against no-JIT builds range from roughly a 15% slowdown to over 100% speedup. So it is an average on one benchmark suite and no promise for any given program, and the JIT is still labelled experimental.

## Traps

- **Optimising without a profile.** The slow part is rarely where you expect it.
- **Timing a single run.** Use repeats and take the minimum.
- **Profiling the wrong input.** A toy dataset hides algorithmic costs.
- **Profiling with the profiler's own overhead in the answer.** Tracing slows everything down, so use sampling for a realistic picture of a live service on 3.15.
- **Trading clarity for 2%.** Small gains rarely justify code people will struggle to read.

[^timeit]: Python documentation, [timeit: Measure execution time of small code snippets](https://docs.python.org/3/library/timeit.html) (accessed 2026-12-11).
[^deque]: Python documentation, [The Python Tutorial: Data Structures](https://docs.python.org/3/tutorial/datastructures.html), "Using Lists as Queues" (accessed 2026-12-11).
[^tracing]: Python documentation, [profiling.tracing: Deterministic profiler](https://docs.python.org/3/library/profiling.tracing.html) (accessed 2026-12-11).
[^profiling]: Python documentation, [The Python Profilers](https://docs.python.org/3/library/profile.html) (accessed 2026-12-11).
[^sampling]: Python documentation, [profiling.sampling: Statistical profiler](https://docs.python.org/3/library/profiling.sampling.html) (accessed 2026-12-11).
[^tracemalloc]: Python documentation, [tracemalloc: Trace memory allocations](https://docs.python.org/3/library/tracemalloc.html) (accessed 2026-12-11).
[^cmdline]: Python documentation, [Command line and environment](https://docs.python.org/3/using/cmdline.html), `-X importtime` (accessed 2026-12-11).
[^w315]: Python documentation, [What's new in Python 3.15](https://docs.python.org/3/whatsnew/3.15.html) (accessed 2026-12-11).
