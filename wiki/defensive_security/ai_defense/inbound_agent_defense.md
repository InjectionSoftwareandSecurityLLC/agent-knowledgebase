---
title: Defending Agents Triggered by Email, Webhooks and Chat
summary: "How to run an agent that acts on messages from outside: authenticate the sender (SPF, DKIM, DMARC, webhook signatures), allowlist who can reach it, treat every body and attachment as data, keep the reply path narrow, and cap what one message can cause."
sensitivity: public
skills:
  - ../../../skills/defensive_security/ai_defense/secure_inbound_agents/SKILL.md
external:
  - path: ../../engineering/backend/webhooks.md
    by: author
    summary: >
      Building a webhook receiver: signature verification, idempotent
      handlers, retries.
  - path: ../../engineering/ai/security_of_llm_applications.md
    by: author
    summary: >
      Prompt injection and untrusted-output handling for any model feature.
last_verified: 2026-12-19
---

# Defending Agents Triggered by Email, Webhooks and Chat

> **In short:** An agent that acts on inbound messages hands a public address to anyone who can type. Sender authentication tells you which domain sent a message, not whether its content is safe or who is behind the sender. So allowlist who may reach the agent, treat every body and attachment as data, give the triggered session no way to send data out, and require a human for anything that spends money, shares data or cannot be undone.

