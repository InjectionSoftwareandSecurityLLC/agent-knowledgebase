---
title: HTTP Semantics
summary: What HTTP methods, status codes and conditional requests mean, and the safe/idempotent distinction that decides what a client may retry.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/design_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# HTTP Semantics

> **In short:** HTTP gives each request a method that states intent and each response a status code that states outcome. Two properties decide client behaviour: a *safe* method is read-only, and an *idempotent* method can be repeated with the same effect. GET, PUT and DELETE are idempotent; POST is not. Status codes are grouped by first digit — 2xx success, 3xx redirect, 4xx the client's fault, 5xx the server's — and the right one tells the client whether to retry, re-authenticate or give up.

HTTP is the contract between clients and servers, specified in RFC 9110. Using its semantics correctly means clients, caches and proxies behave the way you expect without special-casing.

## Methods state intent

| Method | Means | Safe | Idempotent |
|---|---|---|---|
| GET | Read a resource | yes | yes |
| HEAD | GET without the body | yes | yes |
| PUT | Create or replace at a known URL | no | yes |
| DELETE | Remove a resource | no | yes |
| POST | Process; often create under a server-chosen URL | no | no |
| PATCH | Apply a partial change | no | not inherently |

**Safe** methods are read-only: RFC 9110 defines them as those whose "defined semantics are essentially read-only".[^safe] A safe method must not change state, because clients, crawlers and prefetchers assume they can issue GETs freely.

**Idempotent** means repeating the request has the same effect as making it once. The spec's practical point is that a client making an idempotent request "knows that repeating the request will have the same intended effect, even if the original request succeeded".[^idem] That is exactly what lets a client safely retry after a dropped connection — which is why PUT (set to this value) and DELETE (ensure gone) are idempotent but POST (create another) is not.

## Status codes state outcome

The first digit is the class; a client can act on that alone, then refine.

| Code | Use for |
|---|---|
| 200 / 201 / 204 | OK / created (often with a `Location`) / success with no body |
| 301 / 304 | Moved permanently / not modified (conditional GET hit the cache) |
| 400 | Malformed request the client should not repeat unchanged |
| 401 / 403 | Not authenticated (re-auth) / authenticated but not allowed |
| 404 / 409 | Not found / conflict with current state[^conflict] |
| 422 | Well-formed but semantically invalid (validation failed) |
| 429 | Rate-limited; pair with `Retry-After` |
| 500 / 503 | Server fault / temporarily unavailable; 503 with `Retry-After`[^503] |

The 401-vs-403 distinction matters: 401 means *who are you?* (the client should authenticate), 403 means *I know who you are and you may not*. Returning 200 with an error in the body defeats every client, cache and monitor that reads the status; let the status carry the outcome.

## Conditional requests save work

A response can carry an `ETag` (a version tag) or `Last-Modified`. A later request sends `If-None-Match` or `If-Modified-Since`; if nothing changed, the server replies `304 Not Modified` with no body, saving bandwidth. The same tags power optimistic concurrency: `If-Match: "<etag>"` on a PUT makes the write apply only if the resource hasn't changed since the client read it, returning `409` or `412` otherwise — the HTTP form of the lost-update fix.

## Headers that carry meaning

- **`Content-Type`** and **`Accept`** negotiate representation (JSON, etc.). Send the right type; don't assume.
- **`Location`** names the URL a `201 Created` made, or a redirect target.
- **`Retry-After`** tells a client when to come back after 429 or 503.
- **`Authorization`** carries credentials; never put secrets in the URL, which is logged and cached.

## Why this pays off

Honouring these semantics means infrastructure you didn't write does the right thing: a CDN caches your GETs, a client library retries your idempotent calls, a proxy returns your 304s. Break them — a GET that mutates, a POST that's really idempotent, a 200 wrapping an error — and every layer needs a special case. API design ([styles](api_design_styles.md), [contracts](api_contracts_and_evolution.md)) builds on this base.

## Further reading

- IETF, [RFC 9110 *HTTP Semantics*](https://www.rfc-editor.org/rfc/rfc9110.html): the authority; dense but definitive on methods, codes and conditionals.

## References

[^safe]: R. Fielding, M. Nottingham, J. Reschke, Eds., *HTTP Semantics*, RFC 9110, §9.2.1 Safe Methods, 2022. https://www.rfc-editor.org/rfc/rfc9110.html (accessed 2026-12-11).
[^idem]: *HTTP Semantics*, RFC 9110, §9.2.2 Idempotent Methods. https://www.rfc-editor.org/rfc/rfc9110.html (accessed 2026-12-11).
[^conflict]: *HTTP Semantics*, RFC 9110, §15.5.10 409 Conflict. https://www.rfc-editor.org/rfc/rfc9110.html (accessed 2026-12-11).
[^503]: *HTTP Semantics*, RFC 9110, §15.6.4 503 Service Unavailable. https://www.rfc-editor.org/rfc/rfc9110.html (accessed 2026-12-11).
