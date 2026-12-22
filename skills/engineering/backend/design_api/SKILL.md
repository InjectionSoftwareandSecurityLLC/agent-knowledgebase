---
name: design_api
description: >
  Design an HTTP/RPC API the maintainer's way: right methods and status codes,
  a written contract, additive evolution, and standard errors. Use when
  creating or changing an API other code will call.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/backend/http_semantics.md
  - ../../../../wiki/engineering/backend/api_design_styles.md
  - ../../../../wiki/engineering/backend/api_contracts_and_evolution.md
external: []
---

# Design an API

**Use this when:** creating or changing an API that another system, team or client will call.

## Rules
- **Pick the style deliberately:** REST for public/web and cache-friendly; gRPC for internal service-to-service; GraphQL only when many clients need many different field sets. Don't mix styles within one surface.
- **Use HTTP correctly:** safe methods (GET/HEAD) never change state; idempotent methods (GET/PUT/DELETE) are safe to retry; the status code carries the outcome — never 200 wrapping an error.
- **Right status codes:** 201+`Location` on create, 400 vs 422 (malformed vs invalid), 401 vs 403 (who are you vs not allowed), 409 conflict, 429+`Retry-After`, 503+`Retry-After`.
- **Write the contract down** (OpenAPI / `.proto` / schema), in source control; a change to it is a reviewable event.
- **Evolve additively:** add optional fields and new endpoints; never remove, rename, retype or tighten what clients use. Break only by running a new version (`/v2`) beside the old.
- **One error shape everywhere** — adopt RFC 9457 problem details, not a per-endpoint error body.
- **One pagination scheme** for every collection (cursor-based preferred under inserts).
- **Clients ignore unknown fields;** document it, so responses stay additive.

## Steps
1. Choose the style; sketch the resources or methods and their shapes.
2. Write the contract (OpenAPI/proto/schema) first; generate validation and clients from it.
3. Implement, honouring methods, status codes and the standard error shape.
4. On any change, classify it additive or breaking; version only for a genuine break.

## Decisions
- If a change can't be additive → new version beside the old, deprecate with a window.
- If browsers must call it directly → not raw gRPC (needs a proxy or a REST/GraphQL edge).
- If unsure → grill the maintainer.
