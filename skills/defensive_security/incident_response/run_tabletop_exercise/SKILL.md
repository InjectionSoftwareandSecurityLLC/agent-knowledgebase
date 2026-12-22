---
name: run_tabletop_exercise
description: >
  Design, facilitate, and follow up on a 60-to-90-minute incident response
  tabletop exercise for a small SaaS team using CISA Tabletop Exercise Packages
  (CTEPs), NIST SP 800-84 structure, timed injects, a hotwash debrief, and an
  After-Action Report with tracked owners. Use when testing incident readiness.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/tabletop_exercises.md
external: []
---

# Run Tabletop Exercise

**Use this when:** you want to test whether your incident response runbooks, out-of-band channels, log retention, and breach-notification contacts work under realistic pressure before a real incident hits.

## Rules
- **Test the plan, not the people**: state a no-fault rule at kickoff so participants surface real gaps instead of hiding uncertainty.
- **No magic wands**: participants may only use tools, logs, retention windows, and contact lists that actually exist today.
- **Time-box to 60–90 minutes** with 3–4 focused injects so the exercise finishes with a hotwash debrief.
- **Every gap gets an owner and a due date** in the After-Action Report (AAR); an exercise without tracked remediation fails its purpose.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Scenario & AAR templates | CISA Tabletop Exercise Packages (CTEPs) | Custom scenario from NIST SP 800-84 / SP 800-61 | Free, 100+ customizable packages with facilitator guides, slides, and AAR templates |
| Gamified IR practice | Backdoors & Breaches (BHIS) | Custom inject deck | Free online (Classic mode) or paid physical cards; good for intuition, does not test your specific runbooks |
| Tracking AAR actions | Issue tracker / sprint board | Markdown AAR table | Link each finding directly to the runbook or control to update |

## Steps
1. Pick one scenario matched to your stack (rotate quarterly):
   - Ransomware or backup extortion
   - Leaked production or cloud API key
   - Compromised founder, GitHub, or IdP admin account
   - Critical vendor or CI/supply-chain breach
2. Adapt a CISA CTEP (or draft a 1-page brief) with 2–3 clear objectives and 3–4 timed injects (for example: primary chat uses the compromised IdP; backups are stale; customer asks within 2 hours).
3. Assign roles: **Facilitator** (paces and drops injects), **Scribe** (logs decisions, missing contacts, and gaps), and **Participants** (Commander, Tech Lead, Comms/Legal).
4. Run kickoff (5–10 min): state scope, objectives, and ground rules.
5. Walk through the scenario and injects (40–55 min), requiring participants to name exact commands, consoles, channels, and notification clocks from [respond_to_security_incident](../respond_to_security_incident/SKILL.md) and [notify_breach](../notify_breach/SKILL.md).
6. Run an immediate **hotwash** (10–15 min): capture what worked, where responders got stuck, and which runbooks or access paths were wrong.
7. Publish a short After-Action Report within a week listing each gap, a single owner, and a target completion date; track items to closure before the next exercise.

## Decisions
- If the team wants low-stakes skill building on kill-chain thinking rather than testing SaaS runbooks → run a 45-minute Backdoors & Breaches Classic session instead.
- If the exercise uncovers missing log retention or missing out-of-band contacts → treat fixing those P0/P1 readiness gaps as immediate engineering work.
- If unsure → grill the maintainer.
