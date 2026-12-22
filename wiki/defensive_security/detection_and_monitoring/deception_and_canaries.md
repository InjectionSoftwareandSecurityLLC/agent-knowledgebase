---
title: Deception and Canaries
summary: "How honeytokens and canary tokens give a small team a high-confidence alarm: what each kind detects (cloud keys, documents, database dumps, fake tenant rows, MCP configs), where it alerts, how to place and document them, and the mistakes that cause false alarms."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/deploy_canaries/SKILL.md
external: []
last_verified: 2026-12-19
---

# Deception and Canaries

> **In short:** A canary is a decoy that nothing legitimate ever touches: a fake cloud key, a fake document, a fake tenant. If anything touches it, someone is somewhere they should not be, and the alert needs no tuning. For a small team, a handful of well-placed canaries often finds a breach faster than any rule over ordinary logs, because there is no normal behaviour to separate the signal from.

Detection rules ([detection engineering](detection_engineering.md)) must tell attack from normal use, and that is where false alarms come from. A canary removes the problem: there is no normal use. It complements logging ([security logging](security_logging_and_monitoring.md)); it does not replace it.

## What Canarytokens are

Thinkst's Canarytokens documentation describes them this way: "Canarytokens are like motion sensors for your networks, computers and clouds."[^intro] They say to place them "where nobody should be poking around and get a clear alarm if they are accessed", and that they are "designed to look juicy to attackers to increase the likelihood that they are opened".[^intro] A typical token is a unique URL or hostname; opening, resolving or using it triggers a notification.[^start]

The service is free and needs no software on your hosts.[^intro] The tokens phone home to a hosted service, so a triggered alert tells that service about the event; the project's code is also published on GitHub, which the documentation links to. Its self-hosting instructions were not reviewed for this article; check them before depending on that route.

## What each kind of token detects

The documentation lists many token types. The ones that matter for a small SaaS:

| Token | Where to plant it | Fires when | Notes |
|---|---|---|---|
| AWS API keys | A private repository, a developer machine, an agent host's `~/.aws/credentials` | The keys are used against the AWS API: "If they are used via the AWS API at any point, you will be alerted."[^aws] | Alerts pass through AWS logging, "which may introduce a delay of between 2 and 30 minutes".[^aws] |
| Unique email address | A fake user or tenant record in a database | Someone emails the address. The documentation suggests it: "You could place the token in a database with a USERS table, drop a fake record in there with this email address."[^email] | Detects a stolen copy of the data being used, not the theft itself. |
| MySQL dump | Next to real backups | The file is imported into a MySQL server.[^mysql] | Place it where backups live; matters only if your stack uses MySQL. |
| MCP configuration | A repository directory where toolchain configs live (`.claude/`, `.cursor/`, or `.mcp.json` at a workspace root) | An MCP client connects, or calls an offered tool, "depending on the token's configuration".[^mcp] | Relevant to agents and coding tools; see the warning below. |
| Kubeconfig | `~/.kube/` or a CI secret | The file is used; it "will simply return permission errors to an attacker".[^kube] | Only if you run Kubernetes. |
| Word, Excel, PDF documents | A share or folder with a tempting name | The document is opened.[^word] The PDF variant works by forcing a DNS lookup, so it shows only that the file was opened and roughly from where.[^pdf] | Good for shared drives and mailboxes. |
| DNS and web (HTTP) | A fake hostname or URL in a config, a note or an email | "Anyone attempting to resolve this domain name, will now trigger an alert."[^dns] | The building block for custom tripwires. |

Other types exist (cloned websites, SQL Server, Windows folders, WireGuard configs and more); the documentation's index lists them.[^intro]

## Where they alert

