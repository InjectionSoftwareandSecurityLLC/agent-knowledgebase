---
title: "CI/CD Pipeline Security"
summary: "How a build pipeline gets attacked, mapped to the OWASP CI/CD risks, and the controls a small team can apply on GitHub Actions: token permissions, trigger safety, runner choice, short-lived credentials, protected branches and environments, and AI agents inside workflows."
sensitivity: public
skills:
  - ../../../skills/defensive_security/devsecops/harden_ci_cd/SKILL.md
external:
  - path: ../../engineering/build_and_release/github_actions.md
    by: author
    summary: >
      The basics of workflows, a safe default workflow, and the common
      script-injection and permission traps. This article builds on it and
      does not repeat the basics.
  - path: ../../engineering/secure_coding/secrets_management.md
    by: author
    summary: >
      Where secrets may live and what to do after a leak.
last_verified: 2026-12-19
---

# CI/CD Pipeline Security

> **In short:** Treat the pipeline as a production system with its own attackers. Give each job the least token it needs, never run untrusted pull request code with secrets, use short-lived credentials instead of stored cloud keys, require review before a workflow can change or deploy, and think of any AI agent in a workflow as untrusted code with your token.

The basics of writing a safe workflow (top-level `permissions`, passing expressions through `env:`, pinning) are already in [GitHub Actions](../../engineering/build_and_release/github_actions.md) and the [ci_pipeline](../../../skills/engineering/build_and_release/ci_pipeline/SKILL.md) skill. This article adds the threat picture and the controls around the workflow file: who can change it, where it runs, what it can reach.

## The risks, in OWASP's words

The OWASP Top 10 CI/CD Security Risks lists these ten, by name:[^cicd]

| ID | Risk | What it looks like on a small team |
|---|---|---|
| CICD-SEC-1 | Insufficient Flow Control Mechanisms | One person can push to `main` and deploy with no second check |
| CICD-SEC-2 | Inadequate Identity and Access Management | Shared or stale accounts and tokens with write access everywhere |
| CICD-SEC-3 | Dependency Chain Abuse | A malicious or hijacked action or package runs in your build |
| CICD-SEC-4 | Poisoned Pipeline Execution (PPE) | A pull request changes what the workflow runs |
| CICD-SEC-5 | Insufficient PBAC (Pipeline-Based Access Controls) | Every job sees every secret and has a write token |
| CICD-SEC-6 | Insufficient Credential Hygiene | Long-lived keys in secrets, in logs, or in the repository |
| CICD-SEC-7 | Insecure System Configuration | Defaults left on, self-hosted runner left exposed |
| CICD-SEC-8 | Ungoverned Usage of 3rd Party Services | Any GitHub App or integration granted broad access |
| CICD-SEC-9 | Improper Artifact Integrity Validation | Deploying an artifact nobody can tie back to a commit |
| CICD-SEC-10 | Insufficient Logging and Visibility | Nobody can say what ran, or who changed a workflow |

The right-hand column is our illustration, not OWASP's wording. The risk names are OWASP's.

The one most relevant to a team that takes outside contributions or runs AI agents on issues is poisoned pipeline execution. OWASP describes the *public* variant: "If the CI pipeline of a public repository runs unreviewed code suggested by anonymous users, it is susceptible to a Public PPE attack".[^ppe] The *direct* variant needs only repository access: the attacker edits the CI configuration in a branch or fork and the pipeline runs the edited commands.[^ppe-direct] Everything below is about shrinking the gap between *someone proposed a change* and *that change ran with my secrets*.

## Limit what a job can do

**Token permissions.** The built-in `GITHUB_TOKEN` is available to every step. GitHub says: "It's good security practice to set the default permission for the GITHUB_TOKEN to read access only for repository contents." Raise permissions per job, only where needed.[^secure] Also note that any user with write access to a repository can read every secret configured on it, so credentials in workflows should have the least privileges required.[^secure]

**Environments for anything that deploys.** Put production credentials in an *environment* secret and require a reviewer. GitHub states that a job "cannot access environment secrets until approval is granted by a reviewer."[^secure] For a solo founder the reviewer may be the same person, which still adds a deliberate pause and a log entry; a second account or colleague is better.

**Block workflows from approving their own work.** GitHub warns that allowing workflows or other automation to create or approve pull requests "could be a security risk if the pull request is merged without proper oversight."[^secure] Leave that setting off unless you have a reason.

## Control who can change the pipeline

