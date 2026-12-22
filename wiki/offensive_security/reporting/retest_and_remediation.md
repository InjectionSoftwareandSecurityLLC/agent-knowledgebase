---
title: Retest and Remediation
summary: "How a report becomes fixed systems: remediation tracking, the status a finding moves through, how to verify a fix by repeating the original test, and how to scope a retest."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/build_retest_plan/SKILL.md
external: []
last_verified: 2026-12-12
---

# Retest and Remediation

> **In short:** A finding is closed when someone has shown the weakness no longer works, not when someone says it was fixed. Track each finding through a small set of statuses, verify by repeating the original steps as exactly as possible, and scope the retest by the findings and the changes made, not by a fresh engagement.

A report is a starting point for the client's work. NIST SP 800-115 says this plainly: while identifying and categorizing vulnerabilities is important, "a security test is much more valuable if it also results in a mitigation strategy being developed and implemented."[^nist] Retest and remediation tracking are how the engagement's value is realized, and how the tester learns whether the recommendations were usable.

## The remediation cycle

NIST SP 800-115 outlines four steps for implementing remediation:

1. **Test the remediation.** Test technical changes on systems that replicate the production environment before applying them, which reduces but does not eliminate the risk of an adverse reaction.[^nist]
2. **Coordinate the plan.** The plan of actions and milestones (POA&M) usually proposes changes to systems, networks, policy or process, so it is coordinated through configuration control, and the owner approves actions before they are implemented.[^nist]
3. **Implement and verify.** "Third, mitigation actions are implemented and verified to ensure their appropriate and accurate implementation."[^nist]
4. **Keep the plan current.** Update the POA&M to show what is accomplished, partially accomplished, or pending action by another party.[^nist]

NIST describes a POA&M as the vehicle that ensures vulnerabilities are addressed with "specific, measurable, attainable, realistic, and tangible actions".[^nist] That sets the standard for remediation recommendations in a report: each should be specific enough to become a POA&M line without rewriting.

The TIBER-EU framework for intelligence-led red teaming builds the same loop into its process: the entity agrees a Remediation Plan "including planning for follow-up testing", and the remediation plan is intended to support the business case for improvements.[^tiber] (The cited edition is dated May 2018 and marked superseded; it is used as one worked example.)

## Statuses

Keep the vocabulary small and the transitions explicit. One workable set:

| Status | Meaning | Set by |
|---|---|---|
| Open | Reported, no action confirmed | Report delivery |
| In remediation | Owner assigned, work planned or underway | Client |
| Fix claimed | Client states a fix is deployed | Client |
| Verified fixed | Original steps repeated and the weakness no longer works | Tester (or client auditor) |
| Not fixed | Original steps still work | Tester |
| Partially fixed | Reduced but not removed; state what remains | Tester |
| Risk accepted | Owner decided not to fix, with name, date and reason | Client leadership |
| Not reproducible | Could not repeat the original result, for reasons recorded | Tester |

Rules that keep the register honest: only the verifier sets *Verified fixed*; *Fix claimed* never counts as closed; *Risk accepted* is a recorded decision, not a failure, and carries a review date.

This small checker enforces those transitions. It is a sketch of a tracker's core rule:

<!-- check: run -->
```python
ALLOWED = {
    "open": {"in remediation", "risk accepted"},
    "in remediation": {"fix claimed", "risk accepted"},
    "fix claimed": {"verified fixed", "not fixed", "partially fixed", "not reproducible"},
    "not fixed": {"in remediation", "risk accepted"},
    "partially fixed": {"in remediation", "risk accepted"},
    "not reproducible": {"in remediation", "risk accepted"},
    "risk accepted": {"in remediation"},
    "verified fixed": set(),
}
VERIFIER_ONLY = {"verified fixed", "not fixed", "partially fixed", "not reproducible"}

def move(current, new, by):
    if new not in ALLOWED[current]:
        raise ValueError(f"{current} -> {new} is not allowed")
    if new in VERIFIER_ONLY and by != "tester":
        raise PermissionError(f"only the tester may set '{new}'")
    return new

state = "open"
for new, by in [("in remediation", "client"), ("fix claimed", "client"), ("verified fixed", "tester")]:
    state = move(state, new, by)
    print(state)

try:
    move("fix claimed", "verified fixed", "client")
except PermissionError as e:
    print("refused:", e)
```

<!-- check: output -->
```text
in remediation
fix claimed
verified fixed
refused: only the tester may set 'verified fixed'
```

## Verifying a fix

