---
name: async_code
description: >
  Write Python code that uses asyncio, threads or processes: tasks, timeouts,
  cancellation, blocking calls, and an HTTP client. Use when adding concurrency
  to Python, or reviewing async def code.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/concurrency.md
  - ../../../../../wiki/engineering/languages/python/errors_and_logging.md
external: []
---

# Python Async and Concurrency

**Use this when:** writing or reviewing Python that runs things concurrently. Scope: universal. Examples target Python 3.11 or later.

## Rules
- **Choose by the wait:** many network or disk waits → `asyncio`; a few blocking calls from sync libraries → `ThreadPoolExecutor`; CPU-bound Python code → `ProcessPoolExecutor`. Do not use threads for CPU work in a standard (GIL) build.
- **One entry:** `asyncio.run(main())` once, at the top of the program. Not inside a running loop.
- **Never block the loop:** no `time.sleep`, `requests`, blocking file or subprocess calls inside `async def`. Wrap them: `await asyncio.to_thread(func, ...)`.
- **Start tasks with `asyncio.TaskGroup`** (`async with asyncio.TaskGroup() as tg: tg.create_task(...)`). A bare `asyncio.create_task()` result must be kept in a variable or set until it finishes.
- **Failures** from a task group arrive as an `ExceptionGroup`: handle with `except*`.
- **Bound every wait:** `async with asyncio.timeout(seconds):`. It raises `TimeoutError`.
- **Cancellation:** never swallow `asyncio.CancelledError`. If you catch it to clean up, re-raise it. Cleanup goes in `try/finally`.
- **HTTP:** one shared `httpx.AsyncClient` used with `async with`, created once and passed in, not one per request. Set `timeout=` explicitly (httpx's default is 5 seconds of inactivity).
- **Shared state** touched from threads gets a `threading.Lock`; free-threaded builds do not make shared data safe.
- **Process pools:** the entry point sits under `if __name__ == "__main__":`, and arguments must be picklable.
- **Tests** for async code use plain `def` tests that call `asyncio.run(...)`, unless the project already uses an async pytest plugin.

## Steps
1. Write the coroutine functions, then a single `async def main()`.
2. Run with asyncio debug mode while developing: `PYTHONASYNCIODEBUG=1 .venv/bin/python -X dev app.py`. Debug mode logs callbacks that take longer than 100 milliseconds.
3. Check that no `async def` calls a blocking function: search for `time.sleep(`, `requests.`, `open(` inside coroutines.

## Decisions
- If a library offers only a sync API → run it with `asyncio.to_thread`, or use the sync code in a thread pool.
- If the work is CPU-bound and the project targets a free-threaded build → threads may work; test on that build before relying on it.
- If a web framework runs the code → follow its rule for `def` versus `async def` handlers (see [web_api](../web_api/SKILL.md)).
- If unsure → grill the maintainer.
