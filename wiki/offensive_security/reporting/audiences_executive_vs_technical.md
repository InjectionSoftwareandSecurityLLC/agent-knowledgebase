---
title: "Audiences: Executive vs. Technical"
summary: "How to write one engagement for the people who fund and prioritize the fix and the people who make it: what each needs, what to leave out, and how to keep the two versions consistent."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/write_report/SKILL.md
external: []
last_verified: 2026-12-12
---

# Audiences: Executive vs. Technical

> **In short:** Executives decide what gets funded and when; engineers decide how it gets fixed. The same engagement has to be told twice, once as business risk with a few clear decisions, and once as reproducible detail. Both versions must say the same thing about the same facts, and each must be usable without the other.

An engagement produces one body of fact and at least three readers: leadership, the engineers who will make the changes, and the defenders who watch the systems. The standards that describe reports all split the document by reader. PTES defines two major sections "in order to communicate the objectives, methods, and results of the testing conducted to various audiences".[^ptes] OWASP's guide says a report "should appeal to both executive management and technical staff".[^wstg] NIST SP 800-115 adds that "Because a report may have multiple audiences, multiple report formats may be required to ensure that all are appropriately addressed."[^nist]

## What each reader needs

| Reader | Decides | Needs | Does not need |
|---|---|---|---|
| Board, executives | Budget, priority, risk acceptance | The overall result in business terms, the few things that matter, the cost and time to fix | Tool names, payloads, command lines |
| Security leadership | Program direction, staffing, vendor choices | Root causes, systemic themes, how controls performed, a roadmap | Every individual instance |
| Engineers and system owners | How to fix, in what order, with what testing | Reproduction steps, affected assets, exact remediation, how to verify | Narrative about the attack's drama |
| Blue team and responders | Detection and response changes | What was done, when, from where, what was seen and missed | Business-case language |
| Auditors, compliance, risk | Whether obligations are met | Scope, method, ratings with reasoning, evidence of testing | Offensive detail beyond what supports the result |

## The executive version

OWASP's executive-summary guidance is a compact brief: state the objective of the test, describe the business need behind it, describe how the test helped the organization understand its systems, give key findings in a business context such as compliance issues or reputation damage, and offer strategic recommendations "in a non-technical context".[^wstg] It adds: "Focus on the business impact and leave out technical details for now."[^wstg] And on tone: "The summary should be constructive and meaningful. Avoid jargon and negative speculation."[^wstg]

PTES asks for a narrative of overall effectiveness: whether the testers reached the goals set in pre-engagement, which systemic issues were found, and what the potential business impact is.[^ptes] It wants a risk profile explained in terms of the scoring mechanism agreed in pre-engagement, graphics where they help (for example root causes of exploited issues), and a recommendation summary with the general level of effort and a prioritized roadmap.[^ptes]

Writing rules that follow:

- **Lead with the answer.** Did the team achieve the engagement objective? In what time, from what starting access?
- **Three to five themes, not thirty findings.** Group by cause (identity, segmentation, detection, awareness).
- **Each theme gets: what we found, why it matters to the business, what to do, roughly how hard.**
- **Name decisions.** Executives can fund, accept a risk, assign an owner, or set a deadline. Say which you are asking for.
- **Credit what worked.** PTES says countermeasures that were effective should be listed, to help the client tune detection,[^ptes] and the conclusion should support growth of the security program.[^ptes] Praise has to be specific and true.
- **No unexplained jargon.** If a term must stay, define it in one clause.
- **No fear.** Let the evidence be alarming if it is.

## The technical version

The same fact, for the engineer, is a [finding](writing_findings.md) that is reproducible and actionable. OWASP's findings section "should include all the necessary information to understand the vulnerability, replicate it, and resolve it".[^wstg] It also suggests logical grouping (for example external access and internal access) to aid readability.[^wstg]

Writing rules that follow:

- **Exact over general.** Affected assets, versions, settings, paths, with rating and evidence.
- **Remediation that can be assigned.** A setting, an owner role, a verification step.
- **Both instance and cause.** NIST says remediation should address root causes, technical and non-technical.[^nist]
- **Say what is known and what is not.** A finding the tester could not confirm is labelled as such.
- **Cross-reference.** Findings that chain or share a cause point at each other.

## One fact, two renderings

The same underlying finding, abstracted:

```text
Executive theme
  Any employee who can reach the internal network can obtain administrative
  control of core systems in under a day. The cause is that administrative
  credentials are reused across systems and their use is not monitored. Fixing
  this is a medium-sized project (a quarter) and would remove the shortest path
  to the systems the business depends on. Decision requested: name an owner and
  fund it.

Technical finding F-03
  Rating:   Critical (chain of F-03a, F-03b, F-03c; outcome rated)
  Summary:  A local administrator password is identical on all workstations;
            the same account is a member of a server-management group.
  Evidence: Exhibits 7 to 11 (masked).
  Steps:    1. From a standard workstation account... 2. ...
  Fix:      Deploy per-host randomized local-administrator credentials; remove
            the account from the server-management group; alert on its use.
  Verify:   Retest steps 1 to 3 from a fresh workstation; expect failure.
```

Both say the same thing about the same facts. Neither contradicts the rating in the other. Neither needs the other to be understood.

## Keeping the versions consistent

Divergence between summary and findings is how reports lose credibility.

1. **Write findings first**, then derive the summary from them.
2. **One rating table.** Ratings live in one place and are copied, not re-derived. See [risk rating and scoring](risk_rating_and_scoring.md).
3. **Numbers must reconcile.** "Five High findings" in the summary means five High rows in the table.
4. **Read it cold.** Have someone outside the engagement read the executive summary only, then ask what they would do on Monday morning.
5. **Check the claims against evidence.** Every sentence in the executive summary should trace to a finding or to the narrative.

## Delivering to different audiences

- **Different distribution.** The executive version may be shared widely inside the client; the technical version names the weaknesses precisely and has a narrower distribution. TIBER-EU, a European framework for intelligence-led red teaming, applies the same idea: its Test Summary Report "should not contain detailed technical information and findings regarding weaknesses and vulnerabilities", because that level of detail is highly sensitive and for the entity only.[^tiber] (The framework is regional and the cited edition is dated May 2018 and marked as superseded; it is used here as one worked example of splitting detail by audience.)
- **Different formats.** A slide deck or readout for leadership, the full report for engineers, a detection timeline for the blue team. The [debrief](debrief.md) carries the live version.
- **Different timing.** Urgent findings go out before the report (see [writing findings](writing_findings.md)), and the executive summary can be drafted early for a leadership readout while detailed findings are still being finalized.

## Common failures

- A technical report with an executive summary that is only a shorter technical report.
- An executive summary that lists every finding by severity count and nothing else: it measures effort, not risk.
- Scare language in the summary and no evidence in the findings.
- Praise for the blue team in the debrief and none in the report, or the reverse.
- A roadmap sorted by ease rather than by risk.

## Further reading

- [Report structure](report_structure.md): where each version sits in the document.
- [Debrief](debrief.md): the live telling.

## References

[^ptes]: The PTES Team, *Reporting*, The Penetration Testing Execution Standard. https://pentest-standard.readthedocs.io/en/latest/reporting.html (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, section 8.2. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiber]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, May 2018, section 10.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
