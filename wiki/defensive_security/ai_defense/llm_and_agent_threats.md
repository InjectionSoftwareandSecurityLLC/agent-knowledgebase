---
title: "Threats to LLM Agents: The Defender's Model"
summary: "Why agent defence is an architecture problem, not a filtering problem: the lethal trifecta, the Agents Rule of Two, excessive agency, and the controls that follow (capability budgets, bound approvals, per-agent credentials, egress limits, audit logs, a kill switch)."
sensitivity: public
skills:
  - ../../../skills/defensive_security/ai_defense/design_agent_permissions/SKILL.md
  - ../../../skills/defensive_security/ai_defense/monitor_agent_actions/SKILL.md
external:
  - path: ../../engineering/ai/security_of_llm_applications.md
    by: author
    summary: >
      The builder's side: treat model output and tool results as untrusted,
      keep a stable system prompt, validate output before it drives an action.
  - path: ../../engineering/ai/tools_and_agents.md
    by: author
    summary: >
      How tool-calling agents work, which this article assumes.
last_verified: 2026-12-19
---

# Threats to LLM Agents: The Defender's Model

> **In short:** A language model cannot reliably tell your instructions from instructions hidden in the text it reads, and defences that try to detect those instructions have been beaten by adaptive attackers. So the defence is architectural: decide which capabilities a session may combine (never private data, untrusted input and an outbound channel together), enforce permissions outside the model, bind human approvals to exact actions, and keep a log the agent cannot edit.

This article is the defender's view of an agent you run: what it may combine, what it may do unsupervised, what it holds and what is recorded. The builder's view (prompt handling, output validation) is in [security of LLM applications](../../engineering/ai/security_of_llm_applications.md), and how tool-calling agents work is in [tools and agents](../../engineering/ai/tools_and_agents.md). Agents triggered by inbound email or webhooks get their own article, [inbound agent defence](inbound_agent_defense.md).

## Why filtering is not the plan

Simon Willison, who coined the term prompt injection, explains the root problem: LLMs "are unable to reliably distinguish the importance of instructions based on where they came from."[^trifecta] Everything is glued into one sequence of tokens.

Vendors sell guardrail products that claim to catch most attacks. Willison's objection is about arithmetic: "in web application security 95% is very much a failing grade."[^trifecta] A 2025 paper by researchers from several labs tested 12 published defences against adaptive attackers, who iterate until something works. In the paper's words, "we bypass 12 recent defenses (based on a diverse set of techniques) with attack success rate above 90% for most".[^moves-second]

OWASP's cheat sheets agree on where filtering belongs: it is an extra layer, not the control. Screening "does not stop an injection that it fails to detect", so permissions and parameter validation are enforced at the tool boundary.[^injection-sheet] Use filters for alerting, and design as if they will sometimes miss.

## The lethal trifecta

Willison names three capabilities that are dangerous together:[^trifecta]

1. Access to your private data.
2. Exposure to untrusted content: any way text or images controlled by an attacker can reach the model.
3. The ability to communicate externally in a way that could be used to steal data.

His conclusion: "If your agent combines these three features, an attacker can easily trick it into accessing your private data and sending it to that attacker."[^trifecta] The exfiltration channel is wider than it looks. Willison notes that if a tool can make an HTTP request, "to an API, or to load an image, or even providing a link for a user to click", it can carry stolen data out.[^trifecta]

For a multi-tenant SaaS this is concrete. An agent that reads support email (untrusted), can query a customer database (private), and can send replies or call webhooks (external) has all three.

## The Agents Rule of Two

Meta's Agents Rule of Two, as Willison quotes it, says that "agents must satisfy no more than two of the following three properties within a session to avoid the highest impact consequences of prompt injection":[^rule-of-two]

- **[A]** the agent can process untrustworthy inputs;
- **[B]** the agent can access sensitive systems or private data;
- **[C]** the agent can change state or communicate externally.

