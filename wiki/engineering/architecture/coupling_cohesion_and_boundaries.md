---
title: Coupling, Cohesion, and Boundaries
summary: What coupling and cohesion mean, why they are about concepts and not only code, how to draw a boundary and keep it from eroding, and what a boundary costs when it becomes a network call.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
  - ../../../skills/engineering/architecture/split_or_merge_services/SKILL.md
external: []
last_verified: 2026-12-11
---

# Coupling, Cohesion, and Boundaries

> **In short:** Coupling is how much one part must know about, or change with, another. Cohesion is how well the things inside one part belong together. Good boundaries put the things that change together on one side and make the other side reach them only through a small, deliberate surface. A boundary that nothing enforces is a hope, and a boundary turned into a network call has a price.

Almost every architecture question is a boundary question: where does one module end, what may cross, who owns the data. The words *coupling* and *cohesion* are the usual tools for judging the answer.

## Two ideas, one trade

**Coupling** is the degree to which a change in one part forces a change in another. **Cohesion** is the degree to which the contents of a part serve one purpose. The two pull in step: pieces that belong together should sit together (high cohesion), and the lines between parts should be few and narrow (low coupling).

Eric Evans points out that these ideas are easy to flatten into mechanical metrics, such as counting associations. His point is that what is being divided is concepts as well as code. A person can hold only so many things in mind at once, which is why low coupling helps, and a jumble of unrelated ideas is as hard to follow as an undifferentiated soup, which is why high cohesion helps.[^evans-modules] So the test for a module is partly literal: can you say in a sentence what it is for, and does everything in it fit that sentence?

## What coupling looks like in practice

Coupling is not only a function call. The forms that cause the most pain are often invisible in the call graph:

| Kind | Example | Why it hurts |
|---|---|---|
| Shared data | Two services read and write the same table | Neither can change the schema alone |
| Shared model | One `Customer` type used by billing, support and marketing | Every team's change request lands on one definition |
| Temporal | Service A cannot work unless B answers right now | A's availability is capped by B's |
| Implicit flow | A business process spread across event handlers with no single place that shows it | Nobody can see or safely change the whole |

Temporal coupling is the one distribution adds. Fowler and Lewis note that a transaction spanning several services imposes "significant temporal coupling", and that microservice designs therefore favour coordination without distributed transactions, accepting eventual consistency and compensating operations.[^ms-article] Events reduce temporal coupling but can hide the overall flow, because the flow is then "not explicit in any program text".[^event-driven]

Shared data is the form to look for first. Fowler and Lewis contrast the common enterprise habit of one database across many applications with the microservice preference that each service manage its own database.[^ms-article] The same principle works inside a monolith: if every module queries every table, the modules are coupled through the schema whatever the folder layout says.

## Drawing a boundary

Boundaries that follow the problem domain last longer than boundaries that follow technology. Domain-driven design gives this a name, the *bounded context*: an explicit statement of where a particular model applies, set in terms of team organisation, parts of the application, and physical things such as code bases and database schemas.[^evans-bc] Fowler adds that the dominant force drawing the line is usually human: a model acts as a shared language, so a different model is needed when the language changes.[^bc]

Inside a boundary, the same thinking applies at a smaller scale. Evans groups entities and value objects into an *aggregate*, lets outside code hold references only to its root, and uses the same boundary for transactions: consistency rules apply synchronously inside it.[^evans-aggregate] Fowler puts the corollary bluntly: transactions should not cross aggregate boundaries.[^aggregate] The aggregate is thus both a cohesion unit and the largest thing that changes atomically (see [domain modeling](domain_modeling.md)).

A practical sequence:

1. List what changes together. Look at the last several features and note which parts each one touched.
2. Draw the line so that most changes stay on one side.
3. Decide what crosses the line: a small interface, a published event, a shared identifier, never a shared table.
4. Write down who owns the data on each side.

If the same pair of parts keeps changing together across the line, that is evidence the line is in the wrong place.

## Keeping the boundary real

A boundary only the diagram knows about erodes. Some languages enforce it. In Go, code in a directory named `internal` cannot be imported by other projects, which leaves the package's author free to refactor its API without breaking outsiders.[^go-layout] Other ecosystems use tooling: Shopify describes writing an analyser, Packwerk, that reports static references across component boundaries, because the call-graph logging they tried first produced results that were often not useful.[^shopify-2020] The lesson that generalises is that boundary rules need a check that fails a build, not a wiki page.

