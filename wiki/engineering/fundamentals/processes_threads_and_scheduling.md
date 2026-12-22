---
title: Processes, Threads and Scheduling
summary: What a process and a thread are, what the operating system scheduler does, how Go goroutines and Python threads map onto that, and how to size and reason about parallel work.
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/estimate_capacity/SKILL.md
external: []
last_verified: 2026-12-11
---

# Processes, Threads and Scheduling

> **In short:** A process is a running program with its own memory; a thread is a unit of execution inside a process that shares that memory. The operating system's scheduler time-slices threads across CPU cores. Processes isolate; threads share and therefore need synchronization. Go goroutines and Python threads are layered on top of this, with limits you should know.

## Processes

The operating-systems textbook *Operating Systems: Three Easy Pieces* (OSTEP) defines a process as a running program, summarized by its machine state, of which memory is the most obvious part.[^ostep-proc] The OS gives each process the illusion of a large, private address space and multiplexes those spaces across physical memory.[^ostep-threads]

On POSIX systems `fork()` creates a process by duplicating the caller; the child runs in a separate memory space that starts as a copy of the parent's.[^fork] Linux implements this with copy-on-write pages, so the cost is the copying of page tables and the child's own task structure, not the whole memory.[^fork] A process then usually calls one of the `exec` functions to run a different program. Starting external programs from your code is the subject of the language articles ([Python](../languages/python/files_subprocesses_and_text.md), [C and POSIX](../languages/c/posix_processes_files_and_sockets.md)).

Isolation is the point. A crash, a runaway allocation or a corrupted pointer in one process does not touch another. Processes talk through explicit channels: pipes, sockets, files, shared-memory regions.

## Threads

A thread is a flow of execution inside a process. The Linux `pthreads(7)` page puts it concisely: a single process can contain multiple threads, all running the same program; they share the same global memory (data and heap segments) and each has its own stack.[^pthreads]

Sharing is the benefit and the hazard. Two threads can read and write the same variable with no copying, and if they do so without coordination the result depends on timing. OSTEP calls this a race condition, or more specifically a data race: the outcome depends on the timing of the code's execution.[^ostep-threads] The cure is synchronization (locks, atomics, channels); see [Concurrency Models](concurrency_models.md).

<!-- check: run -->
```python
import os
import threading

data = {"n": 0}

# A child process gets a copy of memory: its change is invisible to the parent.
pid = os.fork()
if pid == 0:
    data["n"] = 100
    os._exit(0)
os.waitpid(pid, 0)
print("after fork child:", data["n"])

# A thread shares memory: its change is visible.
t = threading.Thread(target=lambda: data.update(n=200))
t.start()
t.join()
print("after thread:", data["n"])
```

<!-- check: output -->
```text
after fork child: 0
after thread: 200
```

(`os.fork` exists on Unix only.) One more trap: if a multi-threaded process calls `fork()`, POSIX says the child contains a replica of only the calling thread but of the entire address space, possibly including the state of mutexes held by other threads. The child should then do only async-signal-safe operations until it calls `exec`.[^posixfork] Forking from a multi-threaded program is a classic source of deadlocks.

## The scheduler

There are usually more runnable threads than cores. The scheduler decides which run, and for how long. A context switch from one thread to another saves the first one's register state and restores the second's.[^ostep-threads] The basic technique is time sharing: let each have the CPU for a little while, then switch.[^ostep-proc] OSTEP's round-robin policy runs a job for a *time slice*, then moves to the next in the run queue.[^ostep-sched]

Schedulers trade off two metrics that OSTEP separates. *Turnaround time* is when a job finishes minus when it arrived; *response time* is the delay until it first runs.[^ostep-sched] A policy that is good for one can be bad for the other: running jobs to completion minimizes waste but makes interactive tasks wait. The multi-level feedback queue family lowers the priority of jobs that use their full allotment and keeps jobs that give up the CPU early (for example to wait on I/O) at high priority, and has to guard against starvation of low-priority work.[^ostep-mlfq]

On Linux, the `sched(7)` page describes the normal time-sharing policies, where the `nice` value adjusts a thread's share, and separate real-time policies (`SCHED_FIFO`, `SCHED_RR`) with static priorities from 1 to 99 that always preempt normal threads.[^sched] The practical reading for application code:

- Thread priority and affinity are rarely worth touching. Real-time policies can starve everything else.
- Scheduling is **preemptive and not under your control**: a thread can be paused between any two instructions. Code must be correct under every interleaving.
- Do not use `sleep` to wait for another thread. Use a primitive that says *wake me when it is ready*.

## CPU-bound and I/O-bound work

A *CPU-bound* task keeps a core busy; more threads than cores add only switching overhead. An *I/O-bound* task spends most of its time waiting for disk or network, so many can overlap on a few cores. This split drives pool sizing:

| Work | Sensible parallelism |
|---|---|
| CPU-bound | About the number of cores available to you |
| I/O-bound | Much higher, bounded by what the remote side and your memory tolerate |
| Mixed | Separate pools so slow I/O cannot starve the CPU work, and vice versa |

