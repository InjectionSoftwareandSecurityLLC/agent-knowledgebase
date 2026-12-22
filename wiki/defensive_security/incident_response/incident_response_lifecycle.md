---
title: The Security Incident Response Lifecycle
summary: "How NIST SP 800-61 Rev. 3 and the CISA playbooks structure a response to a security incident, and a small-team version: who decides, an out-of-band channel, evidence before cleanup, containment options, scoping, eradication and when to call outside help."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/respond_to_security_incident/SKILL.md
  - ../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md
external:
  - path: ../../engineering/infrastructure/incident_response.md
    by: author
    summary: >
      The outage process: commander, live document, communications cadence and blameless postmortem.
  - path: ../../engineering/infrastructure/backups_and_recovery.md
    by: author
    summary: >
      Backups and tested restores, needed for recovery.
  - path: ../../../skills/engineering/secure_coding/handle_secrets/SKILL.md
    by: author
    summary: >
      Response to a leaked secret.
last_verified: 2026-12-19
---

# The Security Incident Response Lifecycle

> **In short:** A security incident is not an outage with a villain. The attacker may still be inside, so the order of work changes: decide who is in charge, move to a channel the attacker cannot read, preserve evidence before you clean up, contain, work out how far it went, and only then evict and recover. NIST's current guide, SP 800-61 Rev. 3, describes this as part of everyday cybersecurity risk management rather than a one-off emergency.

An outage ends when service is back. A compromise does not: restoring service on a machine the attacker still controls only gives them the service back. This article covers the security-specific half of incident response. The mechanics shared with any production incident (a commander, one live document, a communications cadence, a blameless postmortem) are in [Incident Response](../../engineering/infrastructure/incident_response.md) and are not repeated here.

## What counts as an incident

NIST uses the definition from US federal law: a cybersecurity incident is "an occurrence that actually or imminently jeopardizes, without lawful authority, the integrity, confidentiality, or availability of information or an information system", or a violation or imminent threat of violation of law or security policy.[^nist61] Its examples include an attacker obtaining administrative credentials at a software-as-a-service provider, which puts sensitive tenant data at risk, and compromising a vendor's software that is then distributed to customers.[^nist61] For a multi-tenant SaaS, the first example is the one to plan around.

Not every alert is an incident. NIST separates events (any observable occurrence), adverse events, and incidents, and says additional analysis is often needed to decide whether an adverse event is an incident.[^nist61] Decide in advance who makes that call (see below).

## The lifecycle, old and new

SP 800-61 Rev. 2 (2012) used four phases that many runbooks still follow: preparation, detection and analysis, containment/eradication/recovery, and post-incident activity. Rev. 3, published in April 2025, supersedes it and re-expresses the same work using the six functions of the NIST Cybersecurity Framework 2.0.[^nist61page][^nist61]

| Rev. 2 phase | CSF 2.0 functions in Rev. 3 |
|---|---|
| Preparation | Govern, Identify, Protect |
| Detection and analysis | Detect |
| Containment, eradication and recovery | Respond, Recover |
| Post-incident activity | Improvement category of Identify |

The table follows NIST's own mapping.[^nist61] Two ideas matter more than the renaming. First, Govern, Identify and Protect are not part of the response itself; they are the broader risk management that prepares for it, so a patched system and a written policy are incident response work done early.[^nist61] Second, improvement is continuous: NIST says the lessons learned during incident response should often be shared as soon as they are identified, not delayed until after recovery concludes.[^nist61]

CISA's playbook for US federal civilian agencies uses the Rev. 2 phases (preparation, detection and analysis, containment, eradication and recovery, post-incident activities) and is useful as a detailed checklist even for a small team, because it says what to do in each one.[^cisa] Treat both as references, not as a form to fill in.

## A small-team version

A solo founder or three-person team cannot staff an incident response team. What follows is *this knowledgebase's* adaptation of the sources above; where a step comes from a source, it is cited.

### Before anything happens