NIST lists three ways to verify mitigation: auditing the system, retesting it, and holding responsible personnel accountable through documentation.[^nist] A system audit provides technical verification of the changes; retesting validates that mitigation actions were completed.[^nist] The documentation route (a signed statement of actions taken) is cheaper, but NIST warns "there are risks posed by not technically verifying that changes have been implemented."[^nist]

The essential constraint is repeatability: NIST says the test team can verify implementation "only if a mirror copy of the original test is performed".[^nist] That has direct consequences for how the original engagement is run and written:

- **Write reproduction steps for a stranger.** The [finding](writing_findings.md) must carry preconditions and numbered steps, or the retest cannot be an honest repeat.
- **Keep the original evidence and activity log.** The [evidence](evidence_and_artifacts.md) set is the baseline; the retest produces the same exhibits with a new date.
- **Reproducible infrastructure helps.** Disposable, scripted infrastructure, which Casey Erdmann's *Red Team Engineering* describes as the alternative to manual server setups,[^book] makes it far easier to stand up the same tooling for the retest. The `terraform-offsec` repository holds Terraform configurations for offensive tooling.[^tf]
- **Verify the cause, not only the instance.** If the fix was one patched host but the cause was a missing baseline, retest a sample of other hosts too.
- **Try to defeat the fix.** A fix that blocks the exact original request but not a trivial variant is a partial fix. Variation is part of verification; widening into new attack types is a new engagement.
- **Check for regressions and new weaknesses.** NIST notes that, as technology evolves, further vulnerabilities may be uncovered during follow-up tests.[^nist]

## Scoping a retest

A retest is a small, bounded engagement and needs the same paperwork as any other. It runs only with written authorization, within an agreed scope and rules of engagement, and with deconfliction contacts, because it repeats attack steps against live systems.

| Scope item | Typical choice |
|---|---|
| Findings in scope | Those at or above an agreed severity, or all that the client marks "fix claimed" |
| Assets | The affected assets named in each finding, plus a sample of siblings |
| Method | Original steps first, then agreed variations |
| Starting access | The same as in the original test |
| Out of scope | New attack paths, new targets, new techniques (these need a new scope) |
| Window and contacts | New dates, new escalation contacts, since staff may have changed |
| Deliverable | An addendum or updated findings table with status, date, evidence, and tester |

OWASP's reporting guide suggests a pattern for presenting this: for a re-test, add a subsection summarizing the findings of the previous test, the updated status of each previously identified vulnerability, and cross-references with the current test.[^wstg]

### What happens to "fix claimed" findings that cannot be retested

Some fixes cannot be retested safely (data-destructive tests, production-sensitive systems, time-limited access). In that case the verification is an audit or a documented configuration review; record it as such, and do not mark it *Verified fixed* by testing. Say what was and was not done.

## Remediation tracking beyond the retest

The client usually owns the register. Useful practices:

- **Give the client the findings in a format they can import** (a table with ID, title, rating, status, owner, due date) as well as in the report. NIST suggests that findings stored in a spreadsheet or database support historical comparison, and that records kept over time allow trend analysis of vulnerability type, frequency and mean time to remediation.[^nist]
- **Agree due dates by rating** with the client, in terms they can meet.
- **Review accepted risks on a date.** A risk acceptance with no review date becomes permanent without anyone deciding so.
- **Close the loop on cleanup.** The artifacts-left-behind list from the engagement should be confirmed empty (see [evidence and artifacts](evidence_and_artifacts.md)).
- **Report the trend.** The client's year-on-year picture, such as mean time to remediation and recurring root causes, is the long-term value of testing.

## Further reading

- [Writing findings](writing_findings.md): why reproduction steps matter later.
- [Debrief](debrief.md): where remediation priorities are first discussed live.

## References

[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, sections 7.4.2 and 8. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^tiber]: European Central Bank, *TIBER-EU Framework: How to implement the European framework for Threat Intelligence-based Ethical Red Teaming*, May 2018, sections 10.1 and 10.5. https://www.ecb.europa.eu/pub/pdf/other/ecb.tiber_eu_framework.en.pdf (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2, section 3 Findings. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
[^book]: Casey Erdmann, *Red Team Engineering: The Art of Building Offensive Tools and Infrastructure*, No Starch Press, March 2026, product page. https://nostarch.com/red-team (accessed 2026-12-12).
[^tf]: 3ndG4me, *terraform-offsec: Terraform Configurations for Offensive Security tooling*, InjectionSoftwareandSecurityLLC/terraform-offsec, GitHub. https://github.com/InjectionSoftwareandSecurityLLC/terraform-offsec (accessed 2026-12-12).
