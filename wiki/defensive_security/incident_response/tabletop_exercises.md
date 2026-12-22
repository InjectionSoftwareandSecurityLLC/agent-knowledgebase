---
title: Incident Response Tabletop Exercises
summary: "How a small SaaS team designs and runs a 60-to-90-minute cybersecurity tabletop exercise: using CISA Tabletop Exercise Packages (CTEPs) and NIST SP 800-84 structure, four realistic SaaS scenarios, timed injects, hotwash debriefs, After-Action Reports, and Backdoors & Breaches as a training alternative."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/run_tabletop_exercise/SKILL.md
external: []
last_verified: "2026-12-21"
---

# Incident Response Tabletop Exercises

> **In short:** A tabletop exercise tests your incident plan, contact lists, and decision-making in 60 to 90 minutes without touching production. Pick one realistic scenario (ransomware, a leaked key, a compromised admin, or a vendor breach), adapt a free CISA Tabletop Exercise Package (CTEP), introduce three or four timed injects, debrief immediately in a hotwash, and turn every gap into a tracked item in an After-Action Report.

Finding out during a real compromise that nobody knows your cyber insurer's phone number, that your out-of-band channel uses the same SSO you just locked, or that CloudTrail retention expired turns a bad morning into a week-long crisis. Tabletop exercises uncover those gaps cheaply. NIST SP 800-84 describes tabletop exercises as facilitated discussions where a facilitator walks participants through a scenario using discussion questions and periodic injects while a data collector records observations for an after-action report.[^nist84] The goal is to test the plan and coordination, not to embarrass individuals.

## Starting templates and tools

You do not need to invent an exercise pack from scratch:

- **CISA Tabletop Exercise Packages (CTEPs):** Free, customizable packages maintained by CISA covering ransomware, phishing, insider threats, and more.[^ctep] Each package provides template objectives, scenarios, discussion questions, role descriptions for planners, facilitators/evaluators, and participants, plus invitation, slide deck, feedback form, and After Action Report templates.[^ctep]
- **NIST SP 800-84:** Provides the standard exercise lifecycle—planning, conduct, hotwash debrief, and After-Action Report—and points to NIST SP 800-61 for scenario ideas.[^nist84]
- **Backdoors & Breaches (Black Hills Information Security):** An optional card game available free online and as a physical deck.[^bnb] In its Classic cooperative mode, an Incident Captain secretly picks a four-card attack kill chain while defenders use detection cards and dice rolls to uncover what happened.[^bnb] It is useful for building intuition and team rapport in a lunch-and-learn, whereas a CTEP or custom scenario is better for testing your actual runbooks, contacts, and legal clocks.

## Four scenarios sized for a small SaaS

Rotate through one scenario per quarter, lasting 60 to 90 minutes:

| Scenario | Primary runbooks tested | Realistic injects to add |
|---|---|---|
| **Ransomware or destructive extortion** | [respond_to_security_incident](../../../skills/defensive_security/incident_response/respond_to_security_incident/SKILL.md), [notify_breach](../../../skills/defensive_security/incident_response/notify_breach/SKILL.md) | Attacker claims to hold a database dump; primary backup credentials were stored on the compromised host; a major enterprise customer emails asking if they are affected |
| **Leaked production or cloud key** | [respond_to_account_compromise](../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md) | Key was pushed to a public fork 36 hours ago; CloudTrail shows API calls from an unfamiliar region; rotating the key breaks a webhook integration |
| **Compromised founder or IdP admin** | [respond_to_account_compromise](../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md), [collect_forensic_evidence](../../../skills/defensive_security/incident_response/collect_forensic_evidence/SKILL.md) | Attacker added a new MFA device and an OAuth app; your team chat uses the same compromised IdP; you need an out-of-band channel |
| **Critical vendor or supply-chain breach** | [respond_to_security_incident](../../../skills/defensive_security/incident_response/respond_to_security_incident/SKILL.md), [notify_breach](../../../skills/defensive_security/incident_response/notify_breach/SKILL.md) | A CI action or auth vendor discloses active compromise; you must verify whether your builds or customer tokens were exposed within a 48-hour DPA window |