*Cores available to you* is not always *cores in the machine*. Since Go 1.25, `GOMAXPROCS` defaults to the lower of the logical CPU count and the cgroup CPU bandwidth limit on Linux, and is updated at run time if those change.[^go125] Older Go versions, and many other runtimes, see the host's CPU count even inside a container with a smaller limit.

## How languages sit on top

**Go** runs many goroutines on a smaller number of OS threads. `GOMAXPROCS` limits the number of OS threads that can execute user-level Go code simultaneously, and there is no limit on the number blocked in system calls.[^goruntime] So starting a thousand goroutines is cheap, but only `GOMAXPROCS` of them make progress at any instant.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"runtime"
	"sync"
)

func main() {
	// Parallelism is capped by GOMAXPROCS; goroutines are not.
	fmt.Println("goroutines can outnumber it:", 1000 > runtime.GOMAXPROCS(0))

	var wg sync.WaitGroup
	results := make([]int, 1000) // each goroutine owns one slot: no sharing, no lock
	for i := range results {
		wg.Add(1)
		go func() {
			defer wg.Done()
			results[i] = i * i
		}()
	}
	wg.Wait()
	fmt.Println(results[999])
}
```

<!-- check: output -->
```text
goroutines can outnumber it: true
998001
```

(The first line is true on any machine with fewer than 1,000 usable cores.) See [Concurrency in Go](../languages/go/concurrency.md).

**Python**. In CPython's standard build, the Global Interpreter Lock lets only one thread execute Python code at a time, so threads help I/O-bound work but not CPU-bound work; the documentation recommends `multiprocessing` or `concurrent.futures.ProcessPoolExecutor` to use several cores.[^threading] Python 3.14 officially supports a free-threaded build with the GIL disabled,[^whatsnew314] where threads run in parallel; it is a separate build, and extension modules not ready for it can re-enable the GIL.[^freethreading] See [Concurrency in Python](../languages/python/concurrency.md).

**C** gives you the raw pthreads and processes; see [Threads and Atomics in C](../languages/c/threads_and_atomics.md).

## Traps

- **More threads than cores for CPU work.** Throughput does not rise and latency does.
- **Unbounded concurrency.** One thread or goroutine per incoming item exhausts memory or a downstream service. Bound it with a worker pool or semaphore.
- **Shared mutable state** without synchronization, including in "read-mostly" code.
- **Fork in a threaded program** (above), and inheriting file descriptors you did not mean to share.
- **Assuming scheduling order.** Output that looks sequential in testing can interleave in production.
- **Blocking in an event loop** or a small thread pool: one slow call stalls everything that shares the thread.

## References

[^ostep-proc]: Remzi H. Arpaci-Dusseau and Andrea C. Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*, Chapter 4, "The Abstraction: The Process". https://pages.cs.wisc.edu/~remzi/OSTEP/cpu-intro.pdf (accessed 2026-12-11).
[^ostep-threads]: Remzi H. Arpaci-Dusseau and Andrea C. Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*, Chapter 26, "Concurrency: An Introduction". https://pages.cs.wisc.edu/~remzi/OSTEP/threads-intro.pdf (accessed 2026-12-11).
[^ostep-sched]: Remzi H. Arpaci-Dusseau and Andrea C. Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*, Chapter 7, "Scheduling: Introduction". https://pages.cs.wisc.edu/~remzi/OSTEP/cpu-sched.pdf (accessed 2026-12-11).
[^ostep-mlfq]: Remzi H. Arpaci-Dusseau and Andrea C. Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*, Chapter 8, "Scheduling: The Multi-Level Feedback Queue". https://pages.cs.wisc.edu/~remzi/OSTEP/cpu-sched-mlfq.pdf (accessed 2026-12-11).
[^fork]: The Linux man-pages project, *fork(2)*. https://man7.org/linux/man-pages/man2/fork.2.html (accessed 2026-12-11).
[^posixfork]: The Open Group, *POSIX.1-2024: fork*. https://pubs.opengroup.org/onlinepubs/9799919799/functions/fork.html (accessed 2026-12-11).
[^pthreads]: The Linux man-pages project, *pthreads(7)*. https://man7.org/linux/man-pages/man7/pthreads.7.html (accessed 2026-12-11).
[^sched]: The Linux man-pages project, *sched(7)*. https://man7.org/linux/man-pages/man7/sched.7.html (accessed 2026-12-11).
[^go125]: The Go Authors, *Go 1.25 Release Notes*, "Container-aware GOMAXPROCS". https://go.dev/doc/go1.25 (accessed 2026-12-11).
[^goruntime]: The Go Authors, *Package runtime*, "Environment Variables". https://pkg.go.dev/runtime (accessed 2026-12-11).
[^threading]: Python Software Foundation, *threading: Thread-based parallelism*. https://docs.python.org/3/library/threading.html (accessed 2026-12-11).
[^whatsnew314]: Python Software Foundation, *What's New In Python 3.14*, "PEP 779: Free-threaded Python is officially supported". https://docs.python.org/3/whatsnew/3.14.html (accessed 2026-12-11).
[^freethreading]: Python Software Foundation, *Python support for free threading*. https://docs.python.org/3/howto/free-threading-python.html (accessed 2026-12-11).
