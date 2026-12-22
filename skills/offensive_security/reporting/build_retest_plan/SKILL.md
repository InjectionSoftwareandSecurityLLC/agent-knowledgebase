---
name: build_retest_plan
description: >
  Plan the verification of fixes after an authorized security engagement:
  remediation tracking statuses, retest scope, method, rules and deliverable.
  Use when a client reports fixes, asks for a retest, or when setting up
  remediation tracking with a report.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/reporting/retest_and_remediation.md
  - ../../../../wiki/offensive_security/reporting/writing_findings.md
external: []
---

# Build a Retest Plan

**Use this when:** verifying fixes for findings from an engagement. Only against systems you are authorized in writing to test, within the agreed scope and rules of engagement. A retest repeats attack steps on live systems: it needs a fresh written authorization or an amendment, dates, scope, escalation and deconfliction contacts.

## Rules
- A finding is closed when the original steps no longer work, not when a fix is claimed.
- Only the verifier sets Verified fixed, Not fixed, Partially fixed or Not reproducible.
- Retest by repeating the original steps from the original starting access, then agreed variations.
- New targets, techniques or attack paths are a new scope, not a retest.
- Verify the cause as well as the instance: sample sibling assets.
- Risk accepted is a recorded decision with owner, date, reason and review date.
- Evidence is regenerated with the same exhibits and a new date; hash and store as before.

## Steps
1. Build the register from the report: ID, title, rating, status, owner, due date (agree dates by rating).
2. Status set: Open, In remediation, Fix claimed, Verified fixed, Not fixed, Partially fixed, Risk accepted, Not reproducible.
3. When the client claims fixes, collect: what changed, where, when, by whom.
4. Define scope: findings (by severity or all claimed), affected assets plus a sample of siblings, starting access, window, out-of-scope items, contacts.
5. Get the authorization or amendment in writing; confirm deconfliction.
6. Prepare: original steps, evidence baseline, tooling (rebuild from scripts where infrastructure was disposable).
7. Run each original step; then try a trivial variant to defeat the fix. Record outcome and exhibits.
8. Check regressions and that the artifacts-left-behind list is empty.
9. Update statuses with date, evidence and tester; produce an addendum or updated findings table cross-referenced to the first test.
10. Review remaining risk with the owner; set the next review.

## Decisions
- If a fix cannot be tested safely → verify by audit or configuration review; label it that way, not as retested.
- If the fix blocks only the exact original request → Partially fixed; state the variant that still works.
- If the original steps no longer reproduce for unrelated reasons → Not reproducible, with the reason.
- If the client offers a signed statement only → record as claimed, not verified.
- If unsure → grill the maintainer.
