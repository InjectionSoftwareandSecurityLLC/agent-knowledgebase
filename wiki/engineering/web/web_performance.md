---
title: Web Performance
summary: "What the three Core Web Vitals measure, how to find out which one is hurting, and the fixes that usually matter: image loading, layout stability and keeping the main thread free."
sensitivity: public
skills:
  - ../../../skills/engineering/web/front_end_performance/SKILL.md
  - ../../../skills/engineering/web/layout_and_styling/SKILL.md
external: []
last_verified: 2026-12-11
---

# Web Performance

> **In short:** Measure first. Three user-centred numbers, Largest Contentful Paint, Interaction to Next Paint and Cumulative Layout Shift, cover loading, responsiveness and stability. Each has a few well-known causes: a late or lazy-loaded hero image, long tasks on the main thread, and images or embeds with no reserved space. Fix the one the data points at.

## The Core Web Vitals

Core Web Vitals are three metrics and their "good" thresholds:[^vitals]

| Metric | Measures | Good |
|---|---|---|
| Largest Contentful Paint (LCP) | Loading: when the largest image, text block or video in the viewport renders | Within 2.5 seconds of the page starting to load |
| Interaction to Next Paint (INP) | Responsiveness: how long the page takes to show a response after an interaction | 200 milliseconds or less |
| Cumulative Layout Shift (CLS) | Visual stability: how much visible content jumps | 0.1 or less |

The target is met when the 75th percentile of page loads, segmented across mobile and desktop, is within the threshold.[^vitals] That makes the unit of measurement *real users' loads*, not a single test on your laptop. INP is the successor to First Input Delay.[^inp]

**Field versus lab.** Field data (from real visits, such as the Chrome User Experience Report or your own measurements) says whether users have a problem. Lab data (Lighthouse, DevTools traces) lets you reproduce and fix it. A static site with little traffic may have no field data at all; then the lab is what you have, and you should say so.[^optlcp]

## Loading: LCP

Break LCP into four parts, which tells you where the time goes:[^optlcp]

1. **Time to First Byte**: from the user starting navigation to the first byte of HTML.
2. **Resource load delay**: from first byte until the browser starts loading the LCP resource (zero if the element is text with a system font).
3. **Resource load duration**: downloading that resource.
4. **Element render delay**: from the resource finishing to the element being painted.

Most of the avoidable time is usually in the second part: the browser finds the hero image late. Fixes follow:

- **Make the LCP image an `<img>` whose `src` is in the initial HTML**, so the browser discovers it early; a CSS background image needs a `<link rel="preload">` to be found as early. Setting `loading="lazy"` on the LCP image delays it, so never lazy-load the first screen.[^optlcp]
- **Raise its priority** with `fetchpriority="high"` on the image.[^fetchpriority]
- **Preload** critical assets the parser can't see early, such as a font or an image referenced only from CSS.[^preload]
- **Lazy-load the rest.** `loading="lazy"` on images below the viewport defers their fetching.[^lazy]

```html
<img src="/img/hero.avif" width="1200" height="600" fetchpriority="high" alt="Stage lights over a crowd">
<img src="/img/gallery-1.avif" width="600" height="400" loading="lazy" alt="Drummer mid-song">
```

A slow first byte is mostly a hosting problem rather than a front-end one; the LCP guide treats it as the first of the four parts.[^optlcp] A content delivery network and caching are the usual levers. See [cache busting strategies](cache_busting_strategies.md) for the caching half.

## Stability: CLS

Layout shift is caused by content that changes size or position after it was first drawn. The most common causes are images without dimensions and ads, embeds and iframes without dimensions.[^cls] The fix is to reserve the space: always include `width` and `height` attributes on images and videos, or use the CSS `aspect-ratio` property, so the browser can allocate the box before the file arrives.[^cls] Banners and forms that pop in and push the rest of the page down do the same damage.[^cls] Animate with `transform`, because changing `top` and `left` causes layout shifts even when the element is on its own layer.[^cls]

## Responsiveness: INP

An interaction has three parts: **input delay** (until handlers start), **processing time** (the handlers), and **presentation delay** (until the next frame is painted).[^optinp] Any main-thread task over 50 milliseconds is a long task, and while one runs the browser can't respond to input.[^longtasks] That makes the rule for event handlers simple: do as little as possible in them, and do the rest later.