## Roles and how a session runs

Even a two- or three-person team needs clear hats during the hour:

1. **Facilitator:** Presents the initial scenario, enforces ground rules (assume *today's* real tools and logs—no wishing for logging you have not built yet), watches the clock, and delivers **injects** (pre-scripted complications that test specific assumptions).[^nist84]
2. **Scribe (data collector):** Does not lead the response; records what was decided, which tool or contact was missing, and exact timestamps of gaps for the After-Action Report.[^nist84]
3. **Participants:** Act in their real incident roles—Incident Commander, technical/infrastructure responder, and customer/legal communications lead.

Follow a predictable agenda:

1. **Kickoff (5–10 minutes):** State objectives, scope, and ground rules—no fault, test the current plan honestly.[^nist84]
2. **Scenario and injects (40–55 minutes):** Walk through the opening facts, let the team decide first actions (who declares, where you talk, what evidence you preserve first), and drop an inject whenever discussion stalls or finishes a phase.
3. **Hotwash (10–15 minutes):** Immediately after stopping the clock, ask participants where they excelled, where they need training, and which parts of the plan must change while memories are fresh.[^nist84]

## Turning gaps into an After-Action Report

NIST SP 800-84 notes that the After-Action Report (AAR) captures exercise background, facilitator and data-collector observations, and recommendations for updating the plan.[^nist84] A tabletop without tracked follow-up only proves the same gap twice. Every gap in your AAR needs a single owner, a deadline, and a link to the runbook or control to update.

<!-- check: run -->
```python
from datetime import date

AAR_ITEMS = [
    {
        "id": "TTX-2026-Q4-01",
        "gap": "No out-of-band phone list stored outside Google Workspace",
        "owner": "alice",
        "due": date(2027, 1, 15),
        "done": False,
    },
    {
        "id": "TTX-2026-Q4-02",
        "gap": "Customer DPA notice deadlines missing from incident binder",
        "owner": "bob",
        "due": date(2026, 12, 18),
        "done": False,
    },
]


def audit_aar(items, today):
    problems = []
    for item in items:
        if not item.get("owner") or not item.get("due"):
            problems.append(f"{item['id']}: missing owner or due date")
        elif not item.get("done") and item["due"] < today:
            problems.append(f"{item['id']}: overdue since {item['due']} ({item['owner']})")
    return problems


print(audit_aar(AAR_ITEMS, date(2026, 12, 21)))
```

Output:

<!-- check: output -->
```
['TTX-2026-Q4-02: overdue since 2026-12-18 (bob)']
```

Review open AAR items alongside your regular vulnerability or engineering sprint review so improvements ship before the next exercise.

## Further reading

- [The Security Incident Response Lifecycle](incident_response_lifecycle.md): the small-team response playbook a tabletop tests.
- [Breach Notification](breach_notification.md): legal and contractual clocks to test in your notification injects.
- [CISA Tabletop Exercise Packages](https://www.cisa.gov/resources-tools/services/cisa-tabletop-exercise-packages): downloadable situation manuals and AAR templates.

## References

[^nist84]: T. Grance, T. Nolan, K. Burke, R. Dudley, G. White, and T. Good, *SP 800-84, Guide to Test, Training, and Exercise Programs for IT Plans and Capabilities*, NIST, September 2006, Section 4.4. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-84.pdf (accessed 2026-12-21).
[^ctep]: CISA, *CISA Tabletop Exercise Packages*. https://www.cisa.gov/resources-tools/services/cisa-tabletop-exercise-packages (accessed 2026-12-21).
[^bnb]: Black Hills Information Security, *Backdoors and Breaches*. https://www.blackhillsinfosec.com/projects/backdoorsandbreaches/ (accessed 2026-12-21).
