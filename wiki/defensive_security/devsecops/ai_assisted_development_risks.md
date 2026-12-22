---
title: "AI-Assisted Development Risks"
summary: "What goes wrong when AI coding assistants write or run your code: insecure output, invented package names, agents with too much access, and how to review and contain them."
sensitivity: public
skills:
  - ../../../skills/defensive_security/devsecops/review_ai_generated_code/SKILL.md
external:
  - path: ../../engineering/secure_coding/software_supply_chain.md
    by: author
    summary: >
      Lockfiles, hashes, install scripts and typosquatting, including the
      slopsquatting variant that AI assistants make possible.
  - path: ../../engineering/secure_coding/threat_modeling.md
    by: author
    summary: >
      The design-time method for deciding where a human must stay in the loop.
last_verified: 2026-12-19
---

# AI-Assisted Development Risks

> **In short:** AI-written code is code from an author who has not seen your threat model, who sometimes invents things, and who can be steered by text it reads. Review it as you would a stranger's pull request, check every new dependency name exists and is the one you meant, and give coding agents no more access than the task needs.

Two things are being discussed under one name. *AI-generated code* is output you review and commit. *Agentic coding* is a tool that reads files, runs commands and edits things on your behalf. They share a failure (plausible but wrong) and add different risks, so the sections below separate them.

## The code can be insecure

The most-cited early measurement is the "Asleep at the Keyboard" study of GitHub Copilot. The authors prompted it with scenarios built around high-risk weakness types from MITRE's "Top 25" list. In total they "produce 89 different scenarios for Copilot to complete, producing 1,689 programs", and "[o]f these, we found approximately 40% to be vulnerable."[^copilot] That study measured one assistant as it was in 2021, so the number is not a rate for today's tools. What carries over is the mechanism the authors name: the model learned from a large body of unvetted open-source code that contains exploitable bugs.[^copilot]

Practical consequences, in our judgement:

- **Authorisation is where assistants miss most.** A generated endpoint usually works for the happy path. Whether it checks that user A may read tenant B's row is a design decision the assistant was not told about. In a multi-tenant system, review every generated query and route for a tenant filter (see `skills/defensive_security/data_protection/isolate_tenants/SKILL.md`).
- **Confident comments are not evidence.** A comment that says "sanitised input" proves nothing; read the code.
- **Copied patterns spread.** If one generated handler concatenates SQL, later generations that see it may copy it. Fix the pattern at the source and add a lint or test.

Review with the same checklist as any other change: [secure_code_review](../../../skills/engineering/secure_coding/secure_code_review/SKILL.md).

## The dependencies can be invented

Language models sometimes name packages that do not exist. A 2024 paper (to appear at USENIX Security 2025) studied this as *package hallucination*, "a new type of threat to the software supply chain". Using 16 LLMs for code generation they "generate 576,000 code samples in two programming languages", and found "the average percentage of hallucinated packages is at least 5.2% for commercial models and 21.7% for open-source models," with 205,474 unique hallucinated package names.[^halluc] The paper's authors also report that mitigation strategies reduced the rate while preserving code quality.[^halluc]

The attack that follows is simple: an attacker registers a hallucinated name on the public registry with malicious code, and anyone who installs what the assistant suggested gets it. The [software supply chain](../../engineering/secure_coding/software_supply_chain.md) article calls this slopsquatting. The defence is a human or script step before the first install:

1. List what the change adds (the diff of the manifest, not the code).
2. For each *new* name, confirm on the registry that it exists, is the project you meant (check the repository link, maintainers and release history) and has more than a few days of history.
3. Prefer a package already in the lockfile or the standard library.

Step 1 can be automated. This script prints names present in a new requirements file but not in the old one:

<!-- check: run -->
```python
import re

OLD = """requests==2.32.3
fastapi==0.115.0
"""
NEW = """requests==2.32.3
fastapi==0.115.0
fastapi-utils-pro==1.0.0
pydantic==2.9.0
"""

def names(text):
    out = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        out.add(re.split(r"[=<>!~\[; ]", line, 1)[0].lower().replace("_", "-"))
    return out

for name in sorted(names(NEW) - names(OLD)):
    print("NEW DEPENDENCY, verify before merging:", name)
```

<!-- check: output -->
```text
NEW DEPENDENCY, verify before merging: fastapi-utils-pro
NEW DEPENDENCY, verify before merging: pydantic
```

In a real repository, feed it `git show main:requirements.txt` and the working copy, and run it as a pull request check. Dependency review on GitHub also shows the dependency diff and flags known-vulnerable versions, though it cannot tell you that a new package name was registered by an attacker ([supply chain integrity](supply_chain_integrity.md)). OWASP's LLM supply-chain entry recommends keeping an up-to-date inventory such as an SBOM and notes that AI BOMs and ML SBOMs are an emerging area.[^llm03]

