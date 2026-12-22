---
title: Architectural Styles
summary: Layered, hexagonal, modular monolith, microservices, serverless and event-driven designs, what each one buys and costs, and how to choose without following fashion.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
  - ../../../skills/engineering/architecture/split_or_merge_services/SKILL.md
external: []
last_verified: 2026-12-11
---

# Architectural Styles

> **In short:** A style is a repeatable answer to *how is this system divided, and how do the parts talk?* Layering and hexagonal designs organise code inside one deployable unit. Microservices and serverless change how the units are deployed and operated. Event-driven describes how parts communicate, and the word covers several different things. The styles combine, and the cost of any of them is paid in operations and in the difficulty of changing your mind.

Styles are not exclusive. A modular monolith is usually layered or hexagonal inside, a microservice is usually layered inside, and a serverless function may be triggered by events. Choose along two separate questions: how is the *code* organised, and how is it *deployed and connected*.

## Layered

The most common arrangement splits a program into presentation, domain logic and data access. Fowler values it mainly because it narrows the scope of attention: while working on domain logic you can mostly ignore the UI and treat data access as a set of abstract functions.[^layering] Dependencies run from top to bottom, and the layers are logical, not physical tiers: all three can run on one laptop.[^layering]

The usual trap is a domain layer that cannot be used or tested without the database below it, because every domain object knows how to load itself. The hexagonal style fixes exactly that.

## Hexagonal (ports and adapters)

Alistair Cockburn's stated intent is to let an application be driven equally by users, programs, automated tests or batch scripts, and to be developed and tested in isolation from its run-time devices and databases.[^hex] The application sits in the middle and talks through *ports* to things outside; an *adapter* converts between a port and a particular technology.[^hex] Fowler notes that arranging the domain so it does not depend on its data sources, by introducing a mapper, is often called a hexagonal architecture.[^layering]

In Go the port is an interface owned by the domain, and an adapter is any type that satisfies it.

<!-- check: run -->
```go
package main

import "fmt"

// Domain: knows nothing about storage or transport.
type Invoice struct {
	ID    string
	Cents int
}

// Port: owned by the domain, describes what it needs.
type InvoiceStore interface {
	Save(Invoice) error
}

type Billing struct{ store InvoiceStore }

func (b Billing) Issue(id string, cents int) error {
	if cents <= 0 {
		return fmt.Errorf("invoice %s: amount must be positive", id)
	}
	return b.store.Save(Invoice{ID: id, Cents: cents})
}

// Adapter: one implementation of the port. A SQL adapter would sit beside it;
// tests use this one.
type memoryStore struct{ rows map[string]Invoice }

func (m *memoryStore) Save(i Invoice) error { m.rows[i.ID] = i; return nil }

func main() {
	store := &memoryStore{rows: map[string]Invoice{}}
	billing := Billing{store: store}
	fmt.Println(billing.Issue("A-1", 1200))
	fmt.Println(billing.Issue("A-2", 0))
	fmt.Println(len(store.rows), "invoice saved")
}
```

<!-- check: output -->
```text
<nil>
invoice A-2: amount must be positive
1 invoice saved
```

The port has one method because the domain needs one thing. Resist copying a whole database API into it.

## Modular monolith

One deployable unit, with strong internal boundaries between modules. Shopify, describing its own Rails codebase, traced its problems to a lack of boundaries between distinct functionality, weighed microservices, and chose to go from monolith to modular monolith.[^shopify-2019] Boundaries are only real if enforced, and Shopify reports using a static analysis tool and public entry points per component to do so.[^shopify-2020] See [coupling, cohesion, and boundaries](coupling_cohesion_and_boundaries.md).

The attraction is that calls stay in-process, transactions stay local, and a wrongly drawn boundary is cheap to redraw.

## Microservices

Lewis and Fowler describe the style as developing one application as a suite of small services, each in its own process and communicating through lightweight mechanisms, often an HTTP resource API.[^ms-article] They list characteristics such as organisation around business capabilities, automated deployment, decentralised data management and design for failure.[^ms-article]

What you take on in exchange: Fowler's *microservice premium* is the cost of managing a suite of services, including automated deployment, monitoring, dealing with failure and eventual consistency.[^premium] The distributed-systems problems in [distributed systems](distributed_systems.md), [consistency and sagas](consistency_and_sagas.md) and [resilience patterns](resilience_patterns.md) are the price list.

## Serverless

Mike Roberts, writing on Fowler's site, describes two ideas: third-party backend services consumed by the application (Backend as a Service), and custom code run in managed, ephemeral containers on a Functions-as-a-Service platform.[^serverless] The functions are stateless and event-triggered, and may last for only one invocation.[^serverless] The same survey lists limits on in-server state, execution duration and startup latency among the drawbacks.[^serverless] Exact limits are platform-specific and change, so read the provider's current documentation before depending on one.

