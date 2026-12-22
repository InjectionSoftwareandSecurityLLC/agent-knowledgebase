---
title: The Event Loop and Asynchronous JavaScript
summary: How tasks, microtasks and rendering take turns on one thread, what promises and await really do, and the fetch, cancellation and concurrency mistakes that follow.
sensitivity: public
skills:
  - ../../../skills/engineering/web/vanilla_js_app/SKILL.md
  - ../../../skills/engineering/web/front_end_performance/SKILL.md
external: []
last_verified: 2026-12-11
---

# The Event Loop and Asynchronous JavaScript

> **In short:** JavaScript runs one piece of code at a time on a page's main thread. Finished work is picked up from queues: tasks (timers, events, network callbacks) and the higher-priority microtasks (promise callbacks). While your code runs, nothing else happens, including painting and clicks. So keep tasks short, remember that `await` yields only at the `await`, and check for cancellation and HTTP errors yourself.

## One thread, a loop, and queues

A JavaScript agent is a thread that can process one statement at a time. Because pages must never freeze waiting on a network reply or timer, the language hands such work to the platform and gets a callback later.[^execution] The runtime keeps pulling a job from a queue, runs it until the stack is empty, then pulls the next. Jobs from timers, I/O and events join the end of the queue.[^execution]

In the browser the HTML standard defines the details. An event loop has one or more task queues, and when the JavaScript execution stack empties the browser performs a microtask checkpoint.[^htmlspec] The practical rules:

| Queue | Fed by | When it runs |
|---|---|---|
| Tasks | `setTimeout`, DOM events, network, message events | One per turn of the loop |
| Microtasks | Promise callbacks (`then`, `catch`, code after `await`), `queueMicrotask` | All of them, as soon as the stack is empty and before the next task[^promises] |
| Rendering | The browser, when there is a rendering opportunity | Between tasks, typically up to once per display refresh |

Promise callbacks are microtasks, while `setTimeout` callbacks are tasks.[^promises] Rendering happens as its own task when the browser sees a rendering opportunity, for example about every 16.7 ms on a 60 Hz display.[^htmlspec] The consequence: a long-running task, or an endless chain of microtasks, blocks painting and input.

<!-- check: run -->
```js
console.log("A sync start");
setTimeout(() => console.log("G timer (task)"), 0);
Promise.resolve().then(() => console.log("D promise (microtask)"));
queueMicrotask(() => console.log("E queueMicrotask (microtask)"));
(async () => {
  console.log("B inside async function, before first await");
  await null;
  console.log("F after await (microtask)");
})();
console.log("C sync end");
```

<!-- check: output -->
```text
A sync start
B inside async function, before first await
C sync end
D promise (microtask)
E queueMicrotask (microtask)
F after await (microtask)
G timer (task)
```

Read it in letter order. All synchronous code finishes first, including the part of the `async` function up to its first `await`; an async function's code is synchronous up to and including the first `await`.[^async] Then the microtasks run in the order they were queued. The zero-delay timer comes last, because it is a task and microtasks drain first.

## Promises and `await`

A promise is a placeholder for a result that will arrive later. `then` returns a new promise, which is what lets calls chain.[^promises] `await` suspends an async function until a promise settles and lets other code run meanwhile; it does not block the thread.

If a promise rejects and nothing handles it, the browser fires an `unhandledrejection` event on the global object.[^promises] Always either `await` inside `try`/`catch` or attach `.catch`. A floating promise (called, never awaited) fails silently except for that event.

## Concurrency: `await` in a row is sequential

Writing two `await` lines one after the other runs the operations one after the other. To run them together, start both and wait for both with `Promise.all`:

- `Promise.all` fulfils with every result, and rejects as soon as any input rejects. This is called fail-fast.[^all]
- `Promise.allSettled` waits for all of them and reports each outcome, so one failure doesn't hide the rest.[^allsettled]

