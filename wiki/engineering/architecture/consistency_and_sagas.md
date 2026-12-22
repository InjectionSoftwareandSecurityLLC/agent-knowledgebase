---
title: Consistency, Sagas, and the Outbox
summary: How to keep data correct across services without a distributed transaction, using sagas with compensation, the transactional outbox, and idempotent consumers.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
  - ../../../skills/engineering/architecture/split_or_merge_services/SKILL.md
external: []
last_verified: 2026-12-11
---

# Consistency, Sagas, and the Outbox

> **In short:** A database transaction makes several changes atomic, but only inside one database. When a business operation spans services, three patterns carry the load. A *saga* splits it into local transactions with a compensating action for each step. A *transactional outbox* makes *update my data and tell others* atomic. An *idempotent consumer* makes the inevitable duplicate message harmless. Together they give eventual consistency, not isolation, and the design has to accept that.

Inside one database, a transaction gives atomicity and isolation for free (see [transactions and isolation](../data/transactions_and_isolation.md)). The moment an operation touches two services, each with its own store, that guarantee is gone. A distributed transaction (two-phase commit) is rarely available or wanted: Richardson notes that the database or broker may not support it and that coupling a service to both is often undesirable.[^outbox] Lewis and Fowler describe the usual result: microservice architectures emphasise transactionless coordination, with explicit recognition that consistency may only be eventual and problems are dealt with by compensating operations.[^ms-article]

Before reaching for these patterns, ask whether the data really needs to be in two places. The simplest fix for a cross-service consistency problem is often a different boundary: if two things must change atomically, they may belong in one service, or one aggregate (see [coupling, cohesion, and boundaries](coupling_cohesion_and_boundaries.md)).

## Sagas

The idea is from database research. Garcia-Molina and Salem proposed the saga in 1987 for long-lived transactions that hold resources too long: a saga is a long transaction that can be written as a sequence of transactions interleaved with other transactions, and the system guarantees that either all of them complete or compensating transactions are run to amend a partial execution.[^sagas]

Two properties from the paper are easy to miss:

- **Compensation is semantic, not a rollback.** A compensating transaction undoes the effects of a step "from a semantic point of view" and does not necessarily return the database to the state it had before. Cancelling a seat reservation subtracts one from the count, rather than restoring an old number, because other transactions may have changed it in between.[^sagas]
- **A saga is not isolated.** The paper notes it is executed as a non-atomic unit, and that other transactions may see the effects of a partial saga.[^sagas]

Richardson's description of the pattern for microservices uses the same shape: a reliably coordinated sequence of local transactions, with compensating transactions undoing completed steps if one fails on a business rule.[^saga] He names two ways to coordinate:

| Style | How it works | Trade-off |
|---|---|---|
| Choreography | Each local transaction publishes an event that triggers the next service | No central component; the overall flow is hard to see |
| Orchestration | An orchestrator tells each participant what to do next | The flow is in one place; the orchestrator is another thing to build and run |

The same source lists the drawbacks plainly: no automatic rollback, so compensations must be designed explicitly, and a lack of isolation, so concurrent sagas can produce anomalies that need countermeasures.[^saga] Practical consequences:

- Order steps so the hardest-to-undo step comes last, and do cheap reversible ones first.
- Write each step and each compensation to be idempotent, since both will be retried.
- Record saga state durably so a crashed coordinator can resume or compensate; the paper itself says that completing a saga after a crash needs either the missing transactions or the compensations to run.[^sagas]
- Expose the in-between state honestly, such as an order that is "pending" rather than "placed", instead of pretending the operation is atomic.
- If a step has no sensible compensation (an email sent, a card charged and settled), do it last or model the undo as a new business action such as a refund.

A saga is a state machine. The [domain modeling](domain_modeling.md) page shows how to make its legal moves explicit.

## The transactional outbox

The classic bug: a service updates its database and then publishes an event. If it crashes between the two, the event is lost; if it publishes first and the transaction rolls back, the event describes something that never happened. Richardson states the problem as how to atomically update the database and send messages to a broker.[^outbox]

The outbox pattern solves it by writing the message into the same database, in the same transaction, as the business change. A separate relay process then reads unsent rows and publishes them to the broker.[^outbox] Messages are sent if and only if the transaction commits, in the order the application wrote them.[^outbox] The cost: the relay can publish a message more than once (for example, if it crashes after publishing but before recording that it did), so consumers must be idempotent.[^outbox]

## The idempotent consumer

