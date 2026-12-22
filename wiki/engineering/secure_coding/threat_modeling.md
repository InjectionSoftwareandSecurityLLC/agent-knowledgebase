---
title: Threat Modeling
summary: How to work out what can go wrong with a system before it is built, using four questions, a data flow diagram and STRIDE, and how to turn the answers into requirements.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/threat_model/SKILL.md
  - ../../../skills/engineering/secure_coding/secure_code_review/SKILL.md
external: []
last_verified: 2026-12-11
---

# Threat Modeling

> **In short:** A threat model is a short, written answer to four questions: what are we building, what can go wrong, what will we do about it, and did we do enough. It is cheapest when done at design time, and it is kept up to date as the system changes.

Most security bugs are not typing mistakes. They are decisions: a service that trusts a header it shouldn't, an upload endpoint with no size limit, an admin page nobody thought to protect. OWASP's 2025 Top 10 separates *insecure design* (a missing or ineffective control) from *insecure implementation* (a flawed control), because they have different causes and different fixes.[^top10] Threat modeling is the tool aimed at the first kind.

## The four questions

OWASP's cheat sheet, following the Threat Modeling Manifesto, frames the whole process as four questions:[^cheat]

1. What are we working on?
2. What can go wrong?
3. What are we going to do about it?
4. Did we do a good enough job?

The cheat sheet says there is no universally accepted standard process, but most approaches include system modeling, threat identification and a risk response in some form.[^cheat] The four questions are a frame, not a form to fill in.

## What are we working on

Draw the system. A data flow diagram (DFD) is the usual choice: boxes for processes, external actors and data stores, arrows for data flows, and dashed lines for **trust boundaries**, the places where data crosses from one level of trust to another.[^cheat] A browser talking to your API crosses one. So does your API talking to a third-party service, and so does an uploaded file entering a worker.

Keep the diagram where the team can edit it, and keep it small enough to read. For a large system, draw one overview and a detailed diagram per component.[^cheat]

## What can go wrong

STRIDE gives six prompts, each tied to a property you want to keep:[^cheat]

| Threat | Property violated | Example |
|---|---|---|
| Spoofing | Authentication | A stolen session token used to impersonate a user |
| Tampering | Integrity | An unintended update to a database |
| Repudiation | Accounting | Logs altered to hide actions |
| Information disclosure | Confidentiality | User account data extracted from a database |
| Denial of service | Availability | A user locked out by many failed logins |
| Elevation of privilege | Authorization | A JWT edited to change the role |

Walk each component, data flow and trust boundary in the diagram and ask each prompt in turn.[^cheat] Write down every plausible answer first; rank afterwards. The cheat sheet notes that other techniques suit other scopes (attack trees for a high-value attacker goal, LINDDUN for privacy), and that you should say why you picked one rather than stacking techniques to look thorough.[^cheat]

## What are we going to do about it

Each threat needs a decision. Shostack's four responses, as the cheat sheet lists them, are to mitigate (reduce the likelihood), eliminate (remove the feature or component), transfer (give contractual or financial responsibility to someone else) or accept.[^cheat] Transferring does not itself make the harm less likely or less severe, so record who owns the remaining controls.[^cheat]

Eliminating is often the best answer and the most overlooked. A feature that fetches arbitrary URLs for users, or runs user-supplied commands, may be better cut than defended.

Turn each agreed mitigation into a requirement a person can test: *every endpoint that returns a document checks that the caller owns it* is checkable, while *access control is secure* is not.

## A small worked example

A service accepts image uploads and makes thumbnails in a worker process.

| Where | Threat (STRIDE) | Response |
|---|---|---|
| Upload endpoint | Denial of service: a huge or deeply nested file | Mitigate: size limit before reading the body |
| Upload endpoint | Spoofing: someone uploads as another user | Mitigate: identify the user from the server-side session, not a form field |
| File store | Information disclosure: guessing another user's file URL | Mitigate: check ownership on every read; random file names are only a second layer |
| Worker | Elevation of privilege: a malformed image exploits the decoder | Mitigate: run the worker with no network access and a read-only filesystem apart from its scratch directory; consider a memory-safe decoder |
| Thumbnail URL fetch (if added later) | Server-side request forgery | Eliminate: accept uploads only, not URLs |

Five lines, written in under an hour, and three of them change the code.

## Did we do a good enough job

The model needs review by the people who build and run the system, not only by developers or security staff. The cheat sheet's checks: does the diagram match reality, is every threat answered, can each mitigation be tested?[^cheat]

## When to do it, and how often

The cheat sheet recommends doing it early, such as in design, and keeping the model alive alongside the system rather than doing it once.[^cheat] OWASP's Top 10 suggests threat modeling be part of refinement sessions, looking at changes in data flows and access control, and used especially on authentication, access control, business logic and key flows.[^top10-design] A practical rule that follows: revisit the model whenever a change adds a new trust boundary, a new kind of data, or a new way in.

## Common traps

- **A model nobody reads.** If it lives in a slide deck, it will not be updated.
- **Listing threats without decisions.** Each one needs a response and an owner.
- **Modeling only the code you wrote.** Dependencies, build pipelines and deployment accounts are part of the system; [software supply chain](software_supply_chain.md) covers the first two.
- **Treating the mitigation as done once it is written down.** Test it. Access control in particular should have unit and integration tests.[^a01]

## References

[^top10]: OWASP Top 10 Team, *A06:2025 Insecure Design*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A06_2025-Insecure_Design/ (accessed 2026-12-11).
[^top10-design]: OWASP Top 10 Team, *A06:2025 Insecure Design*, sections Secure Design and Prevention, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A06_2025-Insecure_Design/ (accessed 2026-12-11).
[^cheat]: OWASP Cheat Sheet Series Team, *Threat Modeling Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html (accessed 2026-12-11).
[^a01]: OWASP Top 10 Team, *A01:2025 Broken Access Control*, How to prevent, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A01_2025-Broken_Access_Control/ (accessed 2026-12-11).
