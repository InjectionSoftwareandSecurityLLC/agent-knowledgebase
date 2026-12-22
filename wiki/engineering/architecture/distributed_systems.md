---
title: Distributed Systems
summary: Why partial failure and unreliable clocks define distributed design, what the CAP theorem and PACELC actually say, and what consensus protocols do and when to use one instead of writing one.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
external: []
last_verified: 2026-12-11
---

# Distributed Systems

> **In short:** Once state or work is spread over machines connected by a network, parts fail independently, messages are late or lost, and no two clocks agree exactly. CAP says that during a network partition a replicated service cannot be both strongly consistent and fully available. PACELC adds that even without a partition there is a trade between latency and consistency. Consensus protocols such as Raft let a group of machines agree despite failures, and are something to use from a library or store rather than write.

Everything in this domain follows from three facts: a remote call can fail in ways a local call cannot, you cannot tell a dead peer from a slow one, and "now" differs from machine to machine.

## Partial failure

In one process, a failure usually takes down everything at once. Across machines, one node can be down, slow or unreachable while the rest carry on, and the caller sees only silence. A request that gets no answer may or may not have been processed. That ambiguity is why [retries, idempotency and timeouts](../backend/retries_idempotency_and_timeouts.md) exist, and why every design in [consistency and sagas](consistency_and_sagas.md) and [resilience patterns](resilience_patterns.md) assumes duplicates and gaps.

Brewer gives a useful working definition: pragmatically, "a partition is a time bound on communication", and failing to reach consistency within the bound is a partition for that operation, which forces a choice between consistency and availability.[^brewer] That turns an abstract fault into a design question you can answer: what does this operation do when the other side has not replied in *n* seconds?

## Time and clocks

Clocks differ and can move backwards. Operating systems provide a wall clock, which is subject to changes for clock synchronisation, and a monotonic clock, which is not; the rule of thumb is that the wall clock is for telling time and the monotonic clock is for measuring it.[^gotime] So:

- Measure durations and timeouts with the monotonic clock.
- Do not use wall-clock timestamps from two machines to decide which event came first.
- Do not build correctness on the assumption that two clocks agree.

Lamport's 1978 paper shows what to do instead. In a distributed system it is sometimes impossible to say which of two events occurred first, so "happened before" is only a partial order; the paper then gives an algorithm that uses logical clocks to extend it to a consistent total order.[^lamport] The idea is small: every process counts its events, every message carries the sender's count, and a receiver jumps past it.

<!-- check: run -->
```python
class Process:
    def __init__(self, name):
        self.name = name
        self.clock = 0

    def event(self, what):
        self.clock += 1
        print(f"{self.name}@{self.clock}: {what}")

    def send(self, what):
        self.event(f"send {what}")
        return self.clock

    def receive(self, stamp, what):
        self.clock = max(self.clock, stamp) + 1
        print(f"{self.name}@{self.clock}: receive {what}")


a, b = Process("A"), Process("B")
a.event("local work")
a.event("more local work")
stamp = a.send("order")
b.event("unrelated work")
b.receive(stamp, "order")
assert b.clock > stamp  # the receive is ordered after the send
```

<!-- check: output -->
```text
A@1: local work
A@2: more local work
A@3: send order
B@1: unrelated work
B@4: receive order
```

The numbers say nothing about real time. They only guarantee that a cause is stamped lower than its effect. Version vectors and hybrid logical clocks are refinements; this page does not cover them.

## CAP, stated carefully

Brewer introduced the trade-off in 2000; Gilbert and Lynch later gave the formal result, which they state as: in a network subject to communication failures, it is impossible for any web service to implement an atomic read/write shared memory that guarantees a response to every request.[^gl] Three terms matter:

- **Consistency** here means atomic (linearizable) behaviour: each operation appears to take effect at a single instant, as if one machine served everything.[^gl]
- **Availability** is a liveness property: eventually, every request receives a response.[^gl]
- **Partition tolerance** is not a feature you choose. It describes the network: communication is unreliable and servers may be split into groups that cannot reach each other.[^gl]

So "pick two of three" is misleading, and Brewer says so himself: the "2 of 3" formulation was always misleading because it oversimplified the tensions, and CAP prohibits only a tiny part of the design space, namely perfect availability and consistency in the presence of partitions.[^brewer] When no partition exists you can have both. Designers should plan what happens during a partition and how to recover afterwards.[^brewer]

