---
name: rate_risk
description: >
  Rate the severity of a finding from an authorized security engagement using
  CVSS, a likelihood-times-impact model, or the client's scheme, and document
  it. Use when assigning ratings to findings or choosing a rating method for a
  report.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/reporting/risk_rating_and_scoring.md
external: []
---

# Rate Risk

**Use this when:** rating findings from an engagement you were authorized in writing to conduct. Scope: severity of findings in a report. Method-neutral and standard-neutral.

## Rules
- Pick one method for the whole report before rating; use the client's scheme if they mandate one.
- Severity is not risk: a base-only CVSS score is severity. Add environment and threat context, or use a likelihood-times-impact model for risk.
- Label CVSS with its nomenclature (CVSS-B, BE, BT, BTE) and give the vector, never the bare number.
- Prefer business impact over technical impact when you have it, and get it from the client; record the source of each assumption.
- Rate chains by outcome; list component ratings separately.
- Rate the worst realistic case and state it.
- Effort to fix is its own column; it never changes the rating.
- Document the scale and the inputs in an appendix.
- A client re-rating is recorded beside yours, with reason.

## Steps
1. Identify the risk: threat agent, attack, weakness, business impact.
2. Choose the method:
   - Product or service defect with an identifier, or CVSS asked for → CVSS with environmental context.
   - Application or business-process finding → likelihood (threat-agent and vulnerability factors) times impact (technical and business factors), each 0 to 9, averaged to low, medium, high, then the matrix.
   - People or physical finding → likelihood times impact with a custom scale agreed with the client.
3. Score the inputs; write the one-line reason for each non-obvious input.
4. Combine to a rating. Check technical impact against business impact; if they disagree, use business impact and say why.
5. Sanity check: rank all findings; does the order match how the client would fix them?
6. Record the method, vector or factors and worst-case assumption in the finding; put the scale in the appendix.

## Decisions
- If no business information exists → rate on technical impact, say so, and ask the client for context.
- If CVSS gives an odd result for a process or physical finding → use likelihood times impact instead of forcing a vector.
- If two findings disagree on method → re-rate one; never mix schemes silently.
- If the client disputes a rating → record both, with reasons and the decision owner.
- If unsure → grill the maintainer.
