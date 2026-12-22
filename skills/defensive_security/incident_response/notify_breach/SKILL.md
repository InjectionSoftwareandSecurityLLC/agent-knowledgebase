---
name: notify_breach
description: >
  Work out whether a data breach must be notified, to whom and by when, and
  draft the first notice: regulators under GDPR Articles 33 and 34 and US
  state laws, customers under their contracts and DPAs, and individuals. Use
  when an incident may have exposed personal or customer data. Not legal advice.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/breach_notification.md
external: []
---

# Notify a Breach

**Use this when:** an incident may have exposed, altered or destroyed personal data or customer data. **This is process, not legal advice: involve counsel before sending anything.**
## Rules
- **The clock starts when you are aware** (a reasonable degree of certainty that data was compromised), not when the investigation ends. Write the awareness time in the log.
- **Processor duty first**: a SaaS vendor acting for customers tells each affected customer without undue delay; check contracts for shorter fixed deadlines.
- **GDPR controller test**: regulator within 72 hours of awareness unless unlikely to risk people's rights and freedoms; individuals if high risk; late notice needs reasons.
- **Decide by data and by person's location**, not by where you are: US state laws turn on where affected individuals live.
- **Record every breach** and the reason for any decision not to notify.
- **Facts only** in notices: no attribution guesses, blame or promises.
- **Counsel reads regulator and bulk customer messages** before they go.

## Steps
1. From the incident scope: which tenants, which data types, how many people, which countries and states.
2. Build the audience list: affected customers (with their contract notice clauses), regulators, individuals, insurer, law enforcement (via counsel).
3. Set deadlines from the earliest: contract clauses, GDPR 72 hours, state laws, sector rules. Put them in the incident log with owners.
4. Decide risk: was the data encrypted with uncompromised keys, was it only available not accessed, how sensitive is it. Record the reasoning.
5. Send customers the first notice quickly with what is known and when the next update comes.
6. Draft regulator and individual notices to the required content: nature of breach, categories and approximate numbers, contact point, likely consequences, measures taken or proposed. Phase further information.
7. Keep a copy of everything sent, with time and recipient.
8. After: update records and the notice-clause table; feed lessons to the postmortem.

## Decisions
- If you are a processor and unsure it was personal data → tell the customer anyway, flagged as under investigation.
- If you cannot complete the regulator notification inside the deadline → send what you have and supply the rest in phases, with reasons for delay.
- If EU residents may be affected and you have no established EU presence → ask counsel about the applicable authority and any representative.
- If sector rules (health, finance, public companies) may apply → name them to counsel at once.
- If unsure → grill the maintainer.
