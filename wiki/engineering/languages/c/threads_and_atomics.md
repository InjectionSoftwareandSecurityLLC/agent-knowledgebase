---
title: Threads and Atomics in C
summary: How C runs code on several threads with POSIX threads and the C11 threads API, why shared data needs locks or atomics, and what the memory orders mean.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Threads and Atomics in C

> **In short:** Threads run several paths through one program at once, sharing all its memory. Two threads touching the same data without coordination is a data race, which is undefined behaviour. Guard shared data with a mutex, or for a single counter or flag use an atomic. Most code should want sequential consistency, the default and easiest order to reason about; the relaxed orders are a specialist tool.

C offers two threading APIs. POSIX threads (pthreads) are older, ubiquitous on Unix, and richer. The C11 `<threads.h>` API is standard C but optional — a compiler may define `__STDC_NO_THREADS__` to say it is absent[^optional] — and macOS's libc has long been one that omits it. For portable Unix code, pthreads is still the safer bet; the concepts are the same either way.

## Starting a thread

`pthread_create` "shall create a new thread … within a process",[^pcreate] running a function you pass, with one `void *` argument. `pthread_join` waits for it to finish and collects its return, the thread-level counterpart of `waitpid`. The C11 spelling is `thrd_create` and `thrd_join`.[^threads]

## The data race is the core problem

Threads share all memory, so two of them can read and write the same variable at once. If at least one writes and they are not ordered, the result is a *data race*, and the C standard makes a program with a data race have undefined behaviour — not *the last writer wins* but no defined meaning at all. `x++` is the classic trap: it is a load, an add and a store, and two threads interleaving those steps lose increments. The compiler and CPU also reorder and cache memory, so reasoning about raw shared variables across threads is hopeless. Two tools fix this: mutexes and atomics.

## Mutexes guard sections

A mutex makes threads take turns. One thread locks it, works on the shared data, and unlocks; any other thread that tries to lock waits. Everything touched between lock and unlock is safe. The rules that keep mutexes from becoming their own problem:

- **Lock for as short a time as possible**, but around the *whole* invariant — never release halfway through an update that must be seen as one.
- **Always lock multiple mutexes in the same order**, everywhere, or two threads each holding one and waiting for the other will deadlock.
- **Pair a mutex with a condition variable** when a thread must wait for a state (a queue becoming non-empty) rather than just for exclusive access.

The maintainer's own Go services keep each piece of shared state in a struct beside its mutex; the same discipline works in C — put the `pthread_mutex_t` next to the data it guards and never touch the data without it.

## Atomics for a single value

When the shared state is one integer or pointer — a counter, a flag, a stop signal — a mutex is heavier than needed. C11 atomics make one variable safe on their own. Declaring it `_Atomic` makes ordinary operations on it indivisible (the keyword and `<stdatomic.h>` are absent if the compiler defines `__STDC_NO_ATOMICS__`):[^atomic]

<!-- check: run -->
```c
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>

static atomic_int counter = 0;

static void *worker(void *arg) {
    (void)arg;
    for (int i = 0; i < 100000; i++)
        atomic_fetch_add(&counter, 1);    // indivisible: no lost increments
    return NULL;
}

int main(void) {
    pthread_t t[4];
    for (int i = 0; i < 4; i++) pthread_create(&t[i], NULL, worker, NULL);
    for (int i = 0; i < 4; i++) pthread_join(t[i], NULL);
    printf("%d\n", atomic_load(&counter));
    return 0;
}
```

<!-- check: output -->
```text
400000
```

Replace `atomic_int` with a plain `int` and the same program loses increments and has undefined behaviour. (This sample uses pthreads, which is portable across Unix; the C11 spelling would be `thrd_create`/`thrd_join` where `<threads.h>` is present. `<stdatomic.h>` is available on the common toolchains including Apple clang.)

## Memory orders

Every atomic operation carries a memory order that says how it is ordered against other memory. The default, `memory_order_seq_cst`, gives sequential consistency: all threads agree on one global order of these operations. It is the easiest to reason about and the right default. At the other end, `memory_order_relaxed` is "Relaxed operation: there are no synchronization or ordering constraints imposed on other reads or writes, only this operation's atomicity is guaranteed".[^order] It is correct only for things like a statistics counter whose ordering against other data never matters.

Between them sit release and acquire, which pair up: a release store and a later acquire load of the same atomic establish that everything the releasing thread wrote before the store is visible to the acquiring thread after the load. That is exactly what implements a lock. **Use the default everywhere until a profile proves an atomic is hot and you can prove the weaker order is correct.** Relaxed and acquire/release are among the easiest things in C to get subtly, unreproducibly wrong.

## Finding races

Reasoning does not scale; tooling does. Clang and GCC's ThreadSanitizer (`-fsanitize=thread`) instruments a program to detect data races at run time, and it finds races that did not happen to go wrong on this run. Run your threaded tests under it. It is separate from AddressSanitizer and has its own build.

## Threads or processes?

Threads share memory, which is their power and their danger: cheap communication, but every bug in one can corrupt the whole program. Separate processes (see [POSIX processes](posix_processes_files_and_sockets.md)) are isolated and communicate through pipes or sockets, which is safer and the model behind much Unix software. Reach for threads when the work genuinely shares a large mutable structure; otherwise processes are often simpler to get right.

## Further reading

- cppreference, [*Concurrency support library*](https://en.cppreference.com/w/c/thread.html) and [*Atomic operations library*](https://en.cppreference.com/w/c/atomic.html): the C11 API, with examples.
- The Open Group, [`pthread_create`](https://pubs.opengroup.org/onlinepubs/9799919799/functions/pthread_create.html): the POSIX threading reference.

## References

[^optional]: cppreference.com, *Concurrency support library*, notes on `__STDC_NO_THREADS__`. https://en.cppreference.com/w/c/thread.html (accessed 2026-12-11).
[^pcreate]: The Open Group, *pthread_create*, POSIX.1-2024 System Interfaces. https://pubs.opengroup.org/onlinepubs/9799919799/functions/pthread_create.html (accessed 2026-12-11).
[^threads]: cppreference.com, *Concurrency support library*. https://en.cppreference.com/w/c/thread.html (accessed 2026-12-11).
[^atomic]: cppreference.com, *Atomic operations library*, notes on `__STDC_NO_ATOMICS__`. https://en.cppreference.com/w/c/atomic.html (accessed 2026-12-11).
[^order]: cppreference.com, *memory_order*, Relaxed ordering. https://en.cppreference.com/w/c/atomic/memory_order.html (accessed 2026-12-11).
