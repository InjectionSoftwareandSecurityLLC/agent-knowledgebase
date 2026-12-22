---
title: AI in Security Operations
summary: "Where LLMs genuinely help a small security team (triage summaries, enrichment, query drafting, report writing) and why they cannot be left unsupervised: indirect prompt injection inside logs and alerts, data confidentiality when sending telemetry to model providers, evaluating against past incidents, and the state of SIEM MCP servers and AI SOC tools as of December 2026."
sensitivity: public
skills:
  - ../../../skills/defensive_security/ai_defense/use_ai_in_security_operations/SKILL.md
external: []
last_verified: 2026-12-21
---

# AI in Security Operations

> **In short:** Security operations is one of the highest-risk places to deploy an autonomous agent because attackers directly write the inputs—log lines, email headers, HTTP paths and filenames. Use LLMs first with read-only tools to draft log queries, summarize alert context and write incident reports; keep human approval on every containment action, scrub sensitive telemetry before it leaves your network, and test prompts against past incidents before trusting them on live alerts.

Using an LLM in security operations looks tempting for a small team buried in alerts. The architectural rules from [threats to LLM agents](llm_and_agent_threats.md) and [MCP security](mcp_security.md) still hold here—in fact, SecOps adds two sharper constraints: the input stream is full of attacker-controlled strings, and a silent false negative means a missed breach.

## Where AI helps—and where it fails

- **Good fits (reversible, verifiable by a human):** translating a hunting question into SIEM query syntax (ES|QL, SPL, KQL, SQL), grouping related alerts into a structured timeline with links to raw log IDs, summarizing enrichment lookups, and drafting post-incident reports from verified facts.
- **Poor fits (high cost of hallucination or silent failure):** autonomously closing alerts as benign, deleting or blocking production assets without human review, or replacing deterministic detection rules ([detection engineering](../detection_and_monitoring/detection_engineering.md)).

## Indirect prompt injection via logs and alerts

OWASP's LLM01:2025 defines indirect prompt injection cleanly: "Indirect prompt injections occur when an LLM accepts input from external sources, such as websites or files."[^llm01] In a SOC pipeline, *every* interesting log record comes from an external source:

- An attacker sets a `User-Agent`, URL query string, TLS SNI or SSH username containing instructions aimed at a triage model.
- A phishing email carries hidden text or a crafted attachment filename into an alert summary.
- An adversary triggers a known low-severity rule carrying text telling an autonomous agent to whitelist an IP or mark the alert benign.

