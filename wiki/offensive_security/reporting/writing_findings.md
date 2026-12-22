---
title: Writing Findings
summary: "What one good finding contains: title, rating, affected assets, evidence, reproduction steps, impact and remediation, and how to write it so an engineer can act on it without calling you."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/write_finding/SKILL.md
external: []
last_verified: 2026-12-12
---

# Writing Findings

> **In short:** A finding is a self-contained work order. Someone who was not on the engagement should be able to read it, understand what is wrong and why it matters, reproduce it, and fix it. That takes a precise title, a defended rating, honest evidence, numbered steps with preconditions, a stated impact, and remediation aimed at the cause.

The findings section is the one most people actually act on. OWASP's reporting guidance describes it as the part aimed at the technical team, which "should include all the necessary information to understand the vulnerability, replicate it, and resolve it".[^wstg] Its closing rule is to ensure descriptions provide enough information for the engineer to take action.[^wstg]

## The parts of a finding

OWASP's guide lists what each detailed finding should carry: a reference ID usable in communication and cross-references, a title, likelihood or exploitability factors, the impact, the risk, a description of what the vulnerability is and how to exploit it, remediation steps, and additional resources.[^wstg] Combine that with PTES's technical-report items (level of access granted, escalation path, mitigating and compensating controls)[^ptes] and you get this template:

```text
ID            F-07
Title         <the weakness, in the affected thing's own terms>
Rating        <Critical|High|Medium|Low|Info> by <method>; vector or factors in appendix
Status        Open | Fix claimed | Verified fixed | Accepted | Not fixed
Affected      <asset names, URLs, rooms, roles, processes; never real secrets>
Summary       Two sentences: what is wrong, what an attacker gets.
Preconditions Network position, role, access, timing, physical presence.
Evidence      <numbered, masked exhibits: see evidence_and_artifacts>
Steps         1. ... 2. ... (what was done, by whom, in what order)
Impact        What the evidence showed, then what it plausibly allows.
Root cause    The process or design cause, not only the instance.
Remediation   Short-term fix, long-term fix, compensating control.
Detection     Was it seen? By what? What would catch it?
References    CWE, vendor note, standard, internal policy.
```

The rest of this page works through each field.

### Title

Name the weakness and the place, not the technique alone: *Domain users can read the deployment account's password from a shared script* tells the reader what to look for; *Credential exposure* does not. A person scanning a table of 30 findings should be able to tell them apart.

### Rating

Give the rating, the method, and the reason, with the full inputs in an appendix. Methods and their limits are in [risk rating and scoring](risk_rating_and_scoring.md). If the finding is an exploit chain, rate the outcome and list the component ratings.

### Summary

Two sentences. The first says what is wrong. The second says what the attacker gains. If an executive reads only this field of each finding, they should still get the point.

### Preconditions

Reproduction fails most often because the reader did not have the same starting position. State what the tester had: network position, account type, any prior finding this one depended on, physical access, timing windows. 3ndG4me's published vulnerability write-ups do this explicitly: the Liferay stored-XSS report lists the conditions that must hold before it numbers its steps to reproduce.[^liferay]

### Evidence

Evidence proves the finding is real and shows what it reached. Capture it as described in [evidence and artifacts](evidence_and_artifacts.md): numbered exhibits, each tied to a step, masked where sensitive. OWASP's guide is specific that any possibly-sensitive data in a finding "should be masked, for example, passwords, personal information, or credit card details".[^wstg]

### Steps

Numbered, one action per step, with exact locations (menu path, URL pattern, command class) but without live secrets. Write them so the client's engineer, using their own test account, can reproduce the issue to confirm a later fix. The same reasoning drives [retesting](retest_and_remediation.md): a step list that cannot be re-run cannot verify a fix.

His public write-ups are a useful model for the shape: a summary, the affected product and verified version, the details, a proof of concept, a mitigation, and a dated timeline of what happened between discoverer and vendor.[^adtran] Client work drops the vendor timeline and adds rating, status and evidence exhibits.

### Impact

