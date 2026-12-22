---
name: chain_redirectors
description: >
  Decide and operate a multi-hop forwarder chain in front of a C2 server so the
  server stays hidden and a burned hop can be cut without re-delivering to
  implants. Use when a single redirector's redundancy or resilience is not
  enough and you need the front to be disposable.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/c2_and_infrastructure/redirector_chaining.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/redirectors.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/c2_opsec.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/infrastructure_automation.md
external: []
---

# Chain Redirectors

**Use this when:** a single redirector front is not enough redundancy or resilience, and you need the exposed hop to be disposable so a burned or blocked front can be replaced without touching every implant.

## The gate
**Only within written authorization and scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Provision hops you can recreate cheaply, and test the full implant path in a lab before client hosts.

## Rules
- **Prefer a single redirector when it suffices.** A chain adds latency, moving parts and a longer trace for the defender. Add hops only for real redundancy or resilience needs ([redirector_chaining](../../../../wiki/offensive_security/c2_and_infrastructure/redirector_chaining.md)).
- **Keep the front disposable.** The hop the implant sees is the one that gets burned first; make it cheap to recreate and cut it without touching the fleet.
- **Control the chain server-side.** The implant only knows the front; change the chain by updating hops, not by re-delivering to implants — that is the point of chaining.
- **Test the full path, not hop-by-hop.** A chain that works per-hop can fail end-to-end on latency, filtering or a dead intermediate ([c2_opsec](../../../../wiki/offensive_security/c2_and_infrastructure/c2_opsec.md)).
- **Provision as code.** Build and tear down hops with automation so a burned front is replaced quickly and consistently ([infrastructure automation](../../../../wiki/offensive_security/c2_and_infrastructure/infrastructure_automation.md)).
- **Document the live chain.** Record which hops are live, what each forwards, and the fallback, so a hop can be cut and replaced — and the blue team sees what they had to trace.

## Steps
1. Justify the chain against the objective: what redundancy or resilience a single hop fails to give you.
2. Lay out the hops in series: disposable front, optional filtering intermediates, back hop to the C2 server.
3. Provision the hops (as code where possible) and point the implant at the front.
4. Test the implant's complete path end-to-end in the lab, including a failed or burned intermediate.
5. Document the live chain and the cut/replace procedure for the debrief.

## Decisions
- If a single hop already gives acceptable redundancy → don't chain; keep it simple and disposable.
- If the front is likely to be burned and you can't re-deliver → chain so the front is cuttable in isolation.
- If the environment adds latency that breaks callbacks → keep the chain short or move filtering closer to the server.
- If unsure → grill the maintainer.
