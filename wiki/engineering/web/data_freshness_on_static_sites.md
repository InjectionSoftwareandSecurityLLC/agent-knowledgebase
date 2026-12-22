---
title: Data Freshness on Static Sites
summary: How a site with no server can still show current third-party data, combining build-time data, live browser fetches, and scheduled rebuilds.
sensitivity: public
skills:
  - ../../../skills/engineering/web/baked_data_pipeline/SKILL.md
external: []
last_verified: 2026-12-06
---

# Data Freshness on Static Sites

> **In short:** Use three layers. Data baked into the site at build time always works; a live fetch in the browser refreshes it when the source allows cross-origin reads; a scheduled CI job rebuilds the baked data for sources the browser can't reach. Cache live results briefly in `localStorage`, and never let a failed fetch replace good data with empty values.

Static hosting is fast, cheap and robust, but it serves whatever was last built. Show counts, play numbers, catalogues and shop items change on their own schedule. A few patterns keep them current without giving up static hosting.

## Three layers

| Layer | Fresh when | Works without the source? | Limits |
|---|---|---|---|
| **Baked** (a data file generated at build time) | Last build | Yes | Only as fresh as the last build |
| **Live** (`fetch()` in the browser) | Each visit (or per cache period) | No | Only sources that allow cross-origin reads |
| **Scheduled** (CI rebuilds the baked data) | Each scheduled run | Yes | Timing isn't guaranteed |

The page loads with baked data immediately, then upgrades to live data where it can. Visitors see something sensible even when every source is down.

## What the browser can fetch

`fetch()` follows the same-origin policy, so a page "can only request resources from the same origin the application was loaded from unless the response from other origins includes the right CORS headers".[^cors] CORS is "an HTTP-header based mechanism" by which a server opts in, chiefly through `Access-Control-Allow-Origin`.[^cors] Public APIs that send it can be read live; pages that don't, or sources that need secret keys or a real browser to render, belong in the scheduled layer.

## A small cache in the browser

`localStorage` keeps strings across visits ("persists even when the browser is closed and reopened"), so objects are stored with `JSON.stringify()`.[^webstorage] Saving a timestamp next to the data gives a simple time-to-live: reuse the cached value until it's older than, say, an hour, then fetch again.

Keep the payloads small. Browsers allow about "5 MiB of local storage … per origin" and throw `QuotaExceededError` beyond it, so writes belong in a `try…catch`.[^quota] Some private-browsing modes even present a storage area with a quota of zero.[^webstorage]

## Scheduled rebuilds

GitHub Actions can run a workflow on a cron schedule. Three properties shape the design:[^schedule]

- Schedules are in **UTC**, at most once every 5 minutes, and run on the latest commit of the default branch.
- Runs "can be delayed during periods of high loads", and some queued jobs may be dropped. Don't promise exact times.
- In a public repository, scheduled workflows "are automatically disabled when no repository activity has occurred in 60 days". A data job on a quiet site can silently stop.

A scheduled job that commits refreshed data straight to the default branch also means local clones fall behind daily; pull before branching.

## Never overwrite good data with nothing

Scrapers and APIs fail: a layout changes, a rate limit hits, a page returns zero. A pipeline that writes whatever it got will one day publish zeros over correct numbers. The safer rule is to treat an empty or zero result as a failure: keep the previous value and report the problem. Values entered by hand (for sources with no API) should live in a separate file the automation never writes.

## Further reading

- MDN, *Cross-Origin Resource Sharing (CORS)*: which requests are simple, which are preflighted, and the headers involved.
- GitHub Docs, *Events that trigger workflows*: the full `schedule` rules.

## References

[^cors]: MDN Web Docs, *Cross-Origin Resource Sharing (CORS)*. https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS (accessed 2026-12-06).
[^webstorage]: MDN Web Docs, *Using the Web Storage API*. https://developer.mozilla.org/en-US/docs/Web/API/Web_Storage_API/Using_the_Web_Storage_API (accessed 2026-12-06).
[^quota]: MDN Web Docs, *Storage quotas and eviction criteria*. https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria (accessed 2026-12-06).
[^schedule]: GitHub Docs, *Events that trigger workflows*, "schedule". https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows (accessed 2026-12-06).
