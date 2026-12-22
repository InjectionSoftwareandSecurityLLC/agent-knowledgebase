---
title: Caching
summary: Where to cache, how HTTP caching headers work, and the hard parts — invalidation, stampedes and staleness — with rules that keep a cache from serving wrong data.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/build_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Caching

> **In short:** A cache trades freshness for speed and load by keeping a copy of a result. HTTP has a built-in caching model driven by `Cache-Control`: `max-age` sets how long a response is fresh, `no-store` forbids caching, and `ETag` lets a client revalidate cheaply. The genuinely hard parts are invalidation (knowing when a cached value is wrong), stampedes (many clients recomputing the same expired value at once), and serving stale data by accident. Cache only what tolerates being slightly old, and make the correctness rules explicit.

Caching is the fastest way to speed up a read-heavy system and the fastest way to serve subtly wrong data. The skill is knowing what is safe to cache and for how long.

## Where caches live

A request passes through several places a copy could sit: the browser; a CDN or shared proxy; a reverse proxy in front of your app; an in-process memory cache; a shared cache like Redis; and the database's own buffers. Each is faster and closer than the next layer down. The nearer the cache to the client, the bigger the win and the harder it is to invalidate — you can't reach into a browser to clear something.

## HTTP caching: let the protocol do it

For anything served over HTTP, the standard model (RFC 9111, summarised well by MDN) often means you write no cache code at all — you set headers and the browser and CDN cooperate:[^mdn]

- **`Cache-Control: max-age=N`** — fresh for N seconds; serve from cache without asking.
- **`Cache-Control: no-store`** — never cache (use for anything private or sensitive).
- **`Cache-Control: private`** vs **`public`** — may a shared cache (CDN) keep it, or only the browser?
- **`ETag`** / **`Last-Modified`** with revalidation — when a cached copy expires, the client asks "still valid?" and gets a cheap `304 Not Modified` if so ([HTTP semantics](http_semantics.md)).
- **`stale-while-revalidate`** — serve the stale copy immediately while refreshing in the background.

A classic pattern for static assets is a long `max-age` plus a content hash in the filename, so a new version is a new URL and the old one can be cached forever ([cache busting](../web/cache_busting_strategies.md)).

## The hard parts

**Invalidation.** The old joke runs that there are only two hard things in computer science: cache invalidation and naming things. The reliable approaches: a short TTL (accept staleness up to N seconds — simplest, and enough surprisingly often); explicit invalidation (delete the key when the underlying data changes — correct but you must find every write path); or key the cache on a version of the data so a change makes a new key. Choose per value based on how wrong a stale read may be.

**Stampedes (thundering herd).** When a popular cached value expires, every request that missed recomputes it at once, hammering the database. Defend with a short lock so only one request recomputes while others wait or serve stale, with `stale-while-revalidate`, or by refreshing ahead of expiry.

**Staleness and correctness.** Never cache something whose staleness causes harm — a permission check, a balance, anything a security decision depends on. Cache the expensive, rarely-changing, and tolerant-of-slightly-old: a rendered page, a product catalogue, a computed aggregate.

## Rules

- **Decide the correctness rule first:** how stale may this be before it's wrong? That number is your TTL.
- **Cache keys include everything that varies the result** — user, locale, query parameters — or you serve one user another's data. (The most dangerous cache bug: a per-user response cached publicly.)
- **Never cache private data in a shared cache.** Mark it `private` or `no-store`.
- **Prefer HTTP caching and short TTLs** over hand-rolled invalidation you have to keep correct across every write.
- **Measure the hit rate.** A cache with a low hit rate adds complexity and memory for little gain.

## Further reading

- MDN, [*HTTP caching*](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching): the practical guide to the headers and their interactions.
- IETF, [RFC 9111 *HTTP Caching*](https://www.rfc-editor.org/rfc/rfc9111.html): the specification behind it.

## References

[^mdn]: MDN Web Docs, *HTTP caching*. https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching (accessed 2026-12-11).
