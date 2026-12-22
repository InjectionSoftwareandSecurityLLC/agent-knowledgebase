---
title: API Design Styles
summary: The main shapes an API can take — REST, RPC and gRPC, GraphQL — and what each is good and bad at, so you can pick deliberately.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/design_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# API Design Styles

> **In short:** Most APIs follow one of three shapes. REST models the domain as resources addressed by URLs and manipulated with HTTP methods — the web's default, cache-friendly, loose. RPC (and gRPC) models the API as typed function calls, fast and strict, best between your own services. GraphQL exposes one endpoint and a query language so clients fetch exactly the fields they need, good for varied front ends and awkward to cache. Pick by who the client is and how varied their needs are.

There is no universally best style; each optimises for different clients and traffic. The mistake is choosing by fashion rather than by the questions below.

## REST

REST treats the API as **resources** — nouns like `/orders/42` — acted on with HTTP methods: GET to read, POST to create, PUT/PATCH to change, DELETE to remove ([HTTP semantics](http_semantics.md)). It leans on the protocol, so caches, proxies and client libraries work without custom code, and it is easy to explore with a browser or `curl`.

It fits public and web APIs, and anything resource-shaped. Its weaknesses: a client often needs several round trips to assemble a screen (fetch an order, then its customer, then its items), and "REST" in practice is a spectrum — most real APIs are JSON-over-HTTP that borrow REST's conventions without its full constraints, which is fine if done consistently.

## RPC and gRPC

RPC frames the API as **calling a function**: `CreateOrder(request) -> response`. gRPC is the common modern form — a schema in a `.proto` file ([Protocol Buffers](../data/serialization_formats.md)) compiled into typed client and server code, carried over HTTP/2 with binary framing. It is compact and fast, supports streaming in both directions, and the shared schema means the compiler catches a mismatch between client and server.

It fits **service-to-service** traffic inside a system you control, and low-latency or high-volume internal calls. Its weaknesses: it is not human-readable on the wire, browsers can't call it directly (they need a proxy like gRPC-Web), and it couples both ends to the schema and toolchain. Use it between your own services, not as a public web API.

## GraphQL

GraphQL exposes **one endpoint** and a query language: the client sends a query naming exactly the fields it wants, across related objects, and gets back that shape in one request. It solves REST's round-trip problem for rich, varied front ends — a mobile screen and a desktop screen fetch different fields from the same graph without new endpoints.

Its costs are real and worth knowing before adopting it: ordinary HTTP caching doesn't apply (every query is a POST to one URL), a naïve resolver causes the N+1 query problem (batch with a dataloader), and an unbounded query is a denial-of-service risk, so you must limit query depth and cost. It fits when many different clients need many different slices of a connected data graph; it is overkill for a small, stable API.

## Choosing

| Question | Leans toward |
|---|---|
| Public API, or browsers and caches involved? | REST |
| Between your own services, latency/throughput critical? | gRPC |
| Many clients needing different field sets of connected data? | GraphQL |
| Small, stable, resource-shaped domain? | REST |
| Need bidirectional streaming between services? | gRPC |

You can mix: gRPC between services behind a REST or GraphQL edge for the public. Whatever the style, the API is a contract the moment someone else depends on it — version and evolve it carefully ([API contracts](api_contracts_and_evolution.md)).

## A note on "REST maturity"

Debate continues over how much of REST's original constraints (notably hypermedia — links in responses telling clients what they can do next) a JSON API needs. Most production APIs omit full hypermedia and are still perfectly serviceable; purists argue that without it you have RPC-over-HTTP, not REST. The practical stance: be *consistent* with whatever conventions you adopt, and document them, rather than chase a label.

## Further reading

- IETF, [RFC 9110 *HTTP Semantics*](https://www.rfc-editor.org/rfc/rfc9110.html): the base REST builds on.
- [gRPC Core concepts](https://grpc.io/docs/what-is-grpc/core-concepts/) and [GraphQL Best Practices](https://graphql.org/learn/best-practices/): each style from its own source.

## References

Descriptions verified against the gRPC and GraphQL project documentation and RFC 9110 (accessed 2026-12-11); the style trade-offs are engineering judgement drawn from those sources.