If a task truly needs all three without starting a fresh session, the same text says the agent "should not be permitted to operate autonomously and at a minimum requires supervision".[^rule-of-two] (Meta's own post could not be fetched for this article, so both the rule and this wording are cited through Willison's quotation of it.)

Rule of Two is broader than the trifecta because [C] includes any state change, not only exfiltration. Willison also flags a gap: the original diagram marked the pairing of untrusted input and state change as safe, but "[e]ven without access to private systems or sensitive data that pairing can still produce harmful results." Meta's author replied that [B] means any sensitive system, and Meta relabelled the intersections "lower risk" instead of "safe".[^rule-of-two] Read it as a budget to spend deliberately, not a certificate.

<!-- check: run -->
```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Tool:
    name: str
    untrusted_input: bool   # [A] returns text an outsider can write
    sensitive_access: bool  # [B] reads private data or sensitive systems
    changes_state: bool     # [C] writes, sends or otherwise communicates out

def session_verdict(tools):
    a = any(t.untrusted_input for t in tools)
    b = any(t.sensitive_access for t in tools)
    c = any(t.changes_state for t in tools)
    return "needs approval" if (a and b and c) else "ok"

read_inbox = Tool("read_inbox", True, False, False)
query_customers = Tool("query_customers", False, True, False)
send_reply = Tool("send_reply", False, False, True)

print(session_verdict([read_inbox, send_reply]))
print(session_verdict([read_inbox, query_customers, send_reply]))
```

<!-- check: output -->
```
ok
needs approval
```

The sample treats a session as the unit, as the rule does. Splitting work into separate sessions with fresh context is a legitimate way to spend the budget: a first session triages email with no data access, and a second drafts a reply from a structured summary with no inbox access. The summary must be structured data (an enum and a few short fields), not free text copied from the email, or the injection travels with it.

## Excessive agency

OWASP's LLM06:2025 defines the vulnerability as one that "enables damaging actions to be performed in response to unexpected, ambiguous or manipulated outputs from an LLM, regardless of what is causing the LLM to malfunction." Its stated root causes are excessive functionality, excessive permissions and excessive autonomy.[^llm06] The same page gives the fixes this article builds on: minimise extensions and their functionality, avoid open-ended extensions such as running a shell command or fetching a URL, minimise permissions, and execute extensions in the user's context.[^llm06]

Its sharpest rule is about where the decision is made: "Implement authorization in downstream systems rather than relying on an LLM to decide if an action is allowed or not."[^llm06] The model proposes; code outside the model disposes.

OWASP also publishes a Top 10 for Agentic Applications for 2026, a peer-reviewed framework that "identifies the most critical security risks facing autonomous and agentic AI systems."[^agentic-top10] Its list is in a downloadable document that this article did not read, so only the existence of the list is cited here.

## The controls, in the order to apply them

### 1. Capability budget per session

Write down, per agent, which tools it has and tag each with [A], [B] or [C]. Remove every tool the task does not need. OWASP gives the example of a mailbox summariser that only needs to read mail and so "should not contain other functionality such as deleting or sending messages."[^llm06] Per-tenant scoping belongs here too: a session handling tenant X is given tools and credentials that can reach only tenant X's data, which is the agent-side version of [tenant isolation](../data_protection/README.md).

### 2. Approvals that mean something

OWASP's agent cheat sheet asks for explicit approval for high-impact or irreversible actions, action previews, and the ability to "interrupt and rollback agent operations."[^agent-sheet] Three details separate real approval from theatre:

- **Bind it to the exact action.** "Include the actor, tool name, target resource, normalized parameters, timestamp, and expiry in the approval record." A bare `user_confirmed` flag is insufficient: the execution component must check that the approval belongs to this call, has not expired and has not been used, in one atomic step. A changed target or parameter needs a fresh approval.[^agent-sheet]
- **Fail closed.** Unknown tools default to needing approval, and the system should "Fail closed when risk classification, approval validation, policy lookup, or audit logging fails."[^agent-sheet]
- **Watch for habit.** The cheat sheet notes that Anthropic reports Claude Code users approve 93% of permission prompts, which is why it recommends an execution-time check outside the agent for coding agents rather than relying on prompts alone.[^agent-sheet] Reserve prompts for the few actions that matter so people read them.