A token alerts to an email address or a webhook you choose when you create it.[^kube][^mysql] Send the webhook to the same place your high-severity alerts go ([detection engineering](detection_engineering.md#route-alerts-so-they-are-read)), not to a mailbox nobody watches. A canary alert is the rare alert worth waking someone for.

The memo matters more than it looks. The documentation says "Make sure that your Reminder is descriptive, and will be self-describing", because an alert that reads "test" with no location is worthless.[^start] Write where it is planted and what it imitates (*prod-host-1 ~/.aws/credentials, fake deploy key*), and keep the same list in your own register so a responder can tell, at a glance, how far an intruder got.

## A fake tenant for a multi-tenant app

The strongest canary for a multi-tenant product is a tenant that does not exist. This design is this knowledgebase's own, built on the unique-email token above; it is not taken from a source.

1. **Create a canary tenant** with a believable name and a few rows of plausible, entirely fake data. Use a unique-email token as its contact address.
2. **Make it unreachable.** Row-level security should hide it from every real user. Treat any real request that references it as an isolation failure or an enumeration attempt ([multi-tenant isolation](../data_protection/multi_tenant_isolation.md)).
3. **Check at every door.** Anywhere a tenant id enters the system (request authentication, export jobs, agent tool calls), test it against the canary list and emit a critical event.
4. **Hide it from your own tooling.** Exclude the canary from billing, analytics, customer counts and admin lists, or your staff will trip it.

Postgres cannot fire a trigger on a plain `SELECT`, so the application-side check in step 3 is the dependable detector. Add object-level `pgaudit` on the tenants table as a second source if you run it ([security logging](security_logging_and_monitoring.md#cloud-and-platform-audit-logs)).

<!-- check: skip: needs Postgres -->
```sql
-- A tenant that no customer can see. is_canary lets queries exclude it.
insert into tenants (id, name, contact_email, is_canary)
values ('t_canary_0001', 'Example Trading Demo Ltd',
        '<address from a unique-email Canarytoken>', true);
```

<!-- check: run -->
```python
import json

CANARY_TENANTS = {"t_canary_0001"}   # loaded from config; never shown in admin lists


def check_canary(tenant_id, *, actor, route, emit):
    """Call this wherever a tenant id enters the system (request auth,
    export jobs, agent tool calls). Returns True if a canary was touched."""
    if tenant_id not in CANARY_TENANTS:
        return False
    emit(json.dumps({"event": "canary_touched", "level": "critical",
                     "tenant": tenant_id, "actor": actor, "route": route},
                    sort_keys=True))
    return True


alerts = []
assert check_canary("t_42", actor="u_7", route="/v1/invoices", emit=alerts.append) is False
assert check_canary("t_canary_0001", actor="k_9", route="/v1/export",
                    emit=alerts.append) is True
print(alerts[0])
```

Output:

<!-- check: output -->
```
{"actor": "k_9", "event": "canary_touched", "level": "critical", "route": "/v1/export", "tenant": "t_canary_0001"}
```

## Canaries for agents and coding tools

An agent that reads files and runs tools is a likely first user of anything it finds. Two placements follow from that, again as this knowledgebase's reasoning rather than a cited finding:

- A decoy credentials file on an agent host fires if a prompt-injected agent, or an intruder using it, reads and uses the keys ([threats to LLM agents](../ai_defense/llm_and_agent_threats.md)).
- An MCP-configuration token in a repository fires when a client loads it.[^mcp] **Do not put it where your own tools load config**, or your own coding agent will trip it on every session. Keep it in a directory your tooling does not read, or in a decoy repository.

## Placing canaries well

- **Nothing legitimate should touch it.** Backup jobs, secret scanners, search indexers and AI coding agents all read files. Test your own tooling against a new canary before trusting its silence.
- **Make each one unique.** One token per location, so the alert says where it was found.
- **Look real, hold nothing real.** Never put real data or a real working secret inside a decoy.
- **Plant in layers.** A repository, a host, a database and a mailbox each catch a different intruder.
- **Prove each alert works.** Trigger it once on purpose and watch it reach the right person. For the AWS token, allow for the delay noted above.
- **Rotate.** Re-plant and re-test at a fixed interval; a canary no one remembers is a false alarm in waiting.

## What canaries do not do

They detect access, not prevention, and an intruder who never opens the decoy never trips it. Document tokens also depend on the reader's software cooperating: the PDF token is described as notifying you when the file is opened "by reasonably compliant PDF readers".[^pdf] Treat canaries as one layer beside logging and rules.

## References

[^intro]: Thinkst, *Introduction*, Canarytokens documentation. https://docs.canarytokens.org/guide/ (accessed 2026-12-19).
[^start]: Thinkst, *Getting Started*, Canarytokens documentation. https://docs.canarytokens.org/guide/getting-started.html (accessed 2026-12-19).
[^aws]: Thinkst, *AWS API Keys Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/aws-keys-token.html (accessed 2026-12-19).
[^email]: Thinkst, *Unique email address Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/unique-email-token.html (accessed 2026-12-19).
[^mysql]: Thinkst, *MySQL Dump Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/mysql-dump-token.html (accessed 2026-12-19).
[^mcp]: Thinkst, *MCP Configuration Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/mcp-token.html (accessed 2026-12-19).
[^kube]: Thinkst, *Kubeconfig Token*, Canarytokens documentation. https://docs.canarytokens.org/guide/kubeconfig-token.html (accessed 2026-12-19).
[^word]: Thinkst, *MS Word Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/ms-word-token.html (accessed 2026-12-19).
[^pdf]: Thinkst, *Adobe PDF Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/adobe-pdf-token.html (accessed 2026-12-19).
[^dns]: Thinkst, *DNS Canarytoken*, Canarytokens documentation. https://docs.canarytokens.org/guide/dns-token.html (accessed 2026-12-19).
