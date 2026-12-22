---
title: Domain Modeling
summary: The core vocabulary of domain-driven design (ubiquitous language, bounded context, entity, value object, aggregate, repository, domain event, anti-corruption layer) and how to model lifecycles as explicit state machines.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
external: []
last_verified: 2026-12-11
---

# Domain Modeling

> **In short:** Domain modeling means building the software's central model from the language and rules of the business it serves. Domain-driven design (DDD), set out by Eric Evans, gives names to the recurring pieces: a shared language, contexts where a model applies, entities and value objects, aggregates that guard consistency, and events that record what happened. A lifecycle with rules is best written as an explicit state machine. Most of this is worth using in small doses; the heavy machinery only pays for itself where the domain is genuinely complicated.

Evans's *Domain-Driven Design Reference* is the author's own short summary of the patterns, and this page's definitions follow it.[^evans] The terms are easy to misuse, so each is defined here before the trade-offs.

## Strategic terms: the big picture

**Ubiquitous language.** Evans argues that a supple design needs a versatile language shared by the whole team, and that within one bounded context the language can fracture in ways that undermine the modeling. A model used only to draw diagrams for the technical members is not contributing to the collaboration at the heart of DDD.[^evans] The working rule: the words in the code (class names, function names, table names) are the words the domain experts use. If the business says "policy lapse" and the code says `deactivateRecord`, the two groups are talking past each other.

**Bounded context.** Evans: explicitly define the context within which a model applies, setting boundaries in terms of team organisation, usage within specific parts of the application, and physical manifestations such as code bases and database schemas.[^evans] Fowler's note adds that a model acts as a ubiquitous language, so a different model is needed when the language changes. "Customer" in billing and "customer" in support may be different things and deserve different models.[^bc] This is the DDD tool for drawing service and module boundaries; see [coupling, cohesion, and boundaries](coupling_cohesion_and_boundaries.md).

**Anti-corruption layer.** A translation layer between your model and someone else's. Evans says that when control or communication is not adequate for a closer relationship, the translation layer takes on a more defensive tone.[^evans] The practical use is wrapping a legacy system or third-party API so its vocabulary doesn't leak into your model; it reappears in [evolving systems](evolving_systems.md).

## Tactical terms: inside one context

**Entity.** An object defined by a thread of identity that runs through time, not by its attributes.[^evans] Two customers with the same name and address are still two customers. Entities have a lifecycle, which is where state machines come in.

**Value object.** When you care only about the attributes and logic of an element of the model, it is a value object.[^evans] It has no identity: two amounts of "12.50 EUR" are interchangeable. Evans warns that attaching identity to objects that do not need it can hurt performance, add analytical work and muddle the model.[^evans] Make value objects immutable and compare them by value.

<!-- check: run -->
```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Money:
    cents: int
    currency: str

    def add(self, other: "Money") -> "Money":
        if other.currency != self.currency:
            raise ValueError(f"cannot add {other.currency} to {self.currency}")
        return Money(self.cents + other.cents, self.currency)


price = Money(1000, "EUR")
total = price.add(Money(250, "EUR"))
print(total)
print(total == Money(1250, "EUR"))  # equal by value, not by identity
try:
    price.cents = 1  # a value object does not change
except AttributeError as e:
    print(type(e).__name__)
```

<!-- check: output -->
```text
Money(cents=1250, currency='EUR')
True
FrozenInstanceError
```

Python's `dataclass` generates an equality method that compares fields, and `frozen=True` makes assigning to a field raise an exception.[^dataclasses] In Go, a small struct passed by value gives the same behaviour.

**Aggregate.** A cluster of entities and value objects with one entity as the root. Outside code may hold references only to the root, the root enforces the aggregate's invariants, and the same boundary governs transactions: consistency rules apply synchronously inside it.[^evans] Fowler's example is an order with its line items, and his rule that transactions should not cross aggregate boundaries.[^aggregate] Keep aggregates small. A large one makes every write contend for the same rows. Reference other aggregates by identity, not by holding the object.

**Repository.** Query access to aggregates, expressed in the ubiquitous language.[^evans] One repository per aggregate root is the usual shape: `orders.Get(id)`, `orders.Save(order)`. Query methods should be named for domain questions (`overdueInvoices`), not for tables.

