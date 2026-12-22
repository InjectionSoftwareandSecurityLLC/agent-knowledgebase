---
title: Incident Response
summary: How to run an outage so that one person coordinates, one team changes the system, everyone is told what is happening, and the lessons are written down without blame.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/run_incident/SKILL.md
external: []
last_verified: 2026-12-11
---

# Incident Response

> **In short:** Declare an incident early, name one incident commander, keep changes to the system in a single hands-on role, write everything in one live document, hand over explicitly, and afterwards write a blameless postmortem with actions. Restore service first; find the root cause second.

An incident is a production problem big enough that ordinary work is not the right way to handle it. The point of a process is that people with good intentions do not make it worse. Google's SRE book opens its chapter on incident management with a story in which everyone is doing their job and the outage still spirals, because of three hazards: sharp focus on the technical problem, poor communication, and freelancing, meaning changes made without coordinating with the person in charge.[^managing]

## When to declare

The book's advice is that it is better to declare an incident early, find a simple fix and close it, than to start the machinery hours into a growing problem. It suggests setting clear conditions in advance, and gives these broad guidelines from one team: it is an incident if you need to involve a second team, if the outage is visible to customers, or if the issue is unsolved after an hour of concentrated analysis.[^managing] Write your own thresholds down and have anyone on call be allowed to declare.

## Roles

The Incident Command System, on which Google's approach is based, separates responsibilities.[^managing]

| Role | Does |
|---|---|
| Incident commander | Holds the high-level state, structures the response, assigns roles and, by default, holds every role not delegated[^managing] |
| Operations lead | Applies the tools to the problem; the book says the operations team should be the only group modifying the system during an incident[^managing] |
| Communications | The public face of the response: periodic updates to the team and stakeholders, and keeping the incident document accurate[^managing] |
| Planning | Handles longer-term items: filing bugs, arranging handoffs, tracking how the system has diverged from normal so it can be reverted[^managing] |

A small team will have one person wearing several hats. What matters is that the commander is not also typing the fix: in the book's story, the on-call engineer was too busy with the technical task to communicate or see the bigger picture.[^managing] The ops-only rule is the antidote to freelancing, so a well-meaning expert joins by telling the ops lead what they suggest, not by changing production.

## During the incident

1. **Open one channel and one document.** The commander's most important responsibility is a living incident document, ideally editable by several people at once, with the most important information at the top. Keep it for the postmortem. The book also recommends not hosting it on the system you are trying to fix.[^managing] A chat channel doubles as a record, and bots that log alerts and incident traffic help with later analysis.[^managing]
2. **Stop the bleeding first.** The best-practice list opens with: stop the bleeding, restore service, and preserve the evidence for root-causing.[^managing] A rollback, a feature flag, extra capacity or shedding load is a mitigation. Working out why can wait. Capture logs, snapshots and timestamps before they roll off.
3. **Record each action as it happens**, with who and when, so the timeline writes itself.
4. **Communicate on a schedule.** Stakeholders who are not told will ask the responders. Name the channel, state what is known and unknown, and say when the next update comes, even if there is nothing new.
5. **Reconsider.** Periodically ask whether the current approach still makes sense, and if you feel panicky or overwhelmed, ask for support.[^managing]
6. **Hand off clearly.** At the end of a shift the commander should hand over explicitly, stating plainly that the other person now holds command, and not leave until the new commander acknowledges.[^managing]

For the data to ask the right questions, see [observability](observability.md). When the cause is a certificate, DNS or disk, the checklists are in [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md), [DNS](dns.md) and [Linux services and systemd](linux_services_and_systemd.md).

## Postmortems

A postmortem is a written record of an incident: its impact, the actions taken to mitigate or resolve it, the root causes and the follow-up actions to prevent a recurrence.[^postmortem] Its primary goals are that the incident is documented, that all contributing root causes are well understood and, especially, that effective preventive actions are put in place.[^postmortem] The SRE book lists example triggers: user-visible downtime or degradation beyond a threshold, data loss of any kind, on-call intervention such as a rollback, a resolution time above some threshold, and a monitoring failure. It stresses defining criteria before an incident, while still letting any stakeholder request one.[^postmortem]

The culture rule is blamelessness. A blameless postmortem focuses on contributing causes without indicting an individual or team, and it assumes everyone involved had good intentions and did the right thing with the information they had.[^postmortem] The reason given: moving from blame to investigating why a person had incomplete or incorrect information produces effective prevention plans; you cannot fix people, but you can fix systems and processes.[^postmortem]

A workable skeleton:

```text
Summary        One paragraph: what broke, for whom, for how long.
Impact         Numbers: requests failed, users affected, error budget spent.
Timeline       Timestamped facts, from detection to resolution.
Contributing   Each factor that made it possible or worse (not "human error").
causes
What went      Detection, mitigation and communication that helped.
well
Actions        Each with an owner and a date; tracked like any other work.
```

Actions without owners and dates are wishes. Tie the impact numbers to your SLO (see [reliability and SLOs](reliability_and_slos.md)), so the budget is spent visibly.

## Practising

The book observes that incident management skills atrophy when not in constant use, and recommends using the framework for ordinary operational changes that span teams or time zones so it is familiar when needed. Its "change it around" advice is that whoever was commander last time takes a different role next.[^managing] A planned restore test is a good drill; see [backups and recovery](backups_and_recovery.md).

## What bites

- **Everyone debugging, nobody coordinating.**
- **Un-coordinated fixes** by someone who was not in the channel.
- **No customer message** until someone complains.
- **Closing without a postmortem** when the criteria were met.
- **Postmortems that name a person** and produce silence next time.
- **Secrets pasted into the incident channel or document.** Treat them as public.

**Defending it in operation:** [The Security Incident Response Lifecycle](../../defensive_security/incident_response/incident_response_lifecycle.md) (Defensive Security).

## References

[^managing]: Andrew Stribblehill, *Managing Incidents*, in *Site Reliability Engineering*, Google. https://sre.google/sre-book/managing-incidents/ (accessed 2026-12-11).
[^postmortem]: John Lunney and Sue Lueder, *Postmortem Culture: Learning from Failure*, in *Site Reliability Engineering*, Google. https://sre.google/sre-book/postmortem-culture/ (accessed 2026-12-11).
