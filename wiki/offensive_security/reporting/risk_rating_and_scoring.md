---
title: Risk Rating and Scoring
summary: "How findings get a severity: CVSS, likelihood times impact, and business risk, what each one measures, and where each one misleads a reader."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/rate_risk/SKILL.md
external: []
last_verified: 2026-12-12
---

# Risk Rating and Scoring

> **In short:** A severity label sorts a finding so the client fixes the right things first. CVSS scores the vulnerability, a likelihood-times-impact model scores the risk to a particular business, and neither is complete alone. Pick one method up front, say which, show the inputs, and let business impact outrank technical impact when you have it.

Every finding needs a rating, and the rating is where reports most often lose trust. A "Critical" that the client's own staff judge to be a nuisance, or a "Low" that hides a path to their most important data, sends the remediation budget the wrong way. OWASP's rating guide says a system for rating risks "will save time and eliminate arguing about priorities".[^rrm]

This page is method-neutral and standard-neutral: it covers what the common approaches measure so you can choose and explain one. How to apply it to a single finding is in [writing findings](writing_findings.md).

## Severity is not risk

The first distinction is the one the standards make themselves. The CVSS v4.0 user guide says Base scores "should not be used alone to assess risk": they measure the severity of a vulnerability, independent of threat or of the environment it sits in.[^cvssug] Risk needs a threat, a vulnerability and a consequence for something that matters.

The OWASP method reflects this: its starting model is "Risk = Likelihood * Impact".[^rrm] And OWASP's page makes the business context point itself: a vulnerability that is critical to one organization may not matter much to another, so the framework is meant to be customized.[^rrm]

## CVSS

CVSS is an open framework from FIRST for communicating the characteristics and severity of vulnerabilities. Version 4.0 has four metric groups: Base, Threat, Environmental and Supplemental. Base metrics are the intrinsic qualities that stay constant; Threat metrics change over time; Environmental metrics are specific to the user's environment; Supplemental metrics do not change the score.[^cvss4]

What to know when using it in a report:

- **Say which score it is.** The specification says a numerical score's meaning depends on the metrics used, so scores should be labeled with the nomenclature: CVSS-B (Base), CVSS-BE, CVSS-BT, CVSS-BTE.[^cvss4] A bare "9.8" is ambiguous.
- **Publish the vector, not just the number.** FIRST requires that anyone publishing CVSS data provides both the score and the vector string "so others can understand how the score was derived".[^cvss4]
- **Base-only is the default but not the best.** Assessing Threat and Environmental metrics is not required, "but is highly recommended for more meaningful results".[^cvss4] Public databases typically provide only Base scores; applying Environmental and Threat metrics is the job of the consumer, which for an engagement is you and the client.[^cvss4]
- **Labels are optional.** The qualitative bands (None 0.0, Low 0.1 to 3.9, Medium 4.0 to 6.9, High 7.0 to 8.9, Critical 9.0 to 10.0) are explicitly optional.[^cvss4]
- **It scores vulnerabilities, not chains.** CVSS assumes the attacker has perfect knowledge of the vulnerability and ignores how it was found.[^cvss4] A red-team finding is often a *chain* of individually modest issues (a weak process, a reused credential, a flat network) that together reach something critical. NIST SP 800-115 makes the same observation about scanners: several low-risk vulnerabilities can present a higher risk when combined, and a tool that rates each one low may leave the assessor falsely confident.[^nist] Rate the chain on its outcome and show the component scores separately.

CVSS is a good fit when the finding is a defect in a product or service that has its own identifier, when the client asks for it, or when a scanner-driven program needs a comparable number. It is a poor fit for findings such as *help desk resets passwords without verification* or *badge readers can be bypassed*, which have no vector in any meaningful sense. OWASP's guide notes that on some engagements a CVSS score is required, and otherwise "sometimes it is good to have, and other times it just adds complexity to the report".[^wstg]

## Likelihood times impact

The OWASP Risk Rating Methodology is a worked example of the classic model. It has six steps: identify a risk, estimate likelihood, estimate impact, determine severity, decide what to fix, and customize the model.[^rrm]

**Likelihood factors** are split into threat-agent factors (skill level, motive, opportunity, size of the group) and vulnerability factors (ease of discovery, ease of exploit, awareness, intrusion detection), each scored 0 to 9.[^rrm] **Impact** is split into technical impact (loss of confidentiality, integrity, availability, accountability) and business impact (financial damage, reputation damage, non-compliance, privacy violation).[^rrm] Averages are mapped to Low (0 to under 3), Medium (3 to under 6) and High (6 to 9), then combined in a three-by-three matrix.[^rrm]

The example on OWASP's page is worth reproducing, because it shows why business context matters. Likelihood averages 4.375 (medium), technical impact 7.25 (high) and business impact 2.25 (low). Technical impact alone gives a high severity; business impact gives a low one.[^rrm] This script checks that arithmetic and applies the matrix:

<!-- check: run -->
```python
def level(score):
    return "LOW" if score < 3 else "MEDIUM" if score < 6 else "HIGH"

# Severity matrix: (likelihood, impact) -> overall severity.
MATRIX = {
    ("LOW", "LOW"): "Note",     ("MEDIUM", "LOW"): "Low",       ("HIGH", "LOW"): "Medium",
    ("LOW", "MEDIUM"): "Low",   ("MEDIUM", "MEDIUM"): "Medium", ("HIGH", "MEDIUM"): "High",
    ("LOW", "HIGH"): "Medium",  ("MEDIUM", "HIGH"): "High",     ("HIGH", "HIGH"): "Critical",
}

def mean(values):
    return sum(values) / len(values)

likelihood = mean([5, 2, 7, 1, 3, 6, 9, 2])   # threat agent + vulnerability factors
technical = mean([9, 7, 5, 8])                # C, I, A, accountability
business = mean([1, 2, 1, 5])                 # financial, reputation, compliance, privacy

print(likelihood, level(likelihood))
print(technical, level(technical))
print(business, level(business))
print("technical view:", MATRIX[(level(likelihood), level(technical))])
print("business view: ", MATRIX[(level(likelihood), level(business))])
```

<!-- check: output -->
```text
4.375 MEDIUM
7.25 HIGH
2.25 LOW
technical view: High
business view:  Low
```

OWASP's conclusion from the same example: if you have good business impact information, use it instead of technical impact; if you have none, technical impact is the next best thing.[^rrm] It also says the 0 to 9 values are rough, that there is "quite a lot of uncertainty in these estimates", and that the factors exist to help the tester arrive at a sensible result, not a precise one.[^rrm]

## Business risk

Business impact is where a rating becomes a decision. OWASP says "the business impact is more important", but that you may not have the information to estimate it, in which case you should provide the technical detail so the right business representative can decide.[^rrm] If you are aiming at an executive audience, support risks with business impact.[^rrm]

PTES takes the same approach in its risk section: combine the technical results with information criticality, corporate valuation and business impact from the pre-engagement phase, and estimate incident frequency (threat capability, controls strength, level of skill and access required) and loss magnitude (primary and secondary loss).[^ptes] It names FAIR, DREAD and custom rankings as inputs to consolidate into environmental scores.[^ptes]

Practically, get business impact from the client rather than inventing it: their asset classification, their list of critical functions, and the crown-jewel targets agreed during scoping. Record the source of every impact assumption so the client can correct it.

## Choosing and documenting a method

| Situation | Reasonable choice | Watch for |
|---|---|---|
| Product or service defect, client or vendor will track it | CVSS (Base plus Environmental where possible), vector shown | Chains and process findings have no honest vector |
| Application-security engagement with a business owner | Likelihood times impact with business factors | Averaging hides one extreme factor |
| Red-team objective achieved through a chain | Rate the chain by outcome; list component ratings | Rating each link separately understates the whole |
| People and process findings (social, physical) | Likelihood times impact with a custom scale | Inventing precision |
| Client mandates a scheme | Their scheme, with your notes on any mismatch | Silent translation between schemes |

OWASP's guide for customizing the model: add or change factors for the organization, customize the option scores by comparing the model's ratings with those from a team of experts, and weight the factors that matter more.[^rrm] Its page also carries a disclaimer that the model has been debated, especially its weighting of threat-agent skill, and lists alternatives such as NIST SP 800-30.[^rrm] So treat it as a worked example of the idea, not as the only correct scale.

## Rules that keep ratings honest

- **Rate once, by one method, before drafting the summary.** Re-rating after the executive summary exists is how reports end up inconsistent.
- **Document the scale in an appendix.** OWASP's reporting guide asks for the values used to be detailed so the reader understands how each was determined.[^wstg]
- **Rate the worst realistic case, then state it.** OWASP says that where several attackers or impacts are possible it is generally best to use the worst case.[^rrm] Say what that case is.
- **Do not let ease of fixing change the rating.** OWASP's advice for ordering work is that the most severe risks come first, even if lesser ones are easy or cheap to fix.[^rrm] Put "effort" in its own column.
- **Show your disagreements.** If the client re-rates a finding, record both ratings and the reason. An accepted risk is a decision, not a correction.
- **Do not inflate informational findings.** An observation with no demonstrated path is an observation.

## Further reading

- [Writing findings](writing_findings.md): where the rating goes in a finding.
- [Audiences: executive and technical](audiences_executive_vs_technical.md): how to present the same rating to each reader.
- The CVSS v4.0 user guide, for the rationale behind the severity-versus-risk distinction.[^cvssug]

## References

[^rrm]: Jeff Williams, *OWASP Risk Rating Methodology*, OWASP Foundation. https://owasp.org/www-community/OWASP_Risk_Rating_Methodology (accessed 2026-12-12).
[^cvss4]: FIRST.Org, Inc., *Common Vulnerability Scoring System version 4.0: Specification Document*, version 1.2. https://www.first.org/cvss/v4-0/specification-document (accessed 2026-12-12).
[^cvssug]: FIRST.Org, Inc., *CVSS v4.0 User Guide*, section on CVSS Base Score measuring severity, not risk. https://www.first.org/cvss/v4-0/user-guide (accessed 2026-12-12).
[^ptes]: The PTES Team, *Reporting*, The Penetration Testing Execution Standard, sections Risk Ranking/Profile and Risk/Exposure. https://pentest-standard.readthedocs.io/en/latest/reporting.html (accessed 2026-12-12).
[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, section 4.3. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
