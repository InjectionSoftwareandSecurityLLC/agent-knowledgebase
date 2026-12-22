---
name: write_report
description: >
  Assemble the report for an authorized security engagement: structure,
  executive summary, attack narrative, findings, appendices, and handling. Use
  when drafting, reviewing, or restructuring a penetration test or red team
  report for a client.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/reporting/report_structure.md
  - ../../../../wiki/offensive_security/reporting/audiences_executive_vs_technical.md
  - ../../../../wiki/offensive_security/reporting/evidence_and_artifacts.md
external: []
---

# Write a Report

**Use this when:** drafting or reviewing the report for an engagement you were authorized in writing to conduct, within the agreed scope and rules of engagement. Scope: any assessment type (technical, social, physical, combined). Work only in the engagement's own workspace; client data never goes into the knowledgebase.

## Rules
- One report, two readers: executive front half, technical back half. Each must stand alone and agree with the other.
- Findings are written first; the executive summary last.
- Business impact in the summary, no technique. Reproducible detail in the findings.
- State scope, limitations (time, access, ruled-out techniques) and that results are point-in-time.
- Rate every finding by one method, once; scales go in an appendix.
- Mask secrets and personal data in the document. Raw evidence stays in the evidence store.
- Physical and human steps sit in the same attack narrative as technical ones.
- Say what the defenders did well, specifically.
- Treat the report as the most sensitive file of the engagement: encrypted, named recipients, versioned.

## Steps
1. Gather: scope and rules of engagement, objectives and any amendments, activity log, evidence manifest, finding drafts, detection notes.
2. Fix the rating method and scale (use `rate_risk`). Re-rate any finding that does not fit it.
3. Write or finish each finding (use `write_finding`). Group by root cause; cross-reference chains.
4. Write the attack narrative: a dated timeline of the engagement, each step linked to findings and exhibits.
5. Write the detection and response review: what was seen, alerted, and acted on.
6. Write the executive summary: objective, result, three to five themes, decisions requested, effort and order of work.
7. Write the roadmap: prioritized, time-boxed, by risk then effort.
8. Add document control, scope and limitations, methodology, and appendices (rating scales, cleaned tool output, scope documents).
9. Reconcile: counts and ratings match between summary, table and findings; every summary sentence traces to a finding.
10. Cold read: someone who was not on the engagement reads the summary and one finding, and says what they would do next.
11. Deliver encrypted to named recipients; log the delivery. Plan the debrief (`run_debrief`) and any retest (`build_retest_plan`).

## Decisions
- If the client mandates a template → use it; add missing elements as appendices rather than dropping them.
- If findings share a cause → one finding, many affected assets, one root cause.
- If a finding is urgent → notify the agreed contact now; do not wait for the report.
- If the objective changed during testing → record it in the background section with the amendment in an appendix.
- If evidence includes real secrets or personal data → mask in the report, hold the raw under the agreed handling rule, tell the engagement contact.
- If unsure → grill the maintainer.