Kleppmann's critique surveys inconsistencies and ambiguities in CAP's definitions and problems in its formalisation, and argues that these cast doubt on its utility for reasoning about systems.[^kleppmann] Treat labels such as "CP" and "AP" as a rough hint and read what a given system promises for each operation.

## PACELC

Abadi points out that CAP only speaks about failures, yet a system spends nearly all its time not partitioned. His reformulation reads: if there is a partition (P), how does the system trade off availability and consistency (A and C); else (E), when running normally, how does it trade off latency (L) and consistency (C)?[^abadi] The reason is replication itself: a system that must stay available has to keep copies, and keeping copies in step costs latency or risks reading stale data.[^abadi] This is the trade you meet daily, such as reading from a replica that may lag; see [replication and partitioning](../data/replication_and_partitioning.md).

## Consensus

Consensus is getting a set of processes to agree on one value even though some fail. Fischer, Lynch and Paterson showed that in a fully asynchronous system no consensus protocol is guaranteed to terminate if even one process may fail.[^flp] Real protocols work around this with timeouts and, for example, randomised timers, so they stay safe always and make progress when the network behaves.

Two names to know:

- **Paxos**, Lamport's algorithm for a fault-tolerant distributed system, which his own "Paxos Made Simple" paper presents in plain English as a simple algorithm.[^paxos]
- **Raft**, designed to be easier to understand, which produces a result equivalent to multi-Paxos and is as efficient.[^raft] It elects a leader and replicates a log from it. Its cluster stays available while a majority of servers can talk to each other, so a typical five-server cluster tolerates two failures.[^raft]

The practical rules follow from the majority requirement. Use an odd number of nodes, expect writes to stop on the minority side of a partition, and expect latency to include a round trip to a majority. Use consensus for the small amount of state that truly needs it, such as leader election, locks and configuration, in a store built for it, and keep bulk data elsewhere. Writing your own is a research project.

## Traps

- **Treating a timeout as failure.** The operation may still complete. Make it idempotent or ask for its status.
- **"Exactly once" as a feature.** Networks give at-most-once or at-least-once delivery; effectively once is built from at-least-once plus idempotent handling (see [consistency and sagas](consistency_and_sagas.md)).
- **Ignoring tail latency.** A request that waits on many servers meets the slow ones; see [scaling](scaling.md).

## Further reading

- Leslie Lamport, [*Time, Clocks, and the Ordering of Events in a Distributed System*](https://lamport.azurewebsites.net/pubs/time-clocks.pdf): short and still the clearest start.
- Eric Brewer, [*CAP Twelve Years Later*](https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/).
- Diego Ongaro and John Ousterhout, [*In Search of an Understandable Consensus Algorithm*](https://raft.github.io/raft.pdf).

## References

[^brewer]: Eric Brewer, *CAP Twelve Years Later: How the "Rules" Have Changed*, Computer magazine (IEEE), 2012; copy published by InfoQ. https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/ (accessed 2026-12-11).
[^gotime]: The Go Authors, *Package time*, section Monotonic Clocks. https://pkg.go.dev/time (accessed 2026-12-11).
[^lamport]: Leslie Lamport, *Time, Clocks, and the Ordering of Events in a Distributed System*, Communications of the ACM, 1978. https://lamport.azurewebsites.net/pubs/time-clocks.pdf (accessed 2026-12-11).
[^gl]: Seth Gilbert and Nancy Lynch, *Perspectives on the CAP Theorem*, IEEE Computer, 2012. https://groups.csail.mit.edu/tds/papers/Gilbert/Brewer2.pdf (accessed 2026-12-11).
[^kleppmann]: Martin Kleppmann, *A Critique of the CAP Theorem*, arXiv:1509.05393, 2015. https://arxiv.org/abs/1509.05393 (accessed 2026-12-11).
[^abadi]: Daniel J. Abadi, *Consistency Tradeoffs in Modern Distributed Database System Design*, IEEE Computer, February 2012. https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf (accessed 2026-12-11).
[^flp]: Michael J. Fischer, Nancy A. Lynch and Michael S. Paterson, *Impossibility of Distributed Consensus with One Faulty Process*, Journal of the ACM, 1985. https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf (accessed 2026-12-11).
[^paxos]: Leslie Lamport, *Paxos Made Simple*, 2001. https://lamport.azurewebsites.net/pubs/paxos-simple.pdf (accessed 2026-12-11).
[^raft]: Diego Ongaro and John Ousterhout, *In Search of an Understandable Consensus Algorithm (Extended Version)*, abstract and introduction. https://raft.github.io/raft.pdf (accessed 2026-12-11).