**Domain event.** Evans defines the pattern as modeling activity in the domain as a series of discrete events, each represented as a domain object, distinct from system events that reflect activity within the software itself.[^evans] They record something that happened that domain experts care about, named in the past tense: `OrderShipped`. They are the natural payload of the outbox in [consistency and sagas](consistency_and_sagas.md).

## Lifecycles as state machines

Evans notes that an entity is responsible for tracking its state and the rules regulating its lifecycle.[^evans] When that lifecycle has rules, such as an order that may be cancelled before shipping but not after, scattered `if status == ...` checks drift apart. An explicit state machine puts the legal moves in one table:

- a finite set of states,
- a set of events or commands,
- a table of which transitions are legal,
- a single function that applies a transition or rejects it.

<!-- check: run -->
```go
package main

import (
	"fmt"
)

type State string

const (
	Placed    State = "placed"
	Paid      State = "paid"
	Shipped   State = "shipped"
	Cancelled State = "cancelled"
)

// allowed lists every legal move; anything not listed is rejected.
var allowed = map[State][]State{
	Placed: {Paid, Cancelled},
	Paid:   {Shipped, Cancelled},
}

type Order struct {
	ID    int
	state State
}

func NewOrder(id int) *Order { return &Order{ID: id, state: Placed} }

func (o *Order) State() State { return o.state }

func (o *Order) MoveTo(next State) error {
	for _, s := range allowed[o.state] {
		if s == next {
			o.state = next
			return nil
		}
	}
	return fmt.Errorf("order %d: cannot go from %s to %s", o.ID, o.state, next)
}

func main() {
	o := NewOrder(7)
	fmt.Println(o.MoveTo(Paid), o.State())
	fmt.Println(o.MoveTo(Shipped), o.State())
	fmt.Println(o.MoveTo(Cancelled), o.State()) // shipped orders cannot be cancelled
}
```

<!-- check: output -->
```text
<nil> paid
<nil> shipped
order 7: cannot go from shipped to cancelled shipped
```

Three habits make this pay off. Keep the state private so only `MoveTo` changes it. Test the table, including the illegal moves. And when a move is persisted, update with a condition on the old state (`UPDATE ... WHERE id = ? AND status = 'paid'`) so two concurrent requests cannot both succeed; see [transactions and isolation](../data/transactions_and_isolation.md). Sagas and workflow engines are state machines too.

## When DDD is too much

The tactical patterns assume a domain with real rules. A form that stores and shows records needs none of it; a repository over a single table is ceremony. The strategic ideas, a shared language and clear context boundaries, are cheap and help almost anywhere. Add the tactical machinery where the rules are complicated and the cost of getting them wrong is high.

## Common mistakes

- **Anemic models.** Entities that are bags of getters and setters, with all the rules in "service" classes, lose the benefit. Put behaviour next to the data it protects.
- **One model for everything.** A single `Customer` shared by every context couples them all.
- **Aggregates that mirror database tables** rather than consistency needs.
- **Using the vocabulary without the practice.** Calling a class an "aggregate" achieves nothing without the root, the invariants and the boundary.

## Further reading

- Eric Evans, [*Domain-Driven Design Reference*](https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf): free, short, and the source for the definitions above.
- Martin Fowler, [*Bounded Context*](https://martinfowler.com/bliki/BoundedContext.html) and [*DDD Aggregate*](https://martinfowler.com/bliki/DDD_Aggregate.html).

## References

[^evans]: Eric Evans, *Domain-Driven Design Reference: Definitions and Pattern Summaries*, Domain Language, Inc., 2015, patterns Ubiquitous Language, Bounded Context, Entities, Value Objects, Aggregates, Repositories, Domain Events and Anticorruption Layer. https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf (accessed 2026-12-11).
[^bc]: Martin Fowler, *Bounded Context*, 2014. https://martinfowler.com/bliki/BoundedContext.html (accessed 2026-12-11).
[^aggregate]: Martin Fowler, *DDD_Aggregate*, 2013. https://martinfowler.com/bliki/DDD_Aggregate.html (accessed 2026-12-11).
[^dataclasses]: Python Software Foundation, *dataclasses: Data Classes*, Python 3.15 documentation. https://docs.python.org/3/library/dataclasses.html (accessed 2026-12-11).