- **Name who decides.** One person declares an incident, one decides on actions that take production down (isolating a server, revoking every session). With two people, say which of you has the final word. NIST lists leadership as the role with decision authority over high-impact actions such as shutting down or rebuilding critical services.[^nist61]
- **Agree an out-of-band channel.** If the attacker controls an email or chat account, they can read your plans. CISA's preparation guidance includes establishing communication channels and a method for out-of-band coordination, and lists notifying users of compromised systems by phone rather than email, and avoiding "tipping off" an attacker, for example by not submitting malware samples to a public analysis service.[^cisa] For a small team that means a phone call or a separate messaging account on a different identity provider from the one that may be compromised.
- **Know your contacts.** Write down, somewhere not on the affected system: your cloud and hosting support, the person who holds the registrar and DNS logins, your lawyer, and your cyber insurer's claims line if you have a policy. Read the policy now; some insurers expect to be told before you hire help (check yours).
- **Have backups you can reach.** Recovery needs clean data; see [Backups and Recovery](../../engineering/infrastructure/backups_and_recovery.md).

### When you suspect a compromise

1. **Open the log and write the first line.** Record the time (UTC), who noticed, and what they saw. Everything you do from here is logged with a time, as in [Incident Response](../../engineering/infrastructure/incident_response.md).
2. **Do not clean up yet.** The urge to delete the odd file, kill the odd process or reboot the server destroys the evidence that tells you how they got in. RFC 3227 lists, among things to avoid, shutting down before evidence collection is complete and running programs that modify the access time of every file.[^rfc3227] Preserving data, including forensic images, is a containment activity in CISA's playbook.[^cisa] How to do it is in [Digital Forensics Basics](digital_forensics_basics.md).
3. **Contain.** Pick the least destructive action that stops the spread (next section).
4. **Scope.** Find out what else is affected before you evict (below).
5. **Eradicate and recover** once you know the ways in and have the evidence.
6. **Tell the right people**, on a deadline if the law says so: [Breach Notification](breach_notification.md).

## Containment options

Containment, in NIST's words, is preventing the expansion of an incident; it can prevent additional damage and avoid overwhelming the organization's resources, and most incidents require some form of it.[^nist61] NIST also suggests choosing containment against criteria set in advance, including how long the measure will last: an emergency workaround to be removed within hours, a temporary one removed within two weeks, or a permanent solution.[^nist61]

CISA's list of key containment activities includes isolating impacted systems and network segments, capturing forensic images, updating firewall filtering, blocking unauthorized access, closing specific ports and services, and changing administrator passwords and rotating private keys and service account secrets where compromise is suspected.[^cisa] For the stack this knowledgebase targets, that translates to:

| Situation | Containment, least to most disruptive |
|---|---|
| One VPS looks compromised | Snapshot the disk; restrict its network (provider firewall) rather than powering off; then isolate fully; rebuild later |
| A leaked or abused API key | Disable the key and issue a new one; see [Handle Secrets](../../../skills/engineering/secure_coding/handle_secrets/SKILL.md) and [Respond to Account Compromise](../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md) |
| A compromised cloud, GitHub or admin account | Revoke sessions and tokens, rotate credentials, remove persistence: [Respond to Account Compromise](../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md) |
| A compromised container | Preserve its filesystem and logs, then stop it and rebuild from a clean image |
| A node on the mesh VPN | Remove the node from the tailnet or revoke its key so it cannot reach the other machines |

Disconnecting from the network is not free. RFC 3227 warns that simply disconnecting or filtering a host from the network may trigger "deadman switches" that wipe evidence when the host detects it is offline.[^rfc3227] That is a reason to take the snapshot first.

One containment tactic to leave alone: NIST notes that some organizations redirect an attacker to a sandbox to gather evidence, which delays containment, and advises discussing feasibility with legal counsel first because an attacker could escalate access or compromise other systems in the meantime.[^nist61] CISA limits it to advanced security operations centers with mature capabilities.[^cisa]

## Scoping: what else did they touch

NIST calls determining an incident's magnitude "often one of the most challenging aspects of incident response", and warns that a superficial job may underestimate it and let the incident continue on other targets unobserved.[^nist61] It recommends looking for indicators of compromise and evidence of persistence on the assets known to be targeted and on other potential targets.[^nist61]

CISA gives the questions to answer: what was the initial attack vector, how is the adversary accessing the environment, does the actor have persistence and by what method, what accounts are compromised and at what privilege level, is lateral movement suspected, and has data been exfiltrated.[^cisa] Write the answers into the incident log as you learn them. For a multi-tenant SaaS add one more: *which tenants' data could the compromised credential or host reach?* That answer decides who must be told.

## Compromised accounts, tokens and keys