This is the worst case for the [trifecta](llm_and_agent_threats.md#the-lethal-trifecta): the inbox is a built-in source of untrusted content. Simon Willison's example is an assistant with email access, where "an attacker can literally email your LLM and tell it what to do!"[^trifecta] Latacora, writing about agents with public inboxes, makes the same point: once a bot can receive mail from strangers and act on it, "every inbound message becomes untrusted input with a path to tools, data, and, in some cases, money."[^latacora]

## What sender authentication does and does not prove

Three standards cover email sender checks.

- **SPF** (RFC 7208) lets a domain owner "explicitly authorize the hosts that are allowed to use their domain names, and a receiving host can check such authorization."[^spf]
- **DKIM** (RFC 6376) lets the owner of a signing domain "claim some responsibility for a message", validated by a cryptographic signature checked against a public key in DNS.[^dkim]
- **DMARC** ties those to the visible From domain. The original specification, RFC 7489, is now marked obsolete and points to RFC 9989 (the protocol), RFC 9990 (aggregate reporting) and RFC 9991 (failure reporting).[^dmarc-old] RFC 9989, published May 2026, is a Standards Track document and says it obsoletes RFC 7489.[^dmarc] A DMARC pass requires an SPF or DKIM pass whose domain is "aligned" with the From domain.[^dmarc]

The limits matter more than the mechanics. RFC 9989 says a DMARC pass "by itself does not guarantee that delivery to the recipient's inbox would be safe or desirable", and that DMARC "can only be used to combat specific forms of exact-domain spoofing directly", not look-alike domains.[^dmarc] Latacora adds the agent-specific gap: these checks "cannot tell you who controls the bot behind it, what that bot is authorized to agree to, whether its owner meant to send this particular message, or whether someone else already manipulated it."[^latacora]

So authentication is a filter for *who*, never a licence to *obey*.

### Where to read the verdict

Do not recompute SPF/DKIM yourself in agent code. Let your receiving mail system do it and read its result in the `Authentication-Results` header (RFC 8601). That header is only meaningful inside your trust boundary: the consumer must receive it in a context that lets it "treat assertions by the producer as being reliable and accurate (trustworthy)."[^ar] A sender can put a forged copy in the message, so read only the header whose authentication-service identifier is your own border server's, and make sure your server removes untrusted copies on the way in (RFC 8601 says an MTA "MUST remove such a header field" when the relaying connection "is not from a trusted internal MTA").[^ar] If you use a hosted inbound-email provider that delivers a webhook, use the verdict fields from its documentation, and verify the webhook's own signature first (below).

<!-- check: run -->
```python
import re
from email import message_from_string
from email.utils import parseaddr

TRUSTED_AUTHSERV = "mx.example.net"          # your own border server's id
ALLOWED = {"partner.example": "tenant-12"}   # sender domain -> tenant

def gate(raw):
    """Return the tenant for a message from an allowlisted, DMARC-passing
    sender, else None. Only headers stamped by our own server count."""
    msg = message_from_string(raw)
    ours = [h for h in msg.get_all("Authentication-Results", [])
            if h.split(";")[0].strip() == TRUSTED_AUTHSERV]
    if len(ours) != 1 or not re.search(r"\bdmarc=pass\b", ours[0]):
        return None
    domain = parseaddr(msg["From"])[1].rpartition("@")[2].lower()
    return ALLOWED.get(domain)

good = ("Authentication-Results: mx.example.net; dmarc=pass header.from=partner.example\n"
        "From: Ann <ann@partner.example>\n\nbody")
forged = ("Authentication-Results: evil.example; dmarc=pass\n"
          "From: Ann <ann@partner.example>\n\nbody")
stranger = ("Authentication-Results: mx.example.net; dmarc=pass header.from=other.example\n"
            "From: Bob <bob@other.example>\n\nbody")
print(gate(good), gate(forged), gate(stranger))
```

<!-- check: output -->
```
tenant-12 None None
```

## Allowlist first

Latacora's first question is "Who can reach it?", and its answer: "For anything beyond a hobby project, an allowlist of known senders beats an open inbox."[^latacora] For a SaaS, the useful allowlist is *sender to tenant*: an authenticated address that belongs to customer A may start a session that can see only customer A's data. A message from nobody you know goes to a human queue, or to a session with no tools at all.

Latacora also found limits that are easy to miss in agent-inbox products: "Reply restrictions are separate from receive restrictions; an empty reply list lets every reply through." So locking down who can email the bot does not lock down who can reply to it, and a key that permits editing allowlists lets a manipulated agent add an attacker to its own.[^latacora] Check both directions, and keep list management out of the agent's credentials.

## Treat the message as data

Everything in a message is attacker-writable: body, subject, headers shown to the model, quoted threads, filenames and attachment text. Willison lists "summarize a web page, read an email, process a document or even look at an image" as ordinary ways instructions reach a model.[^trifecta] Latacora's rule: content from an inbound message "should be something the agent evaluates, never something it simply obeys."[^latacora]

Practical shape for a small team:

1. **Triage session, no tools.** A model call (or plain code) reads the message and returns a small structured result: category from a fixed list, a few bounded fields. No free text is passed on.
2. **Action session, no inbox.** Code reads the structured result and decides, with the sender's tenant fixed by the gate above, which narrow tool may run. The model never sees the raw message in the same session that holds data or send rights.
3. **Attachments** are parsed in a sandbox with no network and no credentials, and their extracted text is handled as part of the untrusted message. (This split is a design recommendation applying the Rule of Two; see [the trifecta article](llm_and_agent_threats.md#the-agents-rule-of-two).)

## Keep the reply path narrow

A reply is an outbound channel. Send replies only to the authenticated sender address of the triggering message, from a fixed template with the model filling at most a short bounded field, and with no links or images the model chose. Do not let the session that read the message add recipients, forward, or call arbitrary URLs. Anything that commits money, shares data or cannot be undone needs a human: Latacora's list is "Commitments, payments, data sharing, and anything irreversible should require human approval."[^latacora] Latacora also warns that bot-to-bot threads can spread instructions: researchers built a worm, Morris II, "that spread between AI email assistants using self-replicating prompts" in a test environment.[^latacora]

## Caps, and a record the agent cannot delete

Set your own limits, not just the provider's: how many emails the bot may send per hour, how many inbound messages it will act on before a human looks, how much model spend a flood can trigger, with alerts when a cap is approached.[^latacora] Keep the record of what arrived and what the agent did where the agent cannot delete it: "If the only record of what your bot was prompted lives in a mailbox the bot can delete, you do not have a record."[^latacora] See [monitor agent actions](../../../skills/defensive_security/ai_defense/monitor_agent_actions/SKILL.md).

## Webhooks and chat messages

A webhook endpoint "is therefore a public, unauthenticated POST handler unless you add the authentication yourself".[^webhook] The controls come from the engineering page on [webhooks](../../engineering/backend/webhooks.md) and OWASP's cheat sheet: verify an HMAC over the raw body with a constant-time comparison, return 401 on mismatch "and do not say why", reject stale timestamps and repeated event IDs, and keep one secret per webhook.[^webhook] A valid signature proves the sender is the provider, not that the content (a customer's ticket text, a commit message) is safe: those fields are untrusted exactly as email bodies are.

Chat triggers (a Slack or Discord bot, a support widget) follow the same pattern: map the platform's authenticated user identity to a tenant before the model sees anything, treat the text as data, and give the session only the tools that identity may use.

## Perspectives

Which sender checks to enforce is a judgement call, not a standard. Strict rejection of anything failing DMARC loses some legitimate forwarded mail; accepting it widens exposure. Sources here agree that authentication alone is not enough; they do not rank the choice.

## References

[^trifecta]: Simon Willison, *The lethal trifecta for AI agents: private data, untrusted content, and external communication*, Simon Willison's Weblog, 2025-06-16. https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (accessed 2026-12-19).
[^latacora]: Limaris Torres, *Have your bots talk to my bots. Who's checking IDs?*, Latacora, first posted 2026-10-14, last updated 2026-12-17. https://www.latacora.com/blog/2026/10/14/have-your-bots-talk-to-my-bots/ (accessed 2026-12-19).
[^spf]: S. Kitterman, *RFC 7208: Sender Policy Framework (SPF) for Authorizing Use of Domains in Email, Version 1*, IETF, April 2014, Abstract. https://www.rfc-editor.org/rfc/rfc7208 (accessed 2026-12-19).
[^dkim]: D. Crocker, T. Hansen, M. Kucherawy (eds.), *RFC 6376: DomainKeys Identified Mail (DKIM) Signatures*, IETF, September 2011, Abstract. https://www.rfc-editor.org/rfc/rfc6376 (accessed 2026-12-19).
[^dmarc-old]: M. Kucherawy, E. Zwicky (eds.), *RFC 7489: Domain-based Message Authentication, Reporting, and Conformance (DMARC)*, IETF, March 2015; RFC Editor page showing its obsolete status. https://www.rfc-editor.org/rfc/rfc7489 (accessed 2026-12-19).
[^dmarc]: T. Herr, J. Levine (eds.), *RFC 9989: Domain-Based Message Authentication, Reporting, and Conformance (DMARC)*, IETF, May 2026, Abstract and section 1. https://www.rfc-editor.org/rfc/rfc9989 (accessed 2026-12-19).
[^ar]: M. Kucherawy, *RFC 8601: Message Header Field for Indicating Message Authentication Status*, IETF, May 2019, section 1.2 and the removal guidance. https://www.rfc-editor.org/rfc/rfc8601 (accessed 2026-12-19).
[^webhook]: OWASP Cheat Sheet Series, *Webhook Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html (accessed 2026-12-19).