Yield to the main thread so the browser can paint between chunks of work. `scheduler.yield()` returns a promise that resolves in a later task, so the code after `await` runs in a new task; check browser support and fall back to `setTimeout`, which works but queues your remaining work behind other waiting tasks.[^longtasks]

```js
async function saveSettings() {
  validateForm();
  showSpinner();
  updateUI();                  // visible work first

  await (globalThis.scheduler?.yield?.() ?? new Promise((r) => setTimeout(r, 0)));

  saveToDatabase();            // invisible work after the browser has painted
  sendAnalytics();
}
```

Other common causes, and fixes:

- **Forced synchronous layout (layout thrashing).** Reading a layout value such as `offsetHeight` after writing a style makes the browser recompute layout immediately. Read all values first, then write.[^layout]
- **Handlers on `scroll` and `touch` events.** A listener registered with `{ passive: true }` promises never to call `preventDefault()`, which lets the browser scroll without waiting for your code.[^addlistener] For logic that depends on whether an element has scrolled into view, an `IntersectionObserver` reports intersections asynchronously instead of running on every scroll event.[^io]
- **Too much JavaScript.** Less script to download and run helps every metric. See [modules, bundlers and build tools](modules_bundlers_and_build_tools.md), and the [rendering strategies](rendering_strategies.md) article for sending less of it.
- **Heavy computation.** Move it to a web worker so it runs off the main thread.[^optinp]

```js
window.addEventListener("scroll", onScroll, { passive: true });

const observer = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (entry.isIntersecting) entry.target.classList.add("visible");
  }
});
document.querySelectorAll(".reveal").forEach((el) => observer.observe(el));
```

## Measuring

1. **PageSpeed Insights** shows field data from Chrome users (when the page has enough traffic) next to a lab run.[^optlcp]
2. **Chrome DevTools' Performance panel** shows your local LCP beside the field figure, and a trace with the LCP sub-part breakdown.[^optlcp]
3. **Your own field data**: the `web-vitals` JavaScript library measures all the Core Web Vitals from real visits, and its numbers may differ somewhat from the Chrome User Experience Report.[^vitals]

Change one thing at a time and re-measure; an optimisation that doesn't move the number you chose is churn.

## Traps that bite

- **Optimising a score instead of the metric a user feels.** Pick the failing Core Web Vital first.
- **Lazy-loading everything**, including the hero image.[^optlcp]
- **Images with no dimensions.**[^cls]
- **Doing the work in the click handler** that could run after the next paint.[^optinp]
- **Judging from a fast laptop on fast Wi-Fi.** The 75th percentile is a slower device than yours.[^vitals]

## References

[^vitals]: web.dev, *Web Vitals*. https://web.dev/articles/vitals (accessed 2026-12-11).
[^inp]: web.dev, *Interaction to Next Paint (INP)*. https://web.dev/articles/inp (accessed 2026-12-11).
[^optlcp]: web.dev, *Optimize Largest Contentful Paint*. https://web.dev/articles/optimize-lcp (accessed 2026-12-11).
[^fetchpriority]: web.dev, *Optimize resource loading with the Fetch Priority API*. https://web.dev/articles/fetch-priority (accessed 2026-12-11).
[^preload]: web.dev, *Preload critical assets to improve loading speed*. https://web.dev/articles/preload-critical-assets (accessed 2026-12-11).
[^lazy]: web.dev, *Browser-level image lazy loading for the web*. https://web.dev/articles/browser-level-image-lazy-loading (accessed 2026-12-11).
[^cls]: web.dev, *Optimize Cumulative Layout Shift*. https://web.dev/articles/optimize-cls (accessed 2026-12-11).
[^optinp]: web.dev, *Optimize Interaction to Next Paint*. https://web.dev/articles/optimize-inp (accessed 2026-12-11).
[^longtasks]: web.dev, *Optimize long tasks*. https://web.dev/articles/optimize-long-tasks (accessed 2026-12-11).
[^layout]: web.dev, *Avoid large, complex layouts and layout thrashing*. https://web.dev/articles/avoid-large-complex-layouts-and-layout-thrashing (accessed 2026-12-11).
[^addlistener]: Mozilla contributors, *EventTarget: addEventListener() method*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/EventTarget/addEventListener (accessed 2026-12-11).
[^io]: Mozilla contributors, *IntersectionObserver*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/IntersectionObserver (accessed 2026-12-11).
