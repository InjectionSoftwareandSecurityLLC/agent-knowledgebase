---
title: Cache Busting Strategies
summary: How browsers decide whether to reuse a cached file, and the ways to make sure visitors get new versions of scripts and styles.
sensitivity: public
skills:
  - ../../../skills/engineering/web/github_pages_hosting/SKILL.md
  - ../../../skills/engineering/build_and_release/build_automation/SKILL.md
external: []
last_verified: 2026-12-06
---

# Cache Busting Strategies

> **In short:** A cache keys files by URL, so the reliable way to deliver a new version is to give it a new URL. Putting a hash of the file's contents in the URL is correct by construction: only changed files get new URLs. Filenames are more robust than query strings, but query strings are simpler and work on plain static hosts.

Caching makes sites fast, and it also makes updates arrive late. When a host decides the caching rules for you (as GitHub Pages does), changing the URL is the only lever left.

## How a browser decides

A cached response is *fresh* while its age (time since it was generated) is below `max-age`; after that it's *stale*.[^mdn] A stale response can be **revalidated**: the browser sends its stored `ETag` back in `If-None-Match`, and the server answers `304 Not Modified` if nothing changed.[^mdn] Even without `Cache-Control`, browsers apply **heuristic caching**, by default about 10% of the time since the file was last modified.[^mdn]

The key fact for updates: "the cache distinguishes resources from one another based on their URLs", so "the cache will not be reused again if the URL changes".[^mdn]

The pattern MDN recommends combines the two: give versioned assets a long `max-age` with `immutable`, and serve the HTML with `no-cache` so it's always checked, and always points at the current asset URLs.[^mdn] Where headers can't be set, the URL change still does the essential part.

## Ways to change the URL

| Method | Example | Pros | Cons |
|---|---|---|---|
| Manual version number | `app.js?v=12` | Simple | People forget to bump it, or bump the wrong file |
| Build timestamp | `app.js?v=20261206` | Automatic | Busts every file on every build, changed or not |
| Content hash in query | `app.js?v=8da6d473` | Automatic; only changed files bust | Query string; see below |
| Content hash in filename | `app.8da6d473.js` | Most robust | Every reference and the file itself must be renamed by the build |

MDN shows all three URL forms (`bundle.v123.js`, `bundle.js?v=123`, a hashed name) as valid cache-busting styles.[^mdn]

## Query strings and proxies

Steve Souders advised in 2008 to "avoid revving with a querystring and instead rev the filename itself", because Squid, a popular proxy, "doesn't cache resources with a querystring" by default.[^souders] That made query-string busting *safe but wasteful* (files never cached by such proxies) rather than broken. A commenter noted that Squid 2.7 changed the default.[^souders] For a small static site served over HTTPS, where shared proxies can't see or cache traffic anyway, query-string hashes are a reasonable trade for simplicity.

## Doing it in a build

A build step can compute a short hash (for example the first 8 hex characters of SHA-256) of each referenced file and rewrite the `?v=` values, or filenames, in the HTML. Because the hash comes from the content, the same build on unchanged files produces the same URLs, so nothing busts needlessly. Hand-editing those values defeats the point.

## Further reading

- MDN, *HTTP caching*: freshness, validation, and the recommended patterns in full.
- [GitHub Pages and Jekyll](github_pages_and_jekyll.md): a host where headers are fixed and URL busting is the only option.

## References

[^mdn]: MDN Web Docs, *HTTP caching*. https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching (accessed 2026-12-06).
[^souders]: Steve Souders, "Revving Filenames: don't use querystring", stevesouders.com, 2008-08-23 (including reader comments). https://www.stevesouders.com/blog/2008/08/23/revving-filenames-dont-use-querystring/ (accessed 2026-12-06).
