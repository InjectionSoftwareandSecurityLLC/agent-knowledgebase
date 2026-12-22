---
title: API Contracts and Evolution
summary: How to describe an API precisely, change it without breaking clients, and report errors in a standard machine-readable way.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/design_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# API Contracts and Evolution

> **In short:** The moment another system calls your API, its shape is a contract. Describe it precisely (OpenAPI for REST, the `.proto` for gRPC, the schema for GraphQL) so clients and tools agree on it. Evolve it by adding, never by changing or removing what clients use; when you must break it, run versions side by side. Report errors in one consistent, machine-readable form — RFC 9457 problem details is a ready-made standard.

An API you publish is a promise about request and response shapes. Breaking it breaks code you don't control and can't fix. Two disciplines keep that promise: a written contract, and additive evolution.

## Write the contract down

A described API can be validated, mocked, documented and client-generated automatically:

- **REST:** an OpenAPI document describes every path, method, parameter, body and response. It generates client SDKs, server stubs, docs and request validation, so the description and the running code stay in step.
- **gRPC:** the `.proto` file *is* the contract, compiled into typed code on both sides.
- **GraphQL:** the schema defines every type and field, and the server enforces it.

Whichever, keep the contract in source control and treat a change to it as a reviewable event, because it is a change to a promise.

## Evolve by adding

The rule that keeps clients working is the same as for [serialization formats](../data/serialization_formats.md): **add, don't mutate.**

- **Safe (backward-compatible):** a new optional field in a request; a new field in a response; a new endpoint; a new optional query parameter. Old clients ignore what they don't know.
- **Breaking:** removing or renaming a field; changing a type or its meaning; making an optional field required; changing a status code or an error's shape; tightening validation.
- **Never recycle a name or number.** A removed field's identity is retired, not reused, so an old client never gets a new meaning for an old name.

Responses are usually more fragile than requests, because clients parse them and often reject unknown fields unless written to be lenient. Document that clients should ignore unknown fields, and keep responses additive.

## When you must break it: version

Some changes can't be made additively. Then run the old and new side by side and migrate clients across:

- **Version in the URL** (`/v2/orders`) — visible, easy to route, the common choice.
- **Version in a header** (a media type or a custom header) — cleaner URLs, less obvious.

Keep the old version running until its clients have moved; announce a deprecation window. Versioning is a cost, so prefer additive change and version only for genuine breaks. This is the API-level counterpart of the database's [expand-and-contract](../data/schema_migrations.md).

## Standardise errors and pagination

Two things every client needs, done consistently:

- **Errors:** use one shape everywhere. RFC 9457 defines a *problem detail* "to carry machine-readable details of errors in HTTP response content to avoid the need to define new error response formats for HTTP APIs".[^9457] It's a JSON object with `type`, `title`, `status`, `detail` and `instance` — adopt it rather than inventing a different error body per endpoint. Pair it with the right HTTP status.
- **Pagination:** decide once (cursor-based is robust under inserts; offset-based is simple but shifts when rows are added) and apply it to every collection. Return the page plus a way to get the next one.

## Further reading

- IETF, [RFC 9457 *Problem Details for HTTP APIs*](https://www.rfc-editor.org/rfc/rfc9457.html): a drop-in standard error format.
- The OpenAPI Specification: the description format most REST tooling speaks.

## References

[^9457]: M. Nottingham, E. Wilde, S. Dalal, *Problem Details for HTTP APIs*, RFC 9457, 2023. https://www.rfc-editor.org/rfc/rfc9457.html (accessed 2026-12-11).
