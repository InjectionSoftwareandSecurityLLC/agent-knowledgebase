---
title: Concurrency in Python
summary: When to use threads, processes or asyncio, what the GIL does and what free-threaded builds change, and how asyncio tasks, cancellation and blocking calls behave.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/async_code/SKILL.md
  - ../../../../skills/engineering/languages/python/web_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Concurrency in Python

> **In short:** Pick by the kind of waiting. Many tasks that mostly wait on the network or disk: asyncio, or threads. Heavy computation in Python code: processes, because in the standard build only one thread runs Python bytecode at a time. Python 3.14 officially supports a free-threaded build without that limit, but it is optional and not the default. In asyncio, never call blocking code on the event loop, and hold on to your tasks.

## The GIL and free threading

In the standard CPython build, "due to the Global Interpreter Lock, only one thread can execute Python code at once". The threading docs therefore advise `multiprocessing` or `concurrent.futures.ProcessPoolExecutor` for using multi-core machines, and say threading remains appropriate for running several I/O-bound tasks at once.[^threading] Threads still help when the work is waiting, because a thread blocked on I/O does not stop the others.

Free-threaded CPython runs with the GIL disabled so threads can use several cores. It was experimental in 3.13. Python 3.14 made it officially supported but still optional, and whether it becomes the default is undecided.[^w314] [^w313] The HOWTO says an extension module that is not ready may cause the GIL to be re-enabled, and that `sys._is_gil_enabled()` reports whether it is actually disabled in the running process. `PYTHON_GIL` or `-X gil` can turn the GIL on in a free-threaded build.[^ft] Python 3.15 adds a stable ABI for free-threaded builds, which makes it easier for compiled packages to support them.[^w315] The official macOS binaries now install free-threading support by default.[^w315]

Removing the GIL does not make shared data safe. The HOWTO says free-threaded CPython aims for similar thread-safety behaviour at the Python level as the default build, and adds that sharing one iterator between threads is generally not thread-safe.[^ft] Protect shared mutable state with a lock whichever build you run.

## Which tool

| Work | Tool | Why |
|---|---|---|
| Thousands of network calls | `asyncio` | One thread, cheap tasks, explicit points where it switches |
| A few blocking calls, existing sync library | `ThreadPoolExecutor` | No rewrite needed |
| CPU-bound Python code | `ProcessPoolExecutor` | Each process has its own interpreter and GIL |
| CPU-bound code in a free-threaded build | Threads | Parallel, if your dependencies support that build |

`concurrent.futures` gives threads and processes the same interface (`submit`, `map`). Python 3.14 added `InterpreterPoolExecutor`, which runs work in separate interpreters inside one process.[^cf]

<!-- check: run -->
```python
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor


def square(n: int) -> int:
    return n * n


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        print(list(pool.map(square, range(5))))
    with ProcessPoolExecutor(max_workers=2) as pool:
        print(list(pool.map(square, range(5))))
```

<!-- check: output -->
```text
[0, 1, 4, 9, 16]
[0, 1, 4, 9, 16]
```

## Processes and how they start

A process pool starts new interpreters, and how they start differs by platform. `multiprocessing` has three start methods. `spawn` is the default on Windows and macOS. The `forkserver` method became the default on other POSIX platforms in Python 3.14, replacing `fork`.[^mp] With `spawn` and `forkserver`, the child imports your main module again, so code that starts processes must sit under `if __name__ == "__main__":`, and arguments must be picklable.[^mp] The docs show that a module which starts a process at import time, run with `spawn` or `forkserver`, fails with a `RuntimeError`. Code written for the old `fork` default on Linux may break when moved to 3.14 for this reason.

## asyncio

`asyncio.run(main())` runs a coroutine in a new event loop.[^runner] Everything on that loop shares one thread. A task gets control only when another task reaches an `await`, and it can lose it there.

Rules that matter:

- **Never block the loop.** The docs say blocking code, CPU-bound or I/O-bound, should not be called directly on the event loop thread. A one-second computation delays every other task and I/O operation by a second.[^dev] Use `await asyncio.to_thread(func)` to run it elsewhere. With the GIL enabled, a CPU-bound function in a thread still slows the loop, since the threads take turns.[^task]
- **Keep references to tasks.** The event loop only keeps weak references, so a task nobody references may be garbage collected before it finishes.[^task]
- **Prefer `asyncio.TaskGroup`.** It keeps a strong reference to each task, awaits them all, and propagates their exceptions.[^task] When one task fails, the others are cancelled. After all finish, the failures are raised together as an `ExceptionGroup`, which you handle with `except*`.[^task] This was added in 3.11.
- **Use `asyncio.timeout()`** to bound a wait. It raises `TimeoutError` when the time passes.
- **Let `CancelledError` through.** Cancellation raises `asyncio.CancelledError` in the task. If you catch it to clean up, propagate it afterwards. It derives from `BaseException`, so `except Exception` does not catch it.[^task] Task groups and timeouts rely on it, and a coroutine that swallows it can make them misbehave.[^task]

<!-- check: run -->
```python
import asyncio
import time


async def fetch(name: str, delay: float) -> str:
    await asyncio.sleep(delay)
    if name == "bad":
        raise ValueError("bad source")
    return f"{name} done"


def blocking_work() -> str:
    time.sleep(0.2)
    return "blocking done"


async def main() -> None:
    start = time.perf_counter()
    async with asyncio.TaskGroup() as tg:
        a = tg.create_task(fetch("a", 0.2))
        b = tg.create_task(fetch("b", 0.2))
        c = tg.create_task(asyncio.to_thread(blocking_work))
    print(a.result(), b.result(), c.result())
    print("took under half a second:", time.perf_counter() - start < 0.5)

    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(fetch("ok", 0.1))
            tg.create_task(fetch("bad", 0.05))
    except* ValueError as eg:
        print("failed:", [str(e) for e in eg.exceptions])

    try:
        async with asyncio.timeout(0.05):
            await asyncio.sleep(1)
    except TimeoutError:
        print("timed out")


asyncio.run(main())
```

<!-- check: output -->
```text
a done b done blocking done
took under half a second: True
failed: ['bad source']
timed out
```

Three tasks that each take 0.2 seconds finish in about 0.2 seconds together, because they overlap. Mixing async and sync code, say calling a blocking library from async handlers, is where most real problems arise. A web service built on an async framework should run blocking calls in a thread, or use libraries that are async themselves. See also [errors and logging](errors_and_logging.md) for exception groups.

## Traps

- **Threads for CPU work** in the standard build: no speed-up, and the locking is still needed.
- **A missing `__main__` guard** with process pools.
- **A blocking call inside `async def`.** The whole program stalls, and nothing reports it.
- **Fire-and-forget tasks.** A task you never await can be collected early, and its failure is only logged as "Task exception was never retrieved" when it is collected.[^task]
- **Assuming 3.14's default process start method matches 3.13's.**
- **Sharing mutable state between threads** without a lock, in either build.

[^threading]: Python documentation, [threading: Thread-based parallelism](https://docs.python.org/3/library/threading.html) (accessed 2026-12-11).
[^w313]: Python documentation, [What's new in Python 3.13](https://docs.python.org/3/whatsnew/3.13.html), "Free-threaded CPython" (accessed 2026-12-11).
[^w314]: Python documentation, [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html), "PEP 779: Free-threaded Python is officially supported" (accessed 2026-12-11).
[^w315]: Python documentation, [What's new in Python 3.15](https://docs.python.org/3/whatsnew/3.15.html) (accessed 2026-12-11).
[^ft]: Python documentation, [Python support for free threading](https://docs.python.org/3/howto/free-threading-python.html) (accessed 2026-12-11).
[^cf]: Python documentation, [concurrent.futures: Launching parallel tasks](https://docs.python.org/3/library/concurrent.futures.html) (accessed 2026-12-11).
[^mp]: Python documentation, [multiprocessing: Process-based parallelism](https://docs.python.org/3/library/multiprocessing.html) (accessed 2026-12-11).
[^runner]: Python documentation, [asyncio: Runners](https://docs.python.org/3/library/asyncio-runner.html) (accessed 2026-12-11).
[^dev]: Python documentation, [asyncio: Developing with asyncio](https://docs.python.org/3/library/asyncio-dev.html), "Running Blocking Code" (accessed 2026-12-11).
[^task]: Python documentation, [asyncio: Coroutines and Tasks](https://docs.python.org/3/library/asyncio-task.html) (accessed 2026-12-11).