State what was demonstrated, then what it plausibly allows, and keep the two apart. PTES emphasizes tying exploitation to *actual* impact on the client, evidenced by items such as the escalation path, the value of information reached and the ability for persistence or exfiltration.[^ptes] *Read access to the payroll share, shown in Exhibit 4* is a demonstrated impact. *Could lead to full compromise* is speculation unless you show the path. If it is speculation, say so, or leave it out.

### Root cause

NIST SP 800-115 says identifying the root cause is key to improving the organization's overall security posture, because a root cause can often be traced to program-level weaknesses.[^nist] PTES goes further: "Root Cause is never a patch".[^ptes] Write both: the instance (one host, one form, one door) and the cause behind it (no baseline, no review, no training). Findings that share a cause should reference each other.

### Remediation

NIST says mitigation recommendations, including the root-cause analysis, "should be developed for each finding", and may be technical (apply a patch) or non-technical (update the patch management process).[^nist] Good remediation text:

- gives a **short-term fix** that removes the exposure and a **long-term fix** that removes the cause;
- offers a **compensating control** when the real fix is slow, which PTES also asks for;[^ptes]
- names the *what*, not just the *why*: the setting, the policy, the control;
- says how the client will know it worked, so a [retest](retest_and_remediation.md) can use the same words;
- stays within what the client can do. Advice that cannot be actioned is noise.

### Detection

A red-team finding is also a detection finding. Did any control alert, and did anyone respond? PTES's countermeasure-effectiveness section covers firewalls and WAFs, human detection, DLP, logging, and the response that followed.[^ptes] Put the detection note on each finding so the blue team can find it without reading the whole report; roll it up for the [debrief](debrief.md).

## Common failures

| Failure | Why it hurts | Fix |
|---|---|---|
| Scanner output pasted as a finding | OWASP says to clean tool output, not dump it;[^wstg] NIST warns scanners can have a high false-positive rate and that assessors should "not simply accept the risk levels assigned by vulnerability scanners"[^nist] | Confirm manually; cite the tool only as an aid |
| Title is the technique, not the weakness | Engineers cannot triage it | Name the weakness and the place |
| Impact is hypothetical | Reader discounts the whole report | Separate demonstrated from possible |
| Remediation is *apply best practices* | Nothing to do on Monday | Give the setting, the owner, the check |
| One finding per instance | 40 findings for one cause | One finding, many affected assets, one root cause |
| Credentials or personal data in screenshots | The report becomes the leak | Mask, then verify masking |
| Rating differs from the executive summary | Trust drops | Rate once, in one place |

## Immediate notification

Not every finding waits for the report. NIST SP 800-115 says that when a test exploits a vulnerability allowing administrator rights on a critical system, assessors should "immediately notify the person identified in the assessment plan or ROE".[^nist] Decide in the rules of engagement what counts as critical-and-urgent, who gets the call, and how it is logged.

## Further reading

- [Evidence and artifacts](evidence_and_artifacts.md): capture and masking.
- [Report structure](report_structure.md): where findings sit.
- [Retest and remediation](retest_and_remediation.md): what happens to a finding after delivery.

## References

[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2, section 3 Findings. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
[^ptes]: The PTES Team, *Reporting*, The Penetration Testing Execution Standard. https://pentest-standard.readthedocs.io/en/latest/reporting.html (accessed 2026-12-12).
[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, sections 4.3, 7.3, 7.4 and 8.1. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^liferay]: 3ndG4me, *Authenticated Stored XSS in LifeRay 7.2.1 GA2 via MyAccountPortlet executed by Search Results*, report version 4.0, public repository README. https://raw.githubusercontent.com/3ndG4me/liferay-xss-7.2.1GA2-poc-report-CVE-2020-7934/master/README.md (accessed 2026-12-12).
[^adtran]: 3ndG4me, *CVE-2021-25681 - AdTran Personal Phone Manager DNS Exfiltration*, public repository. https://raw.githubusercontent.com/3ndG4me/AdTran-Personal-Phone-Manager-Vulns/main/CVE-2021-25681.md (accessed 2026-12-12).
