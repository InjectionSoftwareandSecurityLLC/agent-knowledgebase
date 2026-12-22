---
name: secure_inbound_agents
description: >
  Secure an AI agent that acts on inbound email, webhooks or chat messages:
  sender authentication and allowlists, treating bodies and attachments as
  data, a narrow reply path, rate caps. Use when a message from outside can
  trigger model-driven actions.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/ai_defense/inbound_agent_defense.md
  - ../../../../wiki/defensive_security/ai_defense/llm_and_agent_threats.md
external:
  - path: ../../../engineering/backend/webhooks/SKILL.md
    by: author
    summary: >
      Building a webhook receiver: signature verification, idempotency, retries.
---

# Secure Inbound Agents

**Use this when:** inbound email, a webhook or a chat message can start an agent session. Scope: small SaaS; assumes a mail provider or your own MTA that records SPF, DKIM and DMARC results.
## Rules
- Every message body, subject, quoted thread, filename and attachment is untrusted data, whoever sent it.
- Sender authentication (SPF, DKIM, DMARC) says which domain sent it, not whether it is safe or who controls the sender. Use it as a filter, never as permission to obey.
- Allowlist senders and map each to a tenant. Unknown senders go to a human queue or a no-tools session.
- Read authentication results only from the header your own border server stamped; do not trust copies from the message.
- The session that reads a message has no outbound channel and no cross-tenant data.
- Replies go only to the authenticated sender, from a fixed template; the model chooses no recipients, links or images.
- Money, data sharing and irreversible actions need a human.
- The agent cannot edit allowlists, delete mail or delete logs; list management is outside its credentials.
- Webhooks: verify the signature on the raw body first, then treat the payload fields as untrusted.

## Steps
1. Terminate mail at a server or provider that records `Authentication-Results`; confirm it strips foreign copies of that header.
2. Gate: accept only messages from an allowlisted sender domain or address with a DMARC pass; derive the tenant from the sender mapping, never from message text.
3. Triage with a tool-less call (or plain code): output a category from a fixed list plus short bounded fields.
4. Run the action session on that structured result only, with tools limited to the sender's tenant and the category.
5. Parse attachments in a sandbox with no network or credentials; treat extracted text as untrusted.
6. Webhooks: HMAC over the raw body, constant-time compare, reject stale timestamps and repeated event IDs, return 401 without detail ([webhooks](../../../engineering/backend/webhooks/SKILL.md)).
7. Set caps: messages acted on per hour per sender and per tenant, sends per hour, spend per day; alert when approached.
8. Log inbound id, sender, verdict, category and every action to a store the agent cannot write; review it on a schedule.

## Decisions
- If a DMARC fail is a legitimate forwarder → hold for human review; do not auto-act.
- If the sender must be open (public bug-report address) → tool-less triage only, no data access, human approval to act.
- If a bot-to-bot thread forms → treat the other bot's text as untrusted and cap round trips.
- If the permissions are not yet designed → [design_agent_permissions](../design_agent_permissions/SKILL.md).
- If unsure → grill the maintainer.
