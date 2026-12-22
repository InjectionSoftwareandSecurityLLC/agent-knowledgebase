---
name: observe_target_dialogue
description: >
  Passively capture and inspect the raw banner, handshake, and prompt sequence
  of a scoped interactive network service before scripting input against it.
  Use whenever interacting with a text or binary service (telnet, custom TCP
  daemons, auth prompts, embedded appliances) before automating credentials or
  commands.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/recon/situational_awareness_and_target_observation.md
  - ../../../../wiki/offensive_security/recon/service_enumeration.md
external: []
---

# Observe Target Dialogue

**Use this when:** [enumerate_services](../enumerate_services/SKILL.md) has identified an interactive service and you are about to interact with or script against it.

## Rules
- **Only against hosts/ports named in the written scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- **Capture before sending:** read the raw bytes and prompts a service actually emits before sending credentials, payloads, or scripted input.
- **Never assume prompt order or banner timing:** treat RFCs and textbook login flows (`login:` then `Password:`) as advisory; real daemons delay banners, swap prompt order, or wrap prompts in menus.
- **Keep raw transcripts:** inspect exact bytes (including control/negotiation sequences and line endings) rather than relying on lossy terminal rendering when debugging a failed script.
- **Stop blind retries:** if an automated interaction fails twice unexpectedly, halt the script and re-capture a clean single-step dialogue manually before retrying.

## Steps
1. Confirm the target host and port are inside the written scope.
2. Open a passive connection (e.g. `nc`, `openssl s_client`, or a short read-only socket script) and wait briefly to capture any unsolicited banner or negotiation bytes without sending input.
3. If the service stays silent, complete minimal protocol negotiation or send one harmless line/probe and capture the exact response.
4. Record the observed dialogue state machine: exact prompt text, prompt order (e.g. whether password precedes username), line endings, and timeouts.
5. Only after the real prompt sequence is verified, configure or write your automation script to match the observed prompts explicitly instead of firing blind timed input.
6. Log any non-standard service behaviour in the engagement notes alongside the service version from [enumerate_services](../enumerate_services/SKILL.md).

## Decisions
- If scripted login or interaction fails unexpectedly → stop retrying immediately and perform a clean passive capture to verify prompt order and framing.
- If the service outputs binary negotiation bytes (e.g. Telnet IAC sequences) → inspect the hex dump or use a protocol-aware client library before parsing text prompts.
- If unsure → grill the maintainer.