<!-- check: run -->
```python
import hashlib, json, time

USED = set()  # in production: one atomic check-and-insert in your database

def approval_id(actor, tool, params, expires):
    blob = json.dumps([actor, tool, params, expires], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()

def execute(call, approvals, now):
    """approvals maps approval_id -> expiry. The model never sees this code."""
    key = approval_id(call["actor"], call["tool"], call["params"], approvals.get("expires"))
    if approvals.get("id") != key or now > approvals["expires"] or key in USED:
        return "blocked"
    USED.add(key)
    return "executed"

call = {"actor": "agent-7", "tool": "refund", "params": {"order": 41, "usd": 20}}
exp = time.time() + 300
ok = {"expires": exp, "id": approval_id("agent-7", "refund", call["params"], exp)}
print(execute(call, ok, time.time()))
print(execute(call, ok, time.time()))
call2 = {**call, "params": {"order": 41, "usd": 2000}}
print(execute(call2, ok, time.time()))
```

<!-- check: output -->
```
executed
blocked
blocked
```

### 3. Credentials per agent and per tenant

Each agent, and each MCP server it uses, gets its own narrowly scoped credential: OWASP's MCP sheet says to "Use scoped, per-server credentials — never share tokens across servers" and to prefer short-lived tokens over long-lived personal access tokens.[^mcp-sheet] Enforce read-only at the data source (a read-only database role), not by inspecting the queries the model writes; the sheet cites an advisory where a query-inspecting read-only mode let writes through.[^mcp-sheet] The agent must not hold the keys to its own guardrails: the cheat sheet says to grant or widen permissions "only through user- or administrator-controlled configuration that the agent cannot write".[^agent-sheet] Latacora's review of agent inboxes found the same failure in practice: an agent whose key allowed it could add an attacker to its own allowlist.[^latacora]

### 4. Sandbox and egress control