<!-- check: run -->
```js
const sleep = (ms, value, fail = false) =>
  new Promise((resolve, reject) =>
    setTimeout(() => (fail ? reject(new Error(`${value} failed`)) : resolve(value)), ms),
  );

// Sequential: each await waits for the one before
const sequential = [await sleep(30, "a"), await sleep(30, "b")];
console.log("sequential", sequential);

// Concurrent: start both, then wait for both
const concurrent = await Promise.all([sleep(30, "a"), sleep(30, "b")]);
console.log("concurrent", concurrent);

// all rejects as soon as one rejects; allSettled reports every outcome
try {
  await Promise.all([sleep(10, "x", true), sleep(50, "y")]);
} catch (err) {
  console.log("all:", err.message);
}
const settled = await Promise.allSettled([sleep(10, "x", true), sleep(20, "y")]);
console.log(settled.map((r) => r.status));

// Cancelling: a signal that aborts after a delay
async function work(signal) {
  await new Promise((resolve, reject) => {
    const id = setTimeout(resolve, 1000);
    signal.addEventListener("abort", () => {
      clearTimeout(id);
      reject(signal.reason);
    });
  });
}
try {
  await work(AbortSignal.timeout(20));
} catch (err) {
  console.log(err.name);
}
```

<!-- check: output -->
```text
sequential [ 'a', 'b' ]
concurrent [ 'a', 'b' ]
all: x failed
[ 'rejected', 'fulfilled' ]
TimeoutError
```

## `fetch` does not reject on HTTP errors

A `fetch()` promise rejects only when the request itself fails, such as a malformed URL or a network error. A `404` or `500` response resolves normally, and your code must check `response.ok` or `response.status`.[^fetch] Code that skips the check and calls `.json()` on an error page either throws a confusing `SyntaxError` or happily processes an error body.

```js
async function getJson(url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} for ${url}`);
  }
  return response.json();
}
```

## Cancellation and races

Starting a request when the user types, and again on the next keystroke, produces a race: responses may arrive out of order, and the last to arrive wins even if it is the stale one.[^effect] Cancel the previous work with an `AbortController` and pass its `signal` to `fetch`. `AbortSignal.timeout()` makes a signal that aborts itself after a delay, and `AbortSignal.any()` combines several signals.[^abortsignal] A fetch aborted by a timeout rejects with a `TimeoutError`.[^abortsignal] Treat an abort as an expected outcome, not a failure to log.

## Keeping the main thread free

Any task over 50 milliseconds counts as a long task, and the browser can't handle input while one runs.[^longtasks] Break big loops into chunks and yield between them: `setTimeout` works but queues the rest behind other waiting tasks, and `scheduler.yield()` is a dedicated yielding API where available.[^longtasks] For heavy computation, web.dev recommends moving it to a web worker, which runs off the main thread.[^optinp] See [web performance](web_performance.md) for how this shows up in the interaction metric.

## Traps that bite

- **`forEach(async ...)`** does not wait: `forEach` expects a synchronous function and ignores the promises it returns.[^foreach] Use `for...of` with `await`, or `Promise.all(items.map(...))`.
- **Timer delays are minimums.** A timeout can fire later than asked when the page is busy, and its function can't run until the code that called `setTimeout` has finished.[^settimeout]
- **Unchecked `response.ok`**, covered above, and unawaited promises that swallow errors.

## References

[^execution]: Mozilla contributors, *JavaScript execution model*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Execution_model (accessed 2026-12-11).
[^htmlspec]: WHATWG, *HTML Standard*, section Web application APIs (event loops). https://html.spec.whatwg.org/multipage/webappapis.html (accessed 2026-12-11).
[^promises]: Mozilla contributors, *Using promises*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Using_promises (accessed 2026-12-11).
[^async]: Mozilla contributors, *async function*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/async_function (accessed 2026-12-11).
[^all]: Mozilla contributors, *Promise.all()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/all (accessed 2026-12-11).
[^allsettled]: Mozilla contributors, *Promise.allSettled()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/allSettled (accessed 2026-12-11).
[^fetch]: Mozilla contributors, *Window: fetch() method*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Window/fetch (accessed 2026-12-11).
[^effect]: Meta Open Source, *You Might Not Need an Effect*, Fetching data, React documentation. https://react.dev/learn/you-might-not-need-an-effect (accessed 2026-12-11).
[^abortsignal]: Mozilla contributors, *AbortSignal*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/AbortSignal (accessed 2026-12-11).
[^foreach]: Mozilla contributors, *Array.prototype.forEach()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array/forEach (accessed 2026-12-11).
[^settimeout]: Mozilla contributors, *Window: setTimeout() method*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Window/setTimeout (accessed 2026-12-11).
[^optinp]: web.dev, *Optimize Interaction to Next Paint*. https://web.dev/articles/optimize-inp (accessed 2026-12-11).
[^longtasks]: web.dev, *Optimize long tasks*. https://web.dev/articles/optimize-long-tasks (accessed 2026-12-11).
