---
name: review_ai_generated_code
description: >
  Review code written by an AI assistant before merging, and contain coding
  agents: check authorisation and input handling, verify every new
  dependency exists and is the one meant, keep secrets and customer data out
  of prompts, and limit what an agent can read, run and reach. Use when
  merging assistant-written changes or setting up an AI coding agent.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/devsecops/ai_assisted_development_risks.md
external:
  - path: ../../../engineering/secure_coding/secure_code_review/SKILL.md
    by: author
    summary: The security review checklist for any code change.
  - path: ../../../engineering/secure_coding/manage_dependencies/SKILL.md
    by: author
    summary: Adding and auditing dependencies safely.
---

# Review AI-Generated Code

**Use this when:** merging a change an assistant wrote, adding a package it suggested, or giving an agent access to a repository or machine. Scope: universal; strictest for code touching tenants, auth, money, or inbound input.

## Rules
- A named person reviews and owns every merge. "The assistant wrote it" is not a review.
- Run [secure_code_review](../../../engineering/secure_coding/secure_code_review/SKILL.md) on it as on a stranger's pull request.
- Every new dependency name is verified before install (steps below).
- No production data, customer records or live secrets in prompts or agent-readable files.
- An agent on your machine gets a container or VM, no production credentials, and command approvals left on.
- Changes to workflows, lockfiles, auth code, scanner config and ignore files always get a human read.
- Keep diffs small enough to read in one sitting.

## Steps
1. Read the diff for authorisation first: does each route and query filter by tenant and check the caller owns the object?
2. Check input handling at each boundary: queries parameterized, commands as argument lists, file paths confined, size limits set.
3. List manifest changes (`git diff main -- requirements.txt package.json go.mod`). For each *new* name: confirm it exists on the registry, the repository link matches the project, the release history is not days old, and nothing in the standard library or lockfile already does the job.
4. Install with scripts off (`npm ci --ignore-scripts`, hashes for pip) until reviewed.
5. Look for removed or loosened checks: deleted tests, `# nosec`, widened `permissions`, new ignore entries.
6. Confirm tests cover the security requirement (tenant isolation, limits), written or reviewed by a person.
7. Agent setup: mount only the project, strip cloud credentials from its environment, limit egress where tooling allows, review its command allow-list.

## Decisions
- If the package is unknown or brand new → write the few lines yourself or choose an established alternative.
- If the agent reads untrusted text (issues, web, email) and holds private data and can send data out → remove one of the three.
- If the change is large and generated → ask for it in pieces; do not merge a diff nobody read.
- If an agent edited its own guardrails or CI → revert and review by hand.
- If a prompt may have held a secret → rotate it ([handle_secrets](../../../engineering/secure_coding/handle_secrets/SKILL.md)).
- If unsure → grill the maintainer.
