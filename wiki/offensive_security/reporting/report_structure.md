---
title: Report Structure
summary: "How an authorized assessment report is laid out: executive summary, scope and methodology, findings, the attack narrative, and appendices, and what each part is for."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/write_report/SKILL.md
external: []
last_verified: 2026-12-12
---

# Report Structure

> **In short:** A report has one job: get an organization to fix what the engagement found. Give it a front half for the people who fund and prioritize the fix (executive summary, risk profile, roadmap) and a back half for the people who make it (scope, methodology, findings, attack path, evidence), then put reference material in appendices.

The technical work of an engagement is only half the product. OWASP's reporting guidance says: "A report should be easy to understand and should highlight all the risks found during the assessment phase."[^wstg] The testing standards differ on details but agree on the shape. PTES splits a report into two major sections, an executive summary and a technical report;[^ptes] OWASP's guide uses an introduction, an executive summary, findings and appendices.[^wstg] The layout below merges them.

This article is about the container. The pieces inside it have their own pages: [writing one finding](writing_findings.md), [rating risk](risk_rating_and_scoring.md), [evidence](evidence_and_artifacts.md), and [writing for each reader](audiences_executive_vs_technical.md).

## A layout that works

| Part | Reader | What it must do |
|---|---|---|
| Document control | Everyone | Version table, distribution, classification, handling instructions |
| Executive summary | Leadership | Objective, overall result, the few findings that matter, what to do first |
| Scope, rules and limitations | Everyone | What was tested, what was not, and why the results mean what they mean |
| Methodology | Technical and audit | How testing was done and how risk was rated |
| Findings summary | Both | One table: ID, title, risk, status |
| Attack narrative | Both | The story of the engagement, in order |
| Detailed findings | Engineers | One entry per finding: enough to reproduce and fix |
| Detection and response review | Blue team, leadership | What the defence saw, missed and did |
| Roadmap | Leadership | Prioritized, time-boxed remediation plan |
| Appendices | Reference | Rating scales, tool output, test checklist, scope amendments |

None of this is mandatory. OWASP's own guide says it offers only suggestions about one possible approach, not strict rules, and tells the writer to ask whether each recommendation would improve the report.[^wstg]

## Executive summary

PTES says the executive summary communicates the goals of the test and its high-level findings to those in charge of oversight and strategic vision of the security program, and to members of the organization the identified threats could affect.[^ptes] Its suggested sections are background, overall posture, risk ranking, general findings, a recommendation summary and a strategic roadmap.[^ptes]

Two points from the standards shape how it is written:

- **Business impact, not technique.** OWASP's guide says to focus on business impact in the summary: "Focus on the business impact and leave out technical details for now."[^wstg] It should also be constructive: "Avoid jargon and negative speculation."[^wstg]
- **Systemic over symptomatic.** PTES's *Overall Posture* part contrasts a systemic issue (a lacking patch management process) with a symptomatic one (one missing patch on one host).[^ptes] A summary that lists symptoms invites the client to fix hosts; one that names the systemic cause invites them to fix the process.

Changed objectives belong here too. PTES says that if objectives changed during testing, every change is listed in the background section and the letter of amendment is included in the appendix.[^ptes]

## Scope, rules and limitations

PTES's technical introduction is an inventory: personnel on both sides, contacts, assets, objectives, scope, strength of the test, approach and grading structure.[^ptes] OWASP adds a limitations list: out-of-bounds areas, broken functionality, lack of cooperation, lack of time, and lack of access or credentials.[^wstg]

Limitations matter more in a red-team report than in a scanner report. A result of *no path to the crown jewels found* means little without saying how long the team had, what access it began with, and which techniques were ruled out. OWASP's sample disclaimer makes the same point in general terms: the test is a point-in-time assessment, so the environment may have changed since, and the report does not guarantee that every issue was found.[^wstg]

## Methodology

State how testing was done and how risk was rated, briefly, in the body; put the scales in an appendix. OWASP's guide asks the writer to detail the rating values used in an appendix so the reader can see how each score was determined.[^wstg] The rating choices themselves are in [risk rating and scoring](risk_rating_and_scoring.md).