A workflow file is code that runs with credentials, so changes to it deserve review. GitHub points to `CODEOWNERS` for this: list `.github/workflows` and any change requires approval from the designated reviewer.[^secure] Pair it with a protected default branch so that the review cannot be skipped. The OpenSSF Scorecard *Branch-Protection* check rates a missing protection as high risk ("vulnerable to intentional malicious code injection").[^sc-checks]

## Triggers and untrusted input

Two triggers deserve extra care. GitHub says the `pull_request_target` and `workflow_run` triggers, when used with the checkout of an untrusted pull request, "expose the repository to security compromises", and that "These vulnerabilities can be exploited to take over a repository".[^secure] Avoid `pull_request_target` unless the workflow needs the privileged context; do not check out the pull request's code in those workflows.[^secure]

For the script-injection fix (intermediate environment variable) see [GitHub Actions](../../engineering/build_and_release/github_actions.md#security-traps).

## Choose where it runs

GitHub-hosted runners run each job in "ephemeral and clean isolated virtual machines", so "there is no way to persistently compromise this environment".[^secure] Self-hosted runners have no such guarantee: they "can be persistently compromised by untrusted code in a workflow", and GitHub says they "should almost never be used for public repositories".[^secure] Its caution extends to private repositories, because anyone who can fork and open a pull request can run code on the runner, including reaching secrets and the `GITHUB_TOKEN`.[^secure]

This matters to a team with home hardware on a mesh VPN. A self-hosted runner on that network is a machine that runs repository code *inside* the network. If you use one:

- Keep it for private repositories with trusted contributors only.
- Prefer a fresh container or VM per job, destroyed afterwards, over a long-lived host.
- Put it on its own network segment so it cannot reach production or personal devices (see the network_defense subdomain, `skills/defensive_security/network_defense/segment_network/SKILL.md`).
- Give it no standing credentials; use the OIDC pattern below.

## Short-lived credentials with OIDC

Storing a cloud access key as a repository secret means the key outlives every job and can be reused by anyone who reads the secret. With OpenID Connect, GitHub issues each job a signed token and the cloud provider exchanges it for a short-lived access token. GitHub describes the benefit as: "No cloud secrets: You won't need to duplicate your cloud credentials as long-lived GitHub secrets."[^oidc]

Two settings carry the security:

- The job needs `permissions: id-token: write`. That setting "does not give the workflow permission to modify or write to any resources"; it only lets the job request a token.[^oidc-how]
- The **trust policy** at the cloud provider decides who gets access. The provider "checks if the OIDC token's subject and other claims are a match for the conditions that were preconfigured on the cloud role's OIDC trust definition."[^oidc-concept] A trust policy that matches any workflow in your account defeats the point. Match on the repository, the branch or environment, and where supported the reusable workflow.[^oidc-ref] GitHub also recommends protection rules on any environment used in an OIDC policy, such as limiting which branches and tags can deploy to it.[^oidc-how]

<!-- check: skip: needs GitHub Actions and a cloud account -->
```yaml
# Deploy job: no stored cloud key, production environment with a reviewer
jobs:
  deploy:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    environment: production        # protection rules and required reviewer live here
    permissions:
      id-token: write              # request an OIDC token
      contents: read
    steps:
      - uses: actions/checkout@v7
      # exchange the OIDC token for short-lived cloud credentials with
      # your provider's official login action, pinned to a commit
```

Some providers or services have no OIDC support; for those, keep the token in an environment secret with a reviewer, scope it to one purpose, and rotate it (see [secrets management](../../engineering/secure_coding/secrets_management.md)).

## Third-party actions and workflow dependencies

Every action in a job can read the job's secrets and use its token, so "a compromise of a single action within a workflow can be very significant".[^secure] The strongest control GitHub now documents is a lockfile for workflow dependencies: "The best measure is to lock your workflow dependencies with a lockfile."[^secure] The lockfile records the commit of each action including transitive ones, lives at `.github/workflows/actions.lock`, and is generated by the `gh actions-lock` CLI extension; GitHub says SHA pinning in the workflow files is no longer necessary for repositories that adopt it.[^lock] Where you cannot use a lockfile, pin each third-party action to a full-length commit SHA.[^secure] More in [supply chain integrity](supply_chain_integrity.md).

## Find mistakes automatically

- **CodeQL** can scan workflows for vulnerable patterns when GitHub Actions scanning is enabled in default setup,[^secure] but code scanning on private repositories needs a GitHub Code Security license.[^codescan]
- **OpenSSF Scorecard** includes a *Dangerous-Workflow* check (risk: critical) for "untrusted code checkouts, logging github context and secrets, or use of potentially untrusted inputs in scripts."[^sc-checks]
- **zizmor** is a static analysis tool for GitHub Actions workflows.[^zizmor] Because it reads only the YAML, it is cheap to run in a pull request check.

## AI agents inside the pipeline

Many teams now let an AI agent respond to issues, review pull requests or fix failing tests from a workflow. Simon Willison's *lethal trifecta* names three capabilities that are unsafe together: "Access to your private data", "Exposure to untrusted content", and "The ability to externally communicate in a way that could be used to steal your data".[^trifecta] "If your agent combines these three features, an attacker can easily trick it into accessing your private data and sending it to that attacker."[^trifecta]

A workflow agent on an issue event often has all three: the issue text is untrusted, the job holds a token and secrets, and the runner has outbound network access. Our reading is that you should break at least one leg:

- Give the agent a read-only token and no secrets.
- Run it with no network access except the model API.
- Do not let it act on text from people outside your team without a human approval step. OWASP's guidance for excessive agency is to "[u]tilise human-in-the-loop control to require a human to approve high-impact actions before they are taken."[^agency]

The `ai_defense` subdomain covers agent permissions in depth (`skills/defensive_security/ai_defense/design_agent_permissions/SKILL.md`).

## Traps that really bite

- **Secret scanning only on the default branch.** Leaks happen on feature branches; enable push protection so they are blocked before the push lands.[^pushprot]
- **One broad personal token** in a secret that deploy, release and bot jobs all share.
- **Skipping the pause for "small" workflow edits.** The edit that adds one step is the poisoned-pipeline path.
- **Forgetting Dependabot.** OIDC tokens requested for Dependabot jobs carry an `event_name` of `dynamic`; if your trust policy should admit only your own workflows, allow only the event names those use.[^oidc-how]
- **Self-hosted runner left running between jobs**, holding the last job's files and credentials.

## References

[^cicd]: OWASP Foundation, *OWASP Top 10 CI/CD Security Risks*, OWASP Project. https://owasp.org/www-project-top-10-ci-cd-security-risks/ (accessed 2026-12-19).
[^ppe]: OWASP Foundation, *CICD-SEC-4: Poisoned Pipeline Execution (PPE)*, OWASP Top 10 CI/CD Security Risks. https://owasp.org/www-project-top-10-ci-cd-security-risks/CICD-SEC-04-Poisoned-Pipeline-Execution (accessed 2026-12-19).
[^ppe-direct]: OWASP Foundation, *CICD-SEC-4: Poisoned Pipeline Execution (PPE)*, description of Direct PPE. https://owasp.org/www-project-top-10-ci-cd-security-risks/CICD-SEC-04-Poisoned-Pipeline-Execution (accessed 2026-12-19).
[^secure]: GitHub, *Secure use reference*, GitHub Docs. https://docs.github.com/en/actions/reference/security/secure-use (accessed 2026-12-19).
[^sc-checks]: OpenSSF, *Scorecard checks*, ossf/scorecard documentation. https://github.com/ossf/scorecard/blob/main/docs/checks.md (accessed 2026-12-19).
[^oidc]: GitHub, *OpenID Connect*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/openid-connect (accessed 2026-12-19).
[^oidc-concept]: GitHub, *OpenID Connect*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/openid-connect (accessed 2026-12-19).
[^oidc-how]: GitHub, *Configuring OpenID Connect in cloud providers*, GitHub Docs. https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-cloud-providers (accessed 2026-12-19).
[^oidc-ref]: GitHub, *OpenID Connect reference*, GitHub Docs. https://docs.github.com/en/actions/reference/security/oidc (accessed 2026-12-19).
[^lock]: GitHub, *Workflow dependency lockfiles*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles (accessed 2026-12-19).
[^codescan]: GitHub, *Code scanning*, GitHub Docs. https://docs.github.com/en/code-security/code-scanning/introduction-to-code-scanning/about-code-scanning (accessed 2026-12-19).
[^zizmor]: zizmor project, *zizmor*, GitHub repository. https://github.com/zizmorcore/zizmor (accessed 2026-12-19).
[^trifecta]: Simon Willison, *The lethal trifecta for AI agents: private data, untrusted content, and external communication*, 16 June 2025. https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (accessed 2026-12-19).
[^agency]: OWASP Gen AI Security Project, *LLM06:2025 Excessive Agency*. https://genai.owasp.org/llmrisk/llm062025-excessive-agency/ (accessed 2026-12-19).
[^pushprot]: GitHub, *Push protection*, GitHub Docs. https://docs.github.com/en/code-security/concepts/secret-security/about-push-protection (accessed 2026-12-19).
