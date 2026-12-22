---
name: scope_engagement
description: >
  Agree and record an engagement's scope with the client: targets in and out,
  dates, test types, third parties, data handling, contacts and the
  authorization reference. Use at the start of any authorized security test,
  before planning or touching anything.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/methodology/rules_of_engagement_and_scoping.md
  - ../../../../wiki/offensive_security/methodology/authorization_and_legal_basis.md
external: []
---

# Scope an Engagement

**Use this when:** a new engagement is being set up, or an existing one needs a scope change. Output is the scope file that [work_within_scope](../work_within_scope/SKILL.md) reads.

## Rules
- **Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement.** No scoping call is a substitute for the signed document.
- Scope says what; the rules of engagement say how. Write the scope first, then [write_rules_of_engagement](../write_rules_of_engagement/SKILL.md).
- List what is off limits as carefully as what is in. Off-limits wins over in-scope.
- Ownership is verified, not assumed. Whoever signs must have authority over every asset listed.
- The scope file is short enough to read in a minute; detail lives in the signed documents it points to.

## Steps
1. Ask the client what they need answered ([plan_engagement](../plan_engagement/SKILL.md) turns that into a test type). Offer to help, since clients often do not know what they want tested.
2. Collect targets: addresses, ranges, domains, applications, buildings, people or roles, accounts. If given only an organization name, agree what discovery is allowed and that the results go back to the client for approval before testing.
3. Verify ownership of each address or domain (registration records and the client's own inventory). Drop anything the client does not control.
4. Identify third parties (cloud, ISP, hosting, managed security, landlords for buildings) and get their permission or the client's proof of it. Record it.
5. Fix the dates, the allowed hours and the locations. State the retest window.
6. Name allowed test types (technical, social, physical, availability-affecting) and the data-handling rules.
7. Collect contacts: for each party, a name, a role and two ways to reach them at any hour; one lead per party; a contact for the tester side.
8. Get the signed permission and note its identifier. Record the reference in the scope file.
9. Create the scope file in the engagement workspace with these fields: targets in, off-limits, dates, test types, contacts, authorization reference. Scaffold it with [`scope_check.py`](../scope_check.py) (`scope_check.py scaffold --out <workspace>/scope.md`), fill every REQUIRED field, then validate it (`scope_check.py check <workspace>/scope.md`) — the gate fails on a missing field, an unsigned/placeholder authorization, or a date outside the window. Re-read it against the signed document.
10. Review with the client and have the signer confirm in writing.

## Decisions
- If the client cannot say who owns a system → leave it out until they can.
- If asked to extend scope mid-test → stop at the old edge; get a written addition from the signer before acting.
- If a legal question arises (calls, recordings, personal data, targets in other countries) → send it to the firm's or client's counsel and put the answer in the file.
- If unsure → grill the maintainer.