The third trifecta leg is the one you can usually cut with infrastructure. Willison observes that vendors fixed most reported exploits "by locking down the exfiltration vector".[^trifecta] For an agent you run, that means: no network from the sandbox unless needed ("Disable network access unless explicitly needed" is the MCP sheet's rule for local servers),[^mcp-sheet] and where it is needed, only to named hosts through a proxy you control. In Docker Compose, an `internal` network gives a service no external connectivity; the Compose specification says `internal`, when true, "allows you to create an externally isolated network."[^compose]

<!-- check: run -->
```yaml
services:
  agent:
    image: example/agent:1.0
    read_only: true
    networks: [sealed]
  egress-proxy:      # allowlists named hosts; the only way out
    image: example/proxy:1.0
    networks: [sealed, outside]
networks:
  sealed:
    internal: true
  outside: {}
```

Images and hosts in the sample are placeholders. A proxy with an allowlist is not a complete answer: data can leave inside a permitted request, such as a search query or an email subject, so keep the allowlist short and log what passes it.[^mcp-sheet]

### 5. Audit and detection

See [monitor agent actions](../../../skills/defensive_security/ai_defense/monitor_agent_actions/SKILL.md). The article-level points: log every decision and tool call with parameters, actor, tenant and the approval used; keep the log where the agent cannot write or delete it; alert on drift. Latacora puts it plainly: "If the only record of what your bot was prompted lives in a mailbox the bot can delete, you do not have a record." Separately: "A log that is auditable but never reviewed is not oversight."[^latacora]

OWASP lists what to watch: "drift in approval behavior, repeated approval bypass attempts, elevated privilege usage, abnormal tool invocation frequency, and sudden increases in high-risk actions."[^agent-sheet] It also lists Denial of Wallet, "Attacks causing excessive API/compute costs through unbounded agent loops", so cap steps, tokens, and spend per session and per tenant and alert on the cap being approached.[^agent-sheet]

### 6. A kill switch

The sources say to allow interruption and to apply circuit breakers against cascading failure.[^agent-sheet] A concrete design is this article's interpretation, not a quoted standard: one flag, stored outside the agent's reach, that every tool call checks before running; flipping it blocks all outbound and state-changing tools at once while read-only inspection continues. Test it the way you test backups. Pair it with credential revocation per agent so that stopping the agent also kills its keys.

## Memory and multi-agent chains

Two further risks in OWASP's list matter once an agent persists anything. **Memory poisoning** is malicious data persisted to influence future sessions or other users; the controls are validation before storage, isolation "between users/sessions", expiry and size limits.[^agent-sheet] **Cascading failures** in multi-agent systems mean one compromised agent can feed another; the sheet asks for trust boundaries between agents, sanitising of inter-agent messages, and circuit breakers, and notes that "A valid message signature does not grant permission to perform the requested action."[^agent-sheet] Treat another agent's output as untrusted input, like any other.

## Where to start in a small team

1. Inventory agents and tools; tag each tool [A], [B], [C]. Any session with all three is the first fix.
2. Move authorization and approval out of the prompt and into code that wraps tool calls.
3. Give each agent its own credential with the narrowest scope, and per-tenant where tenants differ.
4. Cut the network: sandbox, then an allowlisted egress path.
5. Send tool-call logs somewhere the agent cannot reach, and set one spend cap and one alert.
6. Build the kill switch and test it once.

## Further reading

- Simon Willison, [The lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/): the shortest accurate explanation of why combining capabilities is the risk.
- OWASP, [AI Agent Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html): approval binding, hooks, memory, multi-agent and test matrices in one place.
- [MCP security](mcp_security.md) and [inbound agent defence](inbound_agent_defense.md) in this section.

## References

[^trifecta]: Simon Willison, *The lethal trifecta for AI agents: private data, untrusted content, and external communication*, Simon Willison's Weblog, 2025-06-16. https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (accessed 2026-12-19).
[^rule-of-two]: Simon Willison, *New prompt injection papers: Agents Rule of Two and The Attacker Moves Second*, Simon Willison's Weblog, 2025-11-02, section on Agents Rule of Two, quoting Meta AI, *Agents Rule of Two: A Practical Approach to AI Agent Security* (2025-10-31). https://simonwillison.net/2025/Nov/2/new-prompt-injection-papers/ (accessed 2026-12-19).
[^moves-second]: Simon Willison, *New prompt injection papers: Agents Rule of Two and The Attacker Moves Second*, 2025-11-02, quoting Nasr et al., *The Attacker Moves Second* (arXiv, 2025-10-10). https://simonwillison.net/2025/Nov/2/new-prompt-injection-papers/ (accessed 2026-12-19).
[^injection-sheet]: OWASP Cheat Sheet Series, *LLM Prompt Injection Prevention Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html (accessed 2026-12-19).
[^llm06]: OWASP Gen AI Security Project, *LLM06:2025 Excessive Agency*. https://genai.owasp.org/llmrisk/llm062025-excessive-agency/ (accessed 2026-12-19).
[^agentic-top10]: OWASP Gen AI Security Project, *OWASP Top 10 for Agentic Applications for 2026*, published December 9, 2025. https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/ (accessed 2026-12-19).
[^agent-sheet]: OWASP Cheat Sheet Series, *AI Agent Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^mcp-sheet]: OWASP Cheat Sheet Series, *MCP Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^latacora]: Limaris Torres, *Have your bots talk to my bots. Who's checking IDs?*, Latacora, first posted 2026-10-14, last updated 2026-12-17. https://www.latacora.com/blog/2026/10/14/have-your-bots-talk-to-my-bots/ (accessed 2026-12-19).
[^compose]: Compose Specification, *Networks top-level element*, `internal`. https://raw.githubusercontent.com/compose-spec/compose-spec/main/06-networks.md (accessed 2026-12-19).