NIST SP 800-115 says that during the discovery and attack phases written logs are usually kept and periodic reports are made, and that at the conclusion of a penetration test a report is generally developed to describe identified vulnerabilities, present a risk rating, and give guidance on how to mitigate them.[^nist] Those logs are why the narrative below can be accurate.

## Findings and the attack narrative

A flat list of findings answers *what is wrong*. A red-team engagement also needs to answer *how far did it go*. Keep both:

1. **Findings summary table** up front, then **detailed findings** (see [writing findings](writing_findings.md)).
2. **Attack narrative**: the engagement as a timeline, each step linked to the findings it used. PTES's exploitation section is a template for what to record: an exploitation timeline, targets selected, activities, targets that could and could not be exploited, and the level of access granted and the escalation path.[^ptes] For phishing, client-side and browser-side attacks it asks for the same: timeline and details, targets identified, success/fail ratio, and level of access granted.[^ptes]
3. **Impact.** PTES says the connection to actual impact is one of the most critical items in testing: the post-exploitation section ties exploitation to real business risk with evidence such as the escalation path, the value of information reached, and access to core business systems.[^ptes]

Physical and social steps belong in the same narrative as technical ones. A tailgating entry that put a device on a network is a step in the path, not a side note.

## Detection and response review

PTES asks for a countermeasure-effectiveness section covering active and passive countermeasures, detection capability (including human detection and logging) and any incident response triggered, and notes that listing the countermeasures that were effective helps the client tune detection systems.[^ptes] Its general-findings guidance suggests metrics of the form *we ran x attacks and the IPS blocked y*.[^ptes] This section feeds the [debrief](debrief.md).

## Root cause and roadmap

NIST SP 800-115 says that identifying the root cause of vulnerabilities is key to improving the organization's overall security posture, and lists common root causes: patch management, threat management, missing security baselines, poor integration of security into the development life cycle, architecture weaknesses, inadequate incident response, inadequate training, and lack of policy or enforcement.[^nist] It says mitigation recommendations, including the outcome of root cause analysis, "should be developed for each finding", and may be technical or non-technical.[^nist] PTES makes the same point more bluntly: "Root Cause is never a patch".[^ptes]

The roadmap turns the findings into time-boxed work. PTES says it should be a prioritized plan weighed against business objectives and potential impact, broken into predefined time or objective-based goals.[^ptes]

## Appendices

Typical contents: rating scales, the full test checklist, cleaned tool output, scope documents and amendments, and a glossary. OWASP's guide has one blunt rule for tool output: "Make sure to clean the output and not just dump it."[^wstg] Evidence handling is covered in [evidence and artifacts](evidence_and_artifacts.md).

## Handling the report itself

The report is a roadmap to the client's weaknesses. OWASP's guide advises that, whoever the audience, the report be secured and encrypted so that only the receiving party can use it.[^wstg] NIST's data-handling guidance says the same of all assessment data: in an adversary's hands it "would provide a blueprint and roadmap for exploiting" the organization's systems, so storage, transmission, retention and destruction belong in the assessment plan or rules of engagement.[^nist]

## Drafting order that saves rework

This order is working practice, not drawn from the cited sources.

1. Write the findings first, as the engagement runs.
2. Build the attack narrative from the activity log and the findings.
3. Write the executive summary last, from the narrative.
4. Rate risk consistently across all findings before anyone reads the summary.
5. Have someone who did not do the work read the executive summary and one finding cold.

## Further reading

- [Audiences: executive and technical](audiences_executive_vs_technical.md): the same engagement written for each reader.
- [Retest and remediation](retest_and_remediation.md): what the report becomes after delivery.
- The PTES reporting page, for its full lists of executive and technical sections.[^ptes]

## References

[^ptes]: The PTES Team, *Reporting*, The Penetration Testing Execution Standard. https://pentest-standard.readthedocs.io/en/latest/reporting.html (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, sections 5.2.1, 7.3, 7.4 and 8. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
