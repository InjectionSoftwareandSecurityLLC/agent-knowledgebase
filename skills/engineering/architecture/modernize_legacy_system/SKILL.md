---
name: modernize_legacy_system
description: >
  Replace or overhaul a live system incrementally — strangler fig for whole
  systems, branch by abstraction for code — keeping it shippable and reversible
  throughout, instead of a big-bang rewrite. Use when modernizing legacy.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/architecture/evolving_systems.md
external: []
last_verified: 2026-12-11
---

# Modernize a Legacy System

**Use this when:** a running system must be replaced or substantially changed and cannot go offline for a rewrite.

## Rules
- **Do not big-bang rewrite.** The old system keeps changing while you rebuild, and a single cutover has no way back. Replace incrementally.
- **Whole systems or services, use the strangler fig:** put a routing layer in front; implement one slice in the new system; route that slice to it; repeat until the old system serves nothing, then delete it.
- **Within a codebase, use branch by abstraction:** introduce an abstraction layer over the component, move clients onto it, build the new implementation behind it, switch over (a feature flag helps), then remove the old one. Stay shippable at every commit; no long-lived branch.
- **Every step ships and is reversible.** If a migrated slice misbehaves, route or flag it back.
- **Plan the data first** — shared or synchronised state is usually the hard part. Decide dual-write, shared-store or sync before moving a slice that owns data.
- **Run both old and new for a while;** that overlap is expected, not a failure.
- **Shape teams to the target architecture** (Conway's law), or the org will pull it back.

## Steps
1. Put a facade or router in front of the legacy system (or an abstraction layer around the component).
2. Pick the first slice by value and low risk; plan its data.
3. Build it new, route or flag traffic to it, verify, keep the rollback path.
4. Repeat slice by slice; retire the old part only when it serves nothing; remove scaffolding last.

## Decisions
- If a slice's data is shared with un-migrated parts, solve the data plan before cutting over.
- If a migrated slice misbehaves, route it back; it's reversible by design.
- If unsure, grill the maintainer.
