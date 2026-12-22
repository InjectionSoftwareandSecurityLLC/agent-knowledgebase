---
title: Debrief
summary: "The live readout after an engagement: who attends, how to run the leadership readout, the technical walkthrough and the blue-team hotwash, how to add a purple-team replay, and what to leave with the client."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/run_debrief/SKILL.md
external: []
last_verified: 2026-12-12
---

# Debrief

> **In short:** The report is read alone; the debrief is understood together. Run it in layers, with leadership first, then the engineers, then the defenders, and use the defenders' session as a replay: what the red team did, what the blue team saw, and what could have been done differently. The goal is learning and decisions, not scoring.

A debrief turns findings into shared understanding and agreed action. Different frameworks describe different shapes of it, so this page takes the common elements: a leadership readout, a technical walkthrough, and a blue-team replay that can include a purple-team element, followed by feedback on the engagement itself.

## Why do it live

A written report cannot answer questions, show the timing of an attack against the timing of an alert, or let two teams work out together why one missed what the other did. The TIBER-EU framework for intelligence-led red teaming makes the replay a required part of its closure phase. Its stated goal is "to learn from the testing experience in collaboration with the RT provider", and in it the blue team and red team provider review the steps both took during the test.[^tiber] (The cited edition is dated May 2018 and marked superseded; it is used here as one documented example of a debrief structure, not as a requirement.)

## The sessions

| Session | Audience | Purpose | Typical length |
|---|---|---|---|
| Leadership readout | Executives, risk owner, security leadership | The result in business terms, the decisions needed | 30 to 60 minutes |
| Technical walkthrough | System owners, engineers, security team | Findings, reproduction, remediation questions | 1 to 2 hours |
| Blue-team replay (hotwash) | SOC, incident responders, detection engineers | Timeline comparison: attacker actions against detections and responses | 2 to 3 hours |
| Purple-team session (optional) | Blue and red together | Try variations, tune detections live | Half day |
| Feedback on the engagement | Client, tester, any third parties | Improve the process | 30 to 60 minutes |

Durations are working estimates, not from the cited sources.

### Leadership readout

Use the executive material from the report (see [audiences](audiences_executive_vs_technical.md)): the objective, whether it was achieved, three to five themes, and the decisions you need. Leave time for questions, and leave with named owners and next dates. PTES's conclusion section advises echoing portions of the overall test and supporting growth of the client's security posture, ending with guidance for a regimen of future testing.[^ptes]

### Technical walkthrough

Walk the findings in priority order, not report order. For each one: what, where, proof, fix, and what the owner needs from you. OWASP says to give enough information that the engineer can act on the report,[^wstg] and this is the place to find out whether you did. Capture every question: each is a gap in the written finding.

### Blue-team replay (hotwash)

This is the session with the most unique value. TIBER-EU's process shows how it is prepared:

1. The red-team report goes to the blue team first.
2. The blue team writes its own report, mapping its actions alongside the red team's. TIBER-EU says "The Blue Team Report should be completed ahead of the replay workshop" to maximize learning.[^tiber]
3. Both then walk the same timeline: the red team states which stages of each scenario it progressed through, and the blue team states what it saw and did.[^tiber]
4. The red team offers its opinion of what else could have been achieved with more time and resources, since "genuine threat actors are not constrained by the time and resource limitations of TIBER-EU".[^tiber]

In a test the blue team did not know about, the attendance matters. TIBER-EU keeps the blue team excluded from preparation and conduct, and during closure says "only the relevant and most appropriate members of the BT should participate in the replay and follow-up".[^tiber]

The [evidence](evidence_and_artifacts.md) behind this session is the activity log. TIBER-EU says all of the red-team provider's actions should be logged for replay with the blue team and as evidence for the report.[^tiber] If the log has gaps, the replay will argue about what happened rather than what to do.

A useful replay table, one row per attacker action:

```text
Time (UTC)  Red action               Telemetry that should exist   Seen?  Alert?  Response?  Gap / fix
09:14       Phishing message opened  Mail gateway, endpoint        yes    no      none       Add rule for ...
09:40       Credential reuse on host Auth logs on 3 hosts          yes    no      none       Centralize, alert on ...
11:05       Lateral movement         Network flow, endpoint        no     -       -          Telemetry missing: ...
```

### Purple-team element

TIBER-EU describes adding "a purple teaming element", in which the blue team and the red team provider "work together to see which other steps could have been taken by the RT provider and how the BT could have responded to those steps".[^tiber] In practice that means taking the table above and, for each gap, trying the action again or a variation while the defenders watch their tools, then tuning detection and response until it is seen. That session is a new activity: it re-runs offensive actions against live systems, so it needs written authorization, an agreed scope, the rules of engagement, and deconfliction contacts like any other test.

## Ground rules that make it work

These are working practices, not drawn from the cited sources.

- **Blameless by design.** The subject is the control and the process, not the analyst who was on shift. Say so in the first minute.
- **Facts before opinions.** Walk the timeline first; judge afterward.
- **Specific praise.** Say exactly what the defenders did well. PTES asks the report to list countermeasures that were effective in resisting the assessment, so the client can tune detection.[^ptes]
- **Name the unknowns.** *We cannot tell from our logs* is a valid statement for either side.
- **End with owners and dates.** A debrief without actions is a conversation.
- **Keep the red team's limits visible.** The test had time, scope and rule constraints a real adversary would not, so say what the result does not prove.
- **Protect sensitive detail.** The room's attendance should match the sensitivity of what is shown. The technical walkthrough contains the weaknesses in precise form; do not screen-share it to a wider audience than the report's distribution.

## Feedback on the process

TIBER-EU ends with a 360-degree feedback meeting where all parties feedback on each other and the process. Its topics are: which activities and deliverables progressed well, which could have been improved, which aspects of the process worked well, which could be improved, and any other feedback.[^tiber] This is cheap and improves the next engagement. Ask the same questions of the client and of your own team.

## Immediate notification versus the debrief

A critical finding that would be dangerous to leave open is not saved for the debrief. NIST SP 800-115 says assessors should immediately notify the person identified in the assessment plan or rules of engagement when, for example, they gain administrator rights on a critical system.[^nist] The debrief later covers how it was found and fixed.

## What to leave behind

- the final report and the findings table in an importable format ([retest and remediation](retest_and_remediation.md));
- the replay table with owners and due dates;
- the artifacts-left-behind list with a request for removal confirmation;
- the agreed date and scope for the retest, if one is planned;
- a named contact for questions.

## Further reading

- [Report structure](report_structure.md): the detection and response review that feeds the replay.
- [Retest and remediation](retest_and_remediation.md): what follows the debrief.
- [Evidence and artifacts](evidence_and_artifacts.md): the log the replay depends on.

## References

[^tiber]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, May 2018, sections 5.3, 9 and 10.2 to 10.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^ptes]: The PTES Team, *Reporting*, The Penetration Testing Execution Standard, sections Countermeasure Effectiveness and Conclusion. https://pentest-standard.readthedocs.io/en/latest/reporting.html (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2, section 3 Findings. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, section 7.3. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