Because delivery is at-least-once, the consumer must handle the same message twice. Richardson's solution is to record the IDs of processed messages in the database; a duplicate is detected by finding its ID already recorded.[^idempotent] Doing the dedup record and the business effect in one transaction is what makes it safe: if either fails, both roll back and a retry is clean.[^idempotent]

The following program shows all three pieces with SQLite: an order and its outbox row commit together, a relay publishes, the broker delivers the message twice, and the consumer applies it once.

<!-- check: run -->
```python
import json
import sqlite3

db = sqlite3.connect(":memory:")
db.executescript("""
CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT NOT NULL);
CREATE TABLE outbox (seq INTEGER PRIMARY KEY AUTOINCREMENT,
                     body TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0);
CREATE TABLE processed (message_id INTEGER PRIMARY KEY);   -- consumer side
CREATE TABLE stock (item TEXT PRIMARY KEY, qty INTEGER NOT NULL);
INSERT INTO stock VALUES ('widget', 10);
""")


def place_order(order_id):
    """Business row and outgoing message commit together, or not at all."""
    with db:
        db.execute("INSERT INTO orders VALUES (?, 'placed')", (order_id,))
        body = json.dumps({"type": "OrderPlaced", "order": order_id, "item": "widget"})
        db.execute("INSERT INTO outbox (body) VALUES (?)", (body,))


def relay(broker):
    """Publish unsent rows. A crash between publish and UPDATE means a repeat."""
    for seq, body in db.execute("SELECT seq, body FROM outbox WHERE sent = 0 ORDER BY seq").fetchall():
        broker.append((seq, body))                       # publish
        db.execute("UPDATE outbox SET sent = 1 WHERE seq = ?", (seq,))
        db.commit()


def consume(message_id, body):
    """Idempotent: the dedup record and the effect share one transaction."""
    with db:
        seen = db.execute("SELECT 1 FROM processed WHERE message_id = ?", (message_id,)).fetchone()
        if seen:
            print(f"message {message_id}: duplicate, ignored")
            return
        db.execute("INSERT INTO processed VALUES (?)", (message_id,))
        db.execute("UPDATE stock SET qty = qty - 1 WHERE item = ?", (json.loads(body)["item"],))
        print(f"message {message_id}: stock reduced")


place_order(1)
broker = []
relay(broker)
broker.append(broker[0])        # the broker delivers the same message twice
for message_id, body in broker:
    consume(message_id, body)
print("stock:", db.execute("SELECT qty FROM stock").fetchone()[0])
```

<!-- check: output -->
```text
message 1: stock reduced
message 1: duplicate, ignored
stock: 9
```

In production the relay is a separate process, and the consumer's `processed` table is keyed by subscriber and message ID. The queue mechanics themselves are covered in [background jobs and queues](../backend/background_jobs_and_queues.md), and the retry rules in [retries, idempotency and timeouts](../backend/retries_idempotency_and_timeouts.md).

## Traps

- **Publishing inside the transaction.** Sending to the broker before commit means a rollback leaves a phantom event.
- **Dedup check outside the transaction.** Check-then-act across two steps lets two copies of one message both pass the check. The processed-ID insert and the effect must share a transaction, with the ID as a primary key so a second insert fails.
- **Treating "eventual" as "someday".** Decide how long the in-between state may last and alert when it exceeds that.
- **Compensations that can fail.** Retry them until they succeed and alert a person if they cannot.
- **Reading your own write.** After a saga step, a screen that reads another service's copy may show stale data.

## Further reading

- Hector Garcia-Molina and Kenneth Salem, [*Sagas*](https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf), SIGMOD 1987: short and readable; the original definition.
- Chris Richardson, [*Pattern: Transactional outbox*](https://microservices.io/patterns/data/transactional-outbox.html).

## References

[^outbox]: Chris Richardson, *Pattern: Transactional outbox*, Microservice Architecture Patterns, microservices.io. https://microservices.io/patterns/data/transactional-outbox.html (accessed 2026-12-11).
[^ms-article]: James Lewis and Martin Fowler, *Microservices*, 2014, section Decentralized Data Management. https://martinfowler.com/articles/microservices.html (accessed 2026-12-11).
[^sagas]: Hector Garcia-Molina and Kenneth Salem, *Sagas*, ACM SIGMOD, 1987. https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf (accessed 2026-12-11).
[^saga]: Chris Richardson, *Pattern: Saga*, Microservice Architecture Patterns, microservices.io. https://microservices.io/patterns/data/saga.html (accessed 2026-12-11).
[^idempotent]: Chris Richardson, *Pattern: Idempotent Consumer*, Microservice Architecture Patterns, microservices.io. https://microservices.io/patterns/communication-style/idempotent-consumer.html (accessed 2026-12-11).
