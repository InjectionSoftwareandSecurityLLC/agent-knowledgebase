---
name: design_c2_profile
description: >
  Decide how a beacon's HTTP(S) wire traffic is shaped — request line, headers,
  user-agent, URI, session keying and sleep/jitter — so it blends with a chosen
  web app, and record the profile choice as a signature the blue team can hunt
  for. Use when standing up a C2 channel and choosing how the implant presents
  itself on the wire.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/c2_and_infrastructure/malleable_c2_profiles.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/c2_opsec.md
external: []
---

# Design a C2 Profile

**Use this when:** you are standing up a C2 channel and must decide how the beacon's HTTP(S) traffic presents itself on the wire — what it looks like to an egress filter, a proxy and a packet capture.

## The gate
**Only within written authorization and scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Match the profile to a real, observed target web app when one exists; test the full channel in a lab before client hosts.

## Rules
- **Decide what the profile is for.** A stock profile stands up fast and is easy to fingerprint; a fully custom one blends best but costs effort and is likely to be reused and eventually published. Pick the fit for the objective, not "customise everything."
- **Copy a real target, not a guess.** Mirror the target web app's user-agent, headers and URI shape so a host-allowlist or proxy sees familiar values ([malleable_c2_profiles](../../../../wiki/offensive_security/c2_and_infrastructure/malleable_c2_profiles.md)).
- **Treat the profile as a signature.** Any profile is huntable once known; a shared or stock profile is trivially identified. Record which profile you used and why.
- **Keep session keying stable.** How the beacon derives its per-session key affects whether traffic is stable across callbacks; decide it deliberately.
- **Pair with cadence levers.** Sleep/jitter shape is the timing side ([beacons_and_implant_comms](../../../../wiki/offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md)); set it together with the wire shape so rhythm and shape tell the same story.

## Steps
1. Name the objective and the target's egress posture (what it allows, what a normal web client looks like).
2. Observe or infer a real web app's traffic shape (user-agent, headers, URIs) to mirror.
3. Choose the customisation level (stock / lightly customised / fully custom) and justify it against the objective.
4. Set the request line, headers, user-agent, URI, session keying and sleep/jitter.
5. Test in a lab that the beacon's wire shape matches the chosen cover and the channel works end-to-end.
6. Record the profile and rationale in the engagement notes for the debrief.

## Decisions
- If speed and low maintenance matter more than blending → lightly customised profile over a stock one.
- If the target has a specific, observed web app and blending is the objective → fully custom profile mirroring it.
- If the profile is shared across a team or course → expect it to be fingerprinted; treat reuse as a known signature.
- If unsure → grill the maintainer.