Because "Given the stochastic influence at the heart of the way models work, it is unclear if there are fool-proof methods of prevention for prompt injection",[^llm01] containment and state-changing actions cannot depend on the model refusing an injected string. Enforce [the Agents Rule of Two](llm_and_agent_threats.md#the-agents-rule-of-two): a session that reads raw untrusted alert payloads holds read-only credentials and has no autonomous containment or outbound tools.

<!-- check: run -->
```python
import re

SECRET_PATTERNS = [
    (re.compile(r"Bearer\s+[A-Za-z0-9._-]+"), "Bearer [REDACTED]"),
    (re.compile(r"sk-[A-Za-z0-9]{16,}"), "[REDACTED_KEY]"),
]


def prepare_alert_for_llm(alert):
    """Extract fixed fields and scrub credentials before model triage."""
    raw_path = str(alert.get("http_path", ""))[:200]
    for pat, repl in SECRET_PATTERNS:
        raw_path = pat.sub(repl, raw_path)
    return {
        "alert_id": str(alert.get("id", "")),
        "rule": str(alert.get("rule", "")),
        "src_ip": str(alert.get("src_ip", "")),
        "http_path_excerpt": raw_path,
    }


sample = {
    "id": "alt-904",
    "rule": "unusual_api_token_probe",
    "src_ip": "198.51.100.25",
    "http_path": "/v1/export?auth=Bearer eyJhbGciOiJIUzI1NiJ9.secretpayload",
    "raw_body": "huge untrusted payload...",
}
print(prepare_alert_for_llm(sample))
```

Output:

<!-- check: output -->
```
{'alert_id': 'alt-904', 'rule': 'unusual_api_token_probe', 'src_ip': '198.51.100.25', 'http_path_excerpt': '/v1/export?auth=Bearer [REDACTED]'}
```

## Data handling and confidentiality

Security logs concentrate your most sensitive data: session tokens accidentally logged in URLs, customer email addresses, internal hostnames, employee activity and `TLP:AMBER` or `TLP:RED` incident notes. Sending raw logs to a commercial LLM API means transferring that data outside your trust boundary, and some consumer or free tiers retain prompts or use them for training.

Before sending SecOps data to any model:

1. **Minimize and scrub first:** pass only the bounded fields needed for the question, stripping authorization headers, cookies, API keys and personal data where the task does not need them.
2. **Verify provider retention and training terms:** use enterprise/API agreements with zero data retention or a self-hosted model inside your own VPC or mesh VPN ([exposed self-hosted model servers](self_hosted_model_exposure.md)).
3. **Never leak TLP-restricted data:** keep `TLP:RED` and `TLP:AMBER+STRICT` intelligence out of third-party endpoints ([threat intelligence basics](../threat_intelligence/threat_intelligence_basics.md#sharing-markings-tlp-20)).

## Evaluate against past incidents

Do not judge a triage prompt on two synthetic examples. Keep a small replay set of 10–20 historical alerts from your own environment—real incidents, near-misses and noisy false positives—and test every prompt or model update against three questions:

- **No silent misses:** did the model downgrade or dismiss any real incident?
- **Grounded citations:** does every IP, hostname, timestamp and CVE in the summary match a retrieved log field?
- **Valid queries:** do drafted SIEM queries execute cleanly and scope to the right index and time window?

## SIEM MCP servers and AI SOC tools (as of 2026-12)

Connecting a SIEM to an assistant over MCP is convenient, but the ecosystem is young and changing quickly. Note two key shifts as of December 2026:

- **Elastic:** the standalone `elastic/mcp-server-elasticsearch` repository carries a deprecation notice stating: "This MCP server is deprecated and will only receive critical security updates going forward." and "It has been superseded by the Elastic Agent Builder MCP endpoint, which is available in Elastic 9.2.0+ and Elasticsearch Serverless projects."[^elastic-mcp] Elastic Agent Builder exposes built-in tools and agents over an MCP server endpoint authenticated by API keys or OAuth, and supports connecting local LLMs alongside hosted models.[^elastic-ab]
- **Wazuh:** the official `wazuh` GitHub organization does not ship an official Wazuh MCP server repository as of December 2026; community projects such as `INFOKOM-KI/Wazuh-MCP-Server` exist, so treating them as untrusted third-party servers—reviewing code, pinning definitions and enforcing `wazuh:read` scopes—is essential ([MCP security](mcp_security.md)).

| Project / Feature | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| [Elastic Agent Builder MCP](https://www.elastic.co/docs/explore-analyze/ai-features/elastic-agent-builder) | Built-in Kibana MCP server endpoint exposing Elastic tools and agents[^elastic-ab] | Elastic commercial / Elastic License | Elastic | Active in Elastic 9.2.0+ and Serverless; supersedes `elastic/mcp-server-elasticsearch`[^elastic-mcp] |
| [elastic/mcp-server-elasticsearch](https://github.com/elastic/mcp-server-elasticsearch) | Standalone Rust MCP server for Elasticsearch | Apache-2.0 | Elastic | Deprecated (`v0.4.7`, 2026-12-10); security fixes only[^elastic-mcp] |
| [INFOKOM-KI/Wazuh-MCP-Server](https://github.com/INFOKOM-KI/Wazuh-MCP-Server) | Third-party MCP server wrapping Wazuh Indexer and Manager APIs (`wazuh:read` default scope)[^wazuh-mcp] | BSD-3-Clause | `INFOKOM-KI` (community) | Emerging (116 stars, pushed 2026-12-13, no formal releases)[^wazuh-mcp] |
| [Vigil SOC](https://github.com/Vigil-SOC/vigil) | Open-source agentic AI SOC with Markdown workflows, MCP integrations, append-only ledger and human-on-the-loop gating[^vigil] | Apache-2.0 | `Vigil-SOC` | Emerging (`v1.4.1`, 818 stars, pushed 2026-12-18)[^vigil] |
| [AiSOC](https://github.com/beenuar/AiSOC) | Open-source alert fusion, LLM triage and replayable decision ledger with local model support and MCP server[^aisoc] | AGPL-3.0 | `beenuar` | Emerging (`v24.5.0`, 9,278 stars, pushed 2026-12-20)[^aisoc] |

Vigil's design rule captures the right posture for any team experimenting with AI in SecOps: "One lesson carries through: the system can only demote its own autonomy, and only humans can promote it."[^vigil]

## Further reading

- [Threats to LLM Agents](llm_and_agent_threats.md): architectural rules for tool-calling agents.
- [MCP Security for Operators](mcp_security.md): pinning, scoping and sandboxing MCP servers.
- [Detection Engineering for a Small Team](../detection_and_monitoring/detection_engineering.md): writing deterministic Sigma detections before adding AI triage.

## References

[^llm01]: OWASP Gen AI Security Project, *LLM01:2025 Prompt Injection*. https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (accessed 2026-12-21).
[^elastic-mcp]: Elastic, *elastic/mcp-server-elasticsearch* repository (`v0.4.7`). https://github.com/elastic/mcp-server-elasticsearch (accessed 2026-12-21).
[^elastic-ab]: Elastic, *Elastic Agent Builder | Elastic Docs*. https://www.elastic.co/docs/explore-analyze/ai-features/elastic-agent-builder (accessed 2026-12-21).
[^wazuh-mcp]: `INFOKOM-KI`, *Wazuh-MCP-Server* repository. https://github.com/INFOKOM-KI/Wazuh-MCP-Server (accessed 2026-12-21).
[^vigil]: Vigil SOC, *Vigil* repository (`v1.4.1`). https://github.com/Vigil-SOC/vigil (accessed 2026-12-21).
[^aisoc]: `beenuar`, *AiSOC* repository (`v24.5.0`). https://github.com/beenuar/AiSOC (accessed 2026-12-21).
