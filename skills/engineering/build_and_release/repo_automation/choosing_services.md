---
sensitivity: public
---

# Choosing Services for Repository Automation

For [repo_automation](SKILL.md). The kinds and questions come from surveys in Matt Pocock's `software-factory`, dated October 2026. **We haven't checked them ourselves.** Products, prices and limits change quickly, so look up the current ones on the makers' own pages before choosing.

One product can fill several slots. A repo on GitHub can do all of it with Issues and Actions, which is the place to start.

| Slot | Kinds | Ask |
|---|---|---|
| **Where requests live** | the code host's own issues · a separate tracker · files in the repo | Who has to file things, and do they have an account? Can a change there start a run? |
| **Code host** | all-in-one (GitHub, GitLab) · part of a company suite · self-hosted (Forgejo, Gitea) | Which events can start a run? Can a bot have its own identity? Are required checks and approvals in this plan? What are the limits on requests? |
| **What starts and tracks runs** | the host's CI · your own server | What stops two runs taking the same item? |
| **Where a run happens** | the CI machine · a rented short-lived sandbox · an agent maker's own cloud · your server, with a fresh container each time | Longest run? How many at once? Charged by what? Is each one clean? What can it reach, and who can see its secrets? |
| **Seeing what happened** | nothing extra (the run's own page) · an agent-tracing service · the logging you already have | Is the run's page enough? If not, how long are records kept, and do they contain private text? |

## Traps to check for
- On GitHub, a push made with the built-in Actions token doesn't start further workflows, so a chain of runs stops without an error. A separate app identity avoids that.
- Required approvals and checks on private repos may need a paid plan.
- Limits on requests are per identity, so many runs sharing one bot share one allowance.
- Some hosted agents read an issue only when it's assigned and miss later comments.
