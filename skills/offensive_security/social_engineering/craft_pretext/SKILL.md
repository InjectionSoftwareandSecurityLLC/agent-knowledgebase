---
name: craft_pretext
description: >
  Build a pretext and, where needed, a persona for a social-engineering
  approach (email, voice, SMS, or in person), from verified OSINT. Use after
  target OSINT is gathered and before any phishing, vishing, smishing, or
  in-person approach is run.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/social_engineering/influence_and_pretexting.md
  - ../../../../wiki/offensive_security/social_engineering/impersonation_and_in_person.md
  - ../../../../wiki/offensive_security/social_engineering/lures_and_payload_pretexts.md
external: []
---

# Craft Pretext

**Use this when:** a scoped social-engineering engagement needs a cover story and, for a longer-running approach, an identity to deliver it from.

## Rules
- Only run against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)) — confirm the specific pretext (role impersonated, channel, any names used) is itself covered, not just the target list.
- Build the pretext from verified [OSINT](../develop_target_osint/SKILL.md) only; never invent a detail that sounds plausible but isn't checked.
- Never impersonate a real, specific named individual, law enforcement, or a regulator unless the rules of engagement explicitly allow it.
- Match the persona's depth to the channel: a one-call vishing pretext needs far less backstory than a weeks-long BEC-style persona a target has time to research.
- Have a rehearsed, consistent answer ready for the obvious pushback: a request for a manager's name, a callback, or ID.

## Steps
1. Pick the lever the pretext leans on (authority, urgency, trust transfer, context, a trusted appearance) and state it explicitly before writing anything.
2. Write the pretext in one or two sentences: who you are, why you're contacting them, what you need them to do.
3. For a persona that needs to survive a target's own quick check, build the minimum supporting presence (profile, history, a reachable callback) the channel requires.
4. Write the fallback response to the likely pushback questions.
5. Check the pretext and any persona details against the engagement's rules of engagement one more time before first use.
6. Hand off to the channel-specific skill: [plan_phishing_campaign](../plan_phishing_campaign/SKILL.md), [run_vishing](../run_vishing/SKILL.md), or the physical subdomain's in-person procedures.

## Decisions
- If the pretext would require impersonating a specific real person by name → stop and get explicit written sign-off first, or change the pretext to a role instead of a name.
- If a target pushes back and the rehearsed answer doesn't hold → disengage rather than improvise something outside the agreed story.
- If the same pretext will be reused across many targets (a mass campaign) vs. one target (spear phishing) → scale the backstory accordingly; don't over-build a throwaway pretext or under-build a targeted one.
- If unsure → grill the maintainer.
