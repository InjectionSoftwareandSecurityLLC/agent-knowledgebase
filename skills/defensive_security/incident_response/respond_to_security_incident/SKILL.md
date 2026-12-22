---
name: respond_to_security_incident
description: >
  Run the first hours of a suspected security incident for a small SaaS team:
  decide who leads, move to an out-of-band channel, preserve evidence before
  cleanup, contain, scope, eradicate, and know when to call outside help. Use
  when a compromise, data exposure or attacker activity is suspected.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/incident_response_lifecycle.md
  - ../../../../wiki/defensive_security/incident_response/digital_forensics_basics.md
  - ../../../../wiki/defensive_security/incident_response/dfir_toolkit.md
external:
  - path: ../../../engineering/infrastructure/run_incident/SKILL.md
    by: author
    summary: The outage mechanics (commander, live document, update cadence, postmortem) that this skill reuses.
  - path: ../../../engineering/secure_coding/handle_secrets/SKILL.md
    by: author
    summary: What to do when a secret has leaked.
  - path: ../../../engineering/infrastructure/backups/SKILL.md
    by: author
    summary: Restoring clean data during recovery.
---

# Respond to a Security Incident

**Use this when:** you suspect an attacker has accessed, changed or taken something, or a credential or host may be compromised. Scope: a small team running a multi-tenant SaaS. For a plain outage use [run_incident](../../../engineering/infrastructure/run_incident/SKILL.md).
## Rules
- **Evidence before cleanup.** No reboot, delete, kill or rebuild until a snapshot or capture exists.
- **Assume the channel is watched.** Coordinate on a phone call or an account on a different identity provider than the one that may be compromised. No secrets in chat.
- **One decider.** Name the person who declares the incident and who approves taking production down.
- **Log everything in UTC** with who did what; keep the log off the affected systems.
- **Least destructive containment first**: network restriction and credential revocation before power-off or deletion.
- **Do not evict until scoped**: persistence accounted for, evidence collected, or the attacker returns.
- **Rebuild, don't clean**, servers that were attacker-controlled.
- **No customer or regulator message** without counsel and [notify_breach](../notify_breach/SKILL.md).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Case tracking & log | Shared doc on separate IdP (1–5 people) | DFIR-IRIS (LGPL-3.0, self-hosted) | DFIR-IRIS v2.4.x is stable (v3 beta not for production). Avoid TheHive CE in business use: open-source repo is archived and StrangeBee restricts CE to non-commercial use |
| Out-of-band comms | Phone call / separate messaging provider | Secondary break-glass chat workspace | Must not share SSO/IdP with the potentially compromised environment |
| Evidence collection | [collect_forensic_evidence](../collect_forensic_evidence/SKILL.md) | UAC, Velociraptor offline collector | Always snapshot cloud disks and export audit logs before touching hosts |
| Timeline & triage | [build_forensic_timeline](../build_forensic_timeline/SKILL.md) | Hayabusa, Plaso + Timesketch | Add [analyze_phishing_email](../analyze_phishing_email/SKILL.md) or [triage_suspicious_file](../triage_suspicious_file/SKILL.md) if lures/binaries are found |

## Steps
1. Declare. Open the log: time, who noticed, what was seen. Start the out-of-band channel.
2. Preserve: provider snapshot of affected disks; export audit logs (cloud, GitHub, auth provider); then [triage_compromised_host](../triage_compromised_host/SKILL.md) or [respond_to_account_compromise](../respond_to_account_compromise/SKILL.md).
3. Contain with the least disruptive action that stops spread: restrict network, disable keys, revoke sessions, remove the node from the mesh VPN.
4. Scope: initial vector; persistence; accounts and privilege; lateral movement; which tenants' data could be reached; any exfiltration.
5. Decide on outside help (below) and on notification duties; start the clocks in the log when you became aware.
6. Eradicate: rebuild from clean images or code, restore data from a pre-compromise backup, rotate every secret the host or account could read, patch the way in.
7. Recover and watch: heightened monitoring for re-entry for weeks, not days.
8. Postmortem with the security questions (how in, why late, which control would have stopped it); feed fixes to logging and detection.

## Decisions
- If you cannot rule out ongoing attacker access after containment → call an incident response firm (through your insurer if you have a policy).
- If customer data in bulk may have left, ransomware is involved, or a contract or law sets a clock → involve counsel and the insurer now.
- If the host holds the only copy of evidence and you must act → snapshot first, then act, and log it.
- If a leaked secret is the whole story → [handle_secrets](../../../engineering/secure_coding/handle_secrets/SKILL.md), but still scope what it accessed.
- If law enforcement is contacted → through counsel; keep evidence untouched and the log complete.
- If unsure → grill the maintainer.