For a SaaS run from cloud consoles and GitHub, the commonest incident is not a rooted server but a stolen credential. The procedure is the same lifecycle with a different set of levers. Evidence first still applies: export the audit logs before you change anything, because rotating credentials can itself generate noise.

**Revoke, then rotate, then look for what they left behind.**

- **Sessions and tokens.** GitHub lets you view devices that have logged into your account and revoke sessions you do not recognise, including GitHub Mobile sessions, which also removes the device as a second factor.[^ghsess] GitHub also lets you revoke all your credentials at once from account settings, which it describes as useful if you believe your account may be compromised.[^ghtok] Revoking an authorised app or OAuth app revokes the tokens tied to that authorisation.[^ghtok] An expired or revoked token cannot be restored; a new one must be created.[^ghtok]
- **Keys.** GitHub says you can delete unauthorised or possibly compromised SSH keys so that an attacker no longer has access to your repositories, and that deploy keys should be reviewed for unauthorised keys.[^ghssh][^ghdeploy] For AWS access keys, AWS's guidance is to create a new key, deactivate the original without deleting it, confirm that applications still work, and only then delete the original; to delete root user access keys you do not need or did not create; and to check that the quarantine policy AWSCompromisedKeyQuarantineV2 is attached to affected IAM users.[^awsre] For temporary credentials, you can revoke an IAM role's temporary security credentials to force all users assuming the role to reauthenticate.[^awsdisable]
- **Audit logs.** In an organisation's GitHub audit log you can filter by date (`created:` qualifiers) and, per GitHub, the log holds data for the last 180 days, so export what you need promptly.[^ghaudit] In AWS, CloudTrail Event history is a viewable, searchable, downloadable record of the past 90 days of management events in a Region; AWS says to review it for unsanctioned creation of access keys, policies, roles or temporary credentials, and to check every Region, including ones you do not use.[^cloudtrail][^awsre] Longer retention needs a trail created in advance, so this is a preparation item.
- **Persistence.** Look for what lets an attacker return after you change the password: new access keys; new IAM users and roles; new GitHub SSH keys, deploy keys, personal access tokens, authorised OAuth apps and webhooks; new organisation owners; and, in email, forwarding rules and delegated access (*the last two are this knowledgebase's practice, not from the cited pages*). CISA's playbook lists account manipulation and valid accounts among persistence techniques to investigate.[^cisa]
- **Then secure the identity.** Reset the password, re-enrol phishing-resistant MFA, and check recovery email and phone numbers. See [Phishing-Resistant Authentication](../identity_and_access/phishing_resistant_authentication.md).

Read-only commands for the review, with a marker because they need live accounts:

<!-- check: skip: needs aws and gh credentials -->
```bash
# AWS: who has credentials, and what used them
aws iam generate-credential-report >/dev/null && sleep 5
aws iam get-credential-report --query Content --output text | base64 -d > credential-report.csv
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=CreateAccessKey --max-results 50
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=CreateUser --max-results 50
# GitHub: keys, hooks and admins you did not expect
gh api user/keys --jq '.[] | [.id,.title,.created_at] | @tsv'
gh api repos/OWNER/REPO/keys --jq '.[] | [.id,.title,.read_only,.created_at] | @tsv'
gh api repos/OWNER/REPO/hooks --jq '.[] | [.id,.config.url,.active] | @tsv'
gh api "orgs/ORG/members?role=admin" --jq '.[].login'
```

## Eradication and recovery

CISA's rule for moving on is explicit: "Before moving to eradication, ensure that all means of persistent access into the network have been accounted for, that the adversary activity is sufficiently contained, and that all evidence has been collected."[^cisa] It adds that threat actors often hold more than one backdoor, so a half-finished clean-up lets them back in, and that you should allow adequate time to confirm every persistence mechanism is gone.[^cisa]

Its eradication list covers reimaging or rebuilding systems from scratch, replacing compromised files with clean versions, installing patches and resetting passwords on compromised accounts, and notes that rebuilding hardware is required when the incident involves rootkits.[^cisa] NIST's recovery notes agree: restore from clean backups or rebuild, patch, change passwords and tighten controls, and where a highly sophisticated actor's full tactics are unknown it may be necessary to replace the hardware of all compromised systems.[^nist61]

For a VPS, the practical rule is to rebuild rather than clean. A new server from your infrastructure code, with data restored from a backup taken before the compromise and every secret rotated, is more trustworthy than the old one with the visible malware removed. Then keep watching; CISA advises continuing detection and analysis after eradication for signs of re-entry or new access.[^cisa]

## When to call outside help

NIST notes that incident response capacity may come from inside the organization, from a cybersecurity services provider, or from a partner, and that law enforcement and regulators may need to be notified based on criteria written into the response plan and with management approval.[^nist61] A workable rule for a small team (*interpretation, not from a source*): call a professional incident response firm, usually through your insurer if you have one, when any of these hold: you cannot rule out that the attacker still has access after your first containment; customer data in bulk may have left; ransomware is involved; you lack the skills to image and analyse the affected systems; or a contract or law puts you on a clock. Contact law enforcement through counsel or your insurer's guidance, and expect to be asked for the preserved evidence and the log. Counsel should be involved before you write anything to customers or regulators; see [Breach Notification](breach_notification.md).

## After: lessons and records

Run the blameless postmortem described in [Incident Response](../../engineering/infrastructure/incident_response.md), adding the security questions: how did they get in, why did detection take as long as it did, which control would have stopped it, and what must be rotated or rebuilt. Feed the answers to your [logging and detection](../detection_and_monitoring/security_logging_and_monitoring.md) work. Keep the incident log and evidence for the time your counsel and contracts require; NIST advises retaining evidence in line with evidence preservation procedures and data retention policies, weighing the possibility of prosecution against the cost of retaining it.[^nist61]

## Further reading

- [Digital Forensics Basics](digital_forensics_basics.md): collecting evidence from a Linux host or container without destroying it.
- [Breach Notification](breach_notification.md): what to tell whom, and by when.
- NIST SP 800-61 Rev. 3, Table 3: the full set of CSF 2.0 incident response recommendations, by outcome.
- CISA's playbook, Appendix B: a step-by-step checklist you can adapt.

## References

[^nist61]: Nelson, Rekhi, Souppaya, Scarfone, *Incident Response Recommendations and Considerations for Cybersecurity Risk Management: A CSF 2.0 Community Profile*, NIST SP 800-61 Rev. 3, April 2025. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf (accessed 2026-12-19).
[^nist61page]: NIST CSRC, *SP 800-61 Rev. 3*, publication record (final 04/03/25; supersedes SP 800-61 Rev. 2, 08/06/2012). https://csrc.nist.gov/pubs/sp/800/61/r3/final (accessed 2026-12-19).
[^cisa]: CISA, *Cybersecurity Incident & Vulnerability Response Playbooks*, November 2021. https://www.cisa.gov/sites/default/files/2024-08/Federal_Government_Cybersecurity_Incident_and_Vulnerability_Response_Playbooks_508C.pdf (accessed 2026-12-19).
[^rfc3227]: D. Brezinski and T. Killalea, *Guidelines for Evidence Collection and Archiving*, RFC 3227, February 2002. https://www.rfc-editor.org/rfc/rfc3227 (accessed 2026-12-19).
[^ghsess]: GitHub Docs, *Viewing and managing your sessions*. https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/viewing-and-managing-your-sessions (accessed 2026-12-19).
[^ghtok]: GitHub Docs, *Token expiration and revocation*. https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/token-expiration-and-revocation (accessed 2026-12-19).
[^ghssh]: GitHub Docs, *Reviewing your SSH keys*. https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/reviewing-your-ssh-keys (accessed 2026-12-19).
[^ghdeploy]: GitHub Docs, *Reviewing your deploy keys*. https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/reviewing-your-deploy-keys (accessed 2026-12-19).
[^ghaudit]: GitHub Docs, *Reviewing the audit log for your organization*. https://docs.github.com/en/organizations/keeping-your-organization-secure/managing-security-settings-for-your-organization/reviewing-the-audit-log-for-your-organization (accessed 2026-12-19).
[^awsre]: AWS re:Post, *What can I do if I notice unauthorized activity in my AWS account?* https://repost.aws/knowledge-center/potential-account-compromise (accessed 2026-12-19).
[^cloudtrail]: AWS, *What Is AWS CloudTrail?*, AWS CloudTrail User Guide. https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html (accessed 2026-12-19).
[^awsdisable]: AWS, *Disabling permissions for temporary security credentials*, IAM User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp_control-access_disable-perms.html (accessed 2026-12-19).