## Event-driven

"Event-driven" covers different designs. A Thoughtworks workshop separated four: *event notification* (a system announces a change and does not care about the response), *event-carried state transfer* (the event carries enough data that consumers need not call back), *event sourcing* (state is recorded as a series of events and can be rebuilt from them), and *CQRS* (separate models for reading and writing).[^event-driven] Each has different costs; adopting one does not imply the others.

The warning in that note is worth repeating: it is easy to build nicely decoupled systems with event notification while losing sight of the larger flow, and an event that is really a command in disguise is a smell.[^event-driven]

## Choosing

| Pressure | Leans toward |
|---|---|
| One small team, product still being discovered | One deployable unit, layered or hexagonal inside |
| Many teams colliding in one code base, with clear domain seams | Modular monolith first; services where a seam must deploy or scale alone |
| Spiky, event-shaped workload with little steady state | Serverless is worth evaluating |
| Several consumers react to one fact, and producer need not know them | Event notification or event-carried state transfer |

Fowler's guideline is not to consider microservices unless the system is too complex to manage as a monolith, and to keep good modularity inside the monolith meanwhile.[^premium] He also reports that almost all the successful microservice stories he had heard began as a monolith that grew too big, while systems built as microservices from scratch often ended in serious trouble.[^monolith-first]

## Perspectives

**Monolith by default.** Fowler's *Monolith First* and *Microservice Premium* pieces argue that boundaries are hard to get right at the start and that the premium is only worth paying for complex systems.[^monolith-first][^premium] David Heinemeier Hansson takes a stronger line for small teams: services suit organisations of thousands of developers, and extracting a collaboration between objects into a collaboration between systems accepts "a world of hurt".[^dhh]

**Services for the frustrations of a large monolith.** Lewis and Fowler describe a monolith's drawbacks as change cycles tied together (a small change means rebuilding and redeploying everything), a modular structure that is hard to keep, and scaling that applies to the whole application rather than the part that needs it.[^ms-article] Services answer those with independent deployment and scaling and a firm module boundary.[^ms-article] They also say that many teams have found the style superior to a monolith while others found it a productivity-sapping burden, and that the choice must be made for a specific context.[^ms-article]

The positions differ mainly on *when* and *for whom*, and the sources above agree that team size and system complexity should decide, not fashion.

## Further reading

- Martin Fowler, [*Microservice Premium*](https://martinfowler.com/bliki/MicroservicePremium.html): short and balanced.
- Alistair Cockburn, [*Hexagonal architecture*](https://alistair.cockburn.us/hexagonal-architecture/): the original article.

## References

[^layering]: Martin Fowler, *Presentation Domain Data Layering*, 2015. https://martinfowler.com/bliki/PresentationDomainDataLayering.html (accessed 2026-12-11).
[^hex]: Alistair Cockburn, *Hexagonal architecture* (original 2005 article), sections Intent and The Pattern. https://alistair.cockburn.us/hexagonal-architecture/ (accessed 2026-12-11).
[^shopify-2019]: Kirsten Westeinde, *Deconstructing the Monolith: Designing Software that Maximizes Developer Productivity*, Shopify Engineering, 2019. https://shopify.engineering/deconstructing-monolith-designing-software-maximizes-developer-productivity (accessed 2026-12-11).
[^shopify-2020]: Philip Müller, *Under Deconstruction: The State of Shopify's Monolith*, Shopify Engineering, 2020. https://shopify.engineering/shopify-monolith (accessed 2026-12-11).
[^ms-article]: James Lewis and Martin Fowler, *Microservices*, 2014. https://martinfowler.com/articles/microservices.html (accessed 2026-12-11).
[^premium]: Martin Fowler, *Microservice Premium*, 2015. https://martinfowler.com/bliki/MicroservicePremium.html (accessed 2026-12-11).
[^monolith-first]: Martin Fowler, *Monolith First*, 2015. https://martinfowler.com/bliki/MonolithFirst.html (accessed 2026-12-11).
[^serverless]: Mike Roberts, *Serverless Architectures*, martinfowler.com, 2016. https://martinfowler.com/articles/serverless.html (accessed 2026-12-11).
[^event-driven]: Martin Fowler, *What do you mean by "Event-Driven"?*, 2017. https://martinfowler.com/articles/201701-event-driven.html (accessed 2026-12-11).
[^dhh]: David Heinemeier Hansson, *The Majestic Monolith*, Signal v. Noise, 2016. https://signalvnoise.com/svn3/the-majestic-monolith/ (accessed 2026-12-11).