## An agent can be steered by what it reads

An agent that reads files, issues, web pages or email can be told what to do by that text. Simon Willison's *lethal trifecta* names the combination that makes this dangerous: "Access to your private data", "Exposure to untrusted content", and "The ability to externally communicate in a way that could be used to steal your data". If an agent has all three, "an attacker can easily trick it into accessing your private data and sending it to that attacker."[^trifecta]

A coding agent on a developer laptop often has all three: it can read `.env` files and cloud credentials, it reads untrusted text (package READMEs, issue bodies, web pages it fetches), and it can run shell commands that make network requests. OWASP lists *Excessive Agency* as the vulnerability that "enables damaging actions to be performed in response to unexpected, ambiguous or manipulated outputs from an LLM," and recommends human-in-the-loop control "to require a human to approve high-impact actions before they are taken."[^agency]

Containment, as we would apply it:

| Control | What it removes |
|---|---|
| Work in a dev container or throwaway VM with only the project mounted | Access to the rest of the machine and its credentials |
| No production or long-lived cloud credentials on the machine that runs the agent | The "private data" leg for the most valuable data |
| Keep the agent's command approval prompts on; allow only narrow, read-only commands without asking | Silent high-impact actions |
| Egress limited to the model API and package registries where the tooling allows it | The "exfiltration" leg |
| Treat changes to `.github/workflows/`, CI config, lockfiles and auth code as needing a human read, enforced by `CODEOWNERS` | The agent editing the pipeline that checks it |
| Run an agent in CI with a read-only token and no secrets | The agent's reach if its input is poisoned ([CI/CD security](ci_cd_security.md)) |

The ai_defense subdomain has the matching procedures: `skills/defensive_security/ai_defense/design_agent_permissions/SKILL.md` and, for MCP tool servers, `skills/defensive_security/ai_defense/harden_mcp_servers/SKILL.md`.

## Secrets and customer data in prompts

Anything pasted into a prompt or readable by an agent may be sent to a model provider. Do not paste production data, customer records or live credentials. Keep real secrets out of files an agent can read; put them in a secrets manager or environment that the agent's shell does not inherit ([secrets management](../../engineering/secure_coding/secrets_management.md)). Check your provider's data-retention and training terms for your plan; those differ by vendor and plan, and this article does not state them.

## Process: keeping a human responsible

- **One accountable reviewer per merge.** *The assistant wrote it* is not a reviewer.
- **Smaller changes.** Large generated diffs get skimmed. Ask for, or split into, changes a person can read in one sitting.
- **Tests that encode the security requirements** (tenant isolation, input limits) written or reviewed by a person; a model that writes both the code and its tests can make them agree on a wrong assumption.
- **Record where generated code went** only if your customers or auditors require it; otherwise the review record is what counts.

## Common traps

- **Installing a suggested package to "see if it works."** Install scripts run on install ([software supply chain](../../engineering/secure_coding/software_supply_chain.md)).
- **Letting the agent fix the failing security check.** It may silence the check rather than fix the code; read any change to scanner config, `permissions` or ignore files.
- **Auto-approve for convenience.** One session with broad auto-approval and a poisoned input is enough.
- **Trusting a clean scan.** Scanners find known patterns; business-logic flaws in generated code pass them.

## References

[^copilot]: Hammond Pearce, Baleegh Ahmad, Benjamin Tan, Brendan Dolan-Gavitt and Ramesh Karri, *Asleep at the Keyboard? Assessing the Security of GitHub Copilot's Code Contributions*, arXiv:2108.09293, accepted for IEEE Symposium on Security and Privacy 2022. https://arxiv.org/abs/2108.09293 (accessed 2026-12-19).
[^halluc]: Joseph Spracklen and co-authors, *We Have a Package for You! A Comprehensive Analysis of Package Hallucinations by Code Generating LLMs*, arXiv:2406.10279, to appear at USENIX Security Symposium 2025. https://arxiv.org/abs/2406.10279 (accessed 2026-12-19).
[^llm03]: OWASP Gen AI Security Project, *LLM03:2025 Supply Chain*. https://genai.owasp.org/llmrisk/llm032025-supply-chain/ (accessed 2026-12-19).
[^trifecta]: Simon Willison, *The lethal trifecta for AI agents: private data, untrusted content, and external communication*, 16 June 2025. https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (accessed 2026-12-19).
[^agency]: OWASP Gen AI Security Project, *LLM06:2025 Excessive Agency*. https://genai.owasp.org/llmrisk/llm062025-excessive-agency/ (accessed 2026-12-19).
