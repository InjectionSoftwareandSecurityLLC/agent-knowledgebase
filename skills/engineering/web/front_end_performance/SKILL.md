---
name: front_end_performance
description: >
  Measure and improve a page's loading, responsiveness and layout stability
  (Core Web Vitals): hero image loading, lazy loading, reserved space, long
  tasks, scroll handlers. Use when a page feels slow, scores badly, or
  before shipping a content-heavy page.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/web_performance.md
  - ../../../../wiki/engineering/web/rendering_strategies.md
  - ../../../../wiki/engineering/web/event_loop_and_async_javascript.md
external: []
---

# Front-End Performance

**Use this when:** a page is slow, jumpy or unresponsive, or is about to ship with large images or much script. Scope: any site. Measure first; never optimise on a hunch.

## Rules
- **Targets (75th percentile of real loads):** LCP within 2.5 s, INP 200 ms or less, CLS 0.1 or less.
- **Change one thing, re-measure.** Record the number before and after.
- **The hero image:** an `<img>` with `src` in the initial HTML, `fetchpriority="high"`, and never `loading="lazy"`.
- **Every other image below the first screen:** `loading="lazy"`.
- **Every `img`, `video`, `iframe` and embed has `width` and `height` or a CSS `aspect-ratio`.**
- **Preload only what the parser can't see early** (a font, an image referenced only from CSS).
- **No task over 50 ms** in an event handler. Do visible work first, then `await scheduler.yield()` (check support, else `setTimeout`) before the rest.
- **Scroll, wheel and touch listeners take `{ passive: true }`.** For "has this entered the viewport" use `IntersectionObserver`, not a scroll handler.
- **Read layout, then write it:** never alternate `offsetHeight`-style reads and style writes in a loop.
- **No fixed `setTimeout` waits for loading overlays or intros;** hide them when the thing they cover is ready.
- **Heavy computation** goes to a web worker.
- **Ship less JavaScript:** for content pages prefer static HTML with plain scripts or islands over a client-rendered app.
- **Banners and embeds** that appear late get reserved space, or are inserted below the fold.

## Steps
1. Get a baseline: PageSpeed Insights (field data if the page has traffic, plus a lab run) and a DevTools Performance trace on a throttled mobile profile.
2. Name the failing metric. For LCP, find the LCP element and split the time into TTFB, load delay, load duration and render delay.
3. Apply the matching rules above, one at a time.
4. Re-measure. Keep the change only if the targeted number improved.
5. Add a note of the numbers to the pull request.

## Decisions
- If TTFB is the largest part → fix hosting and caching (CDN, cache headers), not front-end code.
- If INP is poor → record an interaction in the Performance panel and find the long task; split or move it.
- If there is no field data → say that the figures are lab figures.
- If unsure → grill the maintainer.
