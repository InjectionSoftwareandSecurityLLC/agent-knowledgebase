---
title: Evolving Systems
summary: "How to change a running system without a rewrite: the strangler fig and branch-by-abstraction patterns for incremental replacement, and Conway's law for why team structure keeps showing up in the architecture."
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/modernize_legacy_system/SKILL.md
external: []
last_verified: 2026-12-11
---

# Evolving Systems

> **In short:** Big-bang rewrites fail because the old system keeps changing while you rebuild, and you flip everything at once with no way back. Replace incrementally instead: the **strangler fig** grows the new system around the old, routing slice by slice until the old one can be removed; **branch by abstraction** does the same inside a codebase, behind an abstraction layer, with the system shippable the whole time. And whatever you build, **Conway's law** says the architecture will mirror your org chart — so if you want a certain architecture, shape the teams to match.

Systems that matter are never finished, and they are rarely replaced all at once successfully. The patterns here are about changing a system that is live and must stay live.

## The strangler fig

The name is Martin Fowler's, from "strangler figs … vines that germinate in a nook of a tree [and] as it grows, [draw] nutrients" from it until the fig stands where the tree was.[^fig] Applied to software, the term "is now often used to describe a gradual approach to legacy modernization".[^fig2]

Rather than build a replacement beside the old system and switch over on one terrifying day, you put a routing layer in front of the old system and, feature by feature, implement a slice in the new system and route that slice's traffic to it. The old system keeps serving everything not yet migrated. Over time more traffic flows to the new system until the old one serves nothing and can be deleted.

What makes it work:
- **Every step ships and is reversible.** If a migrated slice misbehaves, route it back.
- **The old system keeps running and changing** — no frozen rewrite racing a moving target.
- **Value lands continuously**, not only at a far-off cutover that may never arrive.

The costs: you run both systems at once for a while, the routing/facade layer is real work, and data that both systems touch needs a deliberate plan (dual writes, shared store, or synchronisation).

## Branch by abstraction

Branch by abstraction is the same idea *inside a codebase*, for replacing a component without a long-lived feature branch. Fowler's steps: "[w]e create an abstraction layer that captures the interaction between one section of the client code and the current supplier",[^bba] move all client code to call the supplier through that layer, build a new supplier behind the same layer, switch the client over, then remove the old supplier and (if you like) the abstraction.[^bba]

The point is that the code **stays shippable at every commit** — the change lives on mainline behind the abstraction, not on a branch that diverges for weeks. It pairs naturally with a feature flag to switch implementations at runtime. Use it to swap a library, a data store, or an internal module; use the strangler fig for whole systems or services.

## Conway's law

Melvin Conway, 1968: "organizations which design systems … are constrained to produce designs which are copies of the communication structures of these organizations".[^conway] Teams that don't talk easily will not produce a tightly-integrated interface between their parts; the module boundaries end up where the communication boundaries are.

This has two practical consequences:
- **Your architecture will reflect your org whether you plan it or not.** Four teams tend to produce four services, regardless of whether four is the right number.
- **So use it deliberately (the *inverse Conway manoeuvre*):** if you want a modular architecture with clean boundaries, structure the teams around those boundaries first. Fighting the org structure with architecture alone loses.

When you split or merge services ([architectural styles](architectural_styles.md), and the [split_or_merge_services](../../../skills/engineering/architecture/split_or_merge_services/SKILL.md) skill), you are also deciding team boundaries — do it on purpose.

## Putting it together

- **Default to incremental.** A rewrite is justified only rarely (e.g. the platform is truly dead); even then, prefer strangling it.
- **Make each step shippable and reversible.** Strangler fig for systems, branch by abstraction for code, feature flags to switch and to roll back.
- **Plan the data,** not just the code — shared or synchronised state is usually the hard part of a migration.
- **Shape teams to the architecture you want,** because Conway's law will otherwise shape the architecture to the teams you have. For the legacy-modernisation workflow, see [modernize a legacy system](../../../skills/engineering/architecture/modernize_legacy_system/SKILL.md).

## Footnotes

[^fig]: Martin Fowler, *Strangler Fig*, martinfowler.com, 2024 (origin of the metaphor). https://martinfowler.com/bliki/StranglerFigApplication.html (accessed 2026-12-11).
[^fig2]: Martin Fowler, *Strangler Fig* (gradual legacy modernization). https://martinfowler.com/bliki/StranglerFigApplication.html (accessed 2026-12-11).
[^bba]: Martin Fowler, *Branch By Abstraction*, martinfowler.com (the steps). https://martinfowler.com/bliki/BranchByAbstraction.html (accessed 2026-12-11).
[^conway]: Melvin E. Conway, *How Do Committees Invent?* (Conclusion), 1968. https://www.melconway.com/Home/Committees_Paper.html (accessed 2026-12-11).