Layering is the simplest boundary. Fowler describes the usual split into presentation, domain logic and data access, valuable first of all because it narrows the scope of attention while working on one layer; substitutability and testability are bonuses.[^layering] He also notes that when the domain is made independent of its data sources through a mapper, the result is often called a hexagonal architecture.[^layering] See [architectural styles](architectural_styles.md).

## The price of a network boundary

A boundary inside one process is cheap to move. A boundary between services adds failure modes, versioned contracts and independent deployments. Fowler's observation is that refactoring functionality between services is much harder than inside a monolith, and that even experienced architects find it hard to get the boundaries right at the start.[^monolith-first] The practical consequence is to find the boundaries first in-process and promote one to a service only when there is a reason that a module boundary cannot meet. [Split or merge services](../../../skills/engineering/architecture/split_or_merge_services/SKILL.md) turns that into steps.

## Boundaries follow people too

Conway observed that organisations produce designs that copy their own communication structure.[^conway] So a module boundary that cuts across a team boundary tends to be violated, because the people on each side must talk constantly. See [evolving systems](evolving_systems.md).

## Common traps

- **Splitting by technical layer across teams.** One team per layer means every feature crosses every team.
- **A shared "common" or "utils" module** that every other module depends on. It becomes the place coupling accumulates.
- **Reaching through an object** to its internals (`order.customer.address.city`) couples the caller to the whole chain.
- **Premature interfaces.** An abstraction with one implementation and no second consumer adds indirection without reducing coupling. Go's review guidance says not to define interfaces before they are used, because without a realistic usage it is hard to see whether the interface is necessary at all.[^go-review]

## Further reading

- Eric Evans, [*Domain-Driven Design Reference*](https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf): short definitions of modules, bounded contexts and aggregates, from the author.
- Martin Fowler, [*Bounded Context*](https://martinfowler.com/bliki/BoundedContext.html).

## References

[^evans-modules]: Eric Evans, *Domain-Driven Design Reference: Definitions and Pattern Summaries*, Domain Language, Inc., 2015, pattern "Modules". https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf (accessed 2026-12-11).
[^evans-bc]: Eric Evans, *Domain-Driven Design Reference*, 2015, pattern "Bounded Context". https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf (accessed 2026-12-11).
[^evans-aggregate]: Eric Evans, *Domain-Driven Design Reference*, 2015, pattern "Aggregates". https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf (accessed 2026-12-11).
[^bc]: Martin Fowler, *Bounded Context*, 2014. https://martinfowler.com/bliki/BoundedContext.html (accessed 2026-12-11).
[^aggregate]: Martin Fowler, *DDD_Aggregate*, 2013. https://martinfowler.com/bliki/DDD_Aggregate.html (accessed 2026-12-11).
[^ms-article]: James Lewis and Martin Fowler, *Microservices*, 2014, sections on decentralised data management. https://martinfowler.com/articles/microservices.html (accessed 2026-12-11).
[^event-driven]: Martin Fowler, *What do you mean by "Event-Driven"?*, 2017, section Event Notification. https://martinfowler.com/articles/201701-event-driven.html (accessed 2026-12-11).
[^go-layout]: The Go Authors, *Organizing a Go module*. https://go.dev/doc/modules/layout (accessed 2026-12-11).
[^shopify-2020]: Philip Müller, *Under Deconstruction: The State of Shopify's Monolith*, Shopify Engineering, 2020. https://shopify.engineering/shopify-monolith (accessed 2026-12-11).
[^layering]: Martin Fowler, *Presentation Domain Data Layering*, 2015. https://martinfowler.com/bliki/PresentationDomainDataLayering.html (accessed 2026-12-11).
[^monolith-first]: Martin Fowler, *Monolith First*, 2015. https://martinfowler.com/bliki/MonolithFirst.html (accessed 2026-12-11).
[^conway]: Melvin E. Conway, *How Do Committees Invent?*, Datamation, April 1968 (author's reprint, with a note added 42 years later). https://www.melconway.com/Home/Committees_Paper.html (accessed 2026-12-11).
[^go-review]: The Go Authors, *Go Wiki: Go Code Review Comments*, section Interfaces. https://go.dev/wiki/CodeReviewComments (accessed 2026-12-11).
