---
title: Security Logging and Monitoring
summary: "What a small multi-tenant SaaS should record so an attack can be seen and reconstructed: which events, which fields, what never to log, where to ship and keep the logs, how to make them hard to tamper with, and the Linux and cloud audit logs that sit underneath."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/security_logging/SKILL.md
external:
  - path: ../../engineering/infrastructure/observability.md
    by: author
    summary: >
      General logs, metrics, traces and alerting for running a service. This
      article covers only what to record for security and how to protect it.
  - path: ../../engineering/secure_coding/secrets_management.md
    by: author
    summary: >
      Where secrets may live and how to redact them, which is the other half of
      keeping secrets out of logs.
last_verified: 2026-12-19
---

# Security Logging and Monitoring

> **In short:** Log who did what to which object in which tenant, and whether it worked, as structured events with consistent names. Log authentication, authorization failures, privilege changes, admin and support actions, exports and agent tool calls. Never log secrets or whole personal-data payloads. Ship the logs off the machine that produced them, keep them long enough to investigate with, and alert when logging itself stops.

Detection ([detection engineering](detection_engineering.md)) can only find what was recorded, and an investigation ([incident response lifecycle](../incident_response/incident_response_lifecycle.md)) can only reconstruct what was kept. Ordinary service logging, covered in [observability](../../engineering/infrastructure/observability.md), answers "is it working". Security logging answers *who did this, and should they have*.

## Application logs matter most

OWASP's Logging Cheat Sheet says many systems enable network device, operating system, web server and database logging, "but often custom application event logging is missing, disabled or poorly configured."[^log] The application holds what infrastructure cannot see: the user, their roles, and the target and outcome of the action.[^log] For a multi-tenant product that is the tenant boundary, so the application is where most security events are born.

The sheet also warns against a blind checklist: "There is no one size fits all solution", and logging everything can bury real problems.[^log] The list below is a starting set sized for a small SaaS, built from OWASP's list of events and its vocabulary, not a standard.

## What to log

The Logging Vocabulary Cheat Sheet proposes standard event names so that "monitoring and alerting would be improved by simply keying on these terms."[^vocab] Where a name exists, use it; where it does not, invent one in the same style and write it down. The table marks names that are this article's own.

| Event name | When | Why it matters |
|---|---|---|
| `authn_login_success`, `authn_login_fail`, `authn_login_lock` | Every login attempt, with the account and source address | Credential stuffing, spraying and takeover show up here[^log] |
| `authn_impossible_travel` | The same account from distant places too fast | In OWASP's vocabulary[^vocab] |
| `authn_mfa_changed` (own name) | An MFA factor is added, removed or reset | A takeover usually changes factors early |
| `authn_password_change`, `authn_token_created`, `authn_token_revoked` | Credential and token lifecycle | In OWASP's vocabulary[^vocab] |
| `authz_fail` | An access check denied the caller | Probing for another tenant's data looks like many of these |
| `authz_change`, `authz_admin`, `privilege_permissions_changed` | Roles or permissions change; an administrator acts | Privilege changes and admin actions are called out by OWASP as higher-risk functionality[^log] |
| `tenant_boundary_denied` (own name) | A query or request touched a tenant the caller does not belong to | The event a multi-tenant product most needs |
| `support_access` (own name) | A staff member opens a customer's data or impersonates a user | Staff access is high-risk access and must be accountable |
| `sensitive_read`, `sensitive_update`, `sensitive_delete` | Reading or changing designated sensitive data | In OWASP's vocabulary[^vocab] |
| `export_created` (own name) | Bulk export or report download | OWASP lists data import and export as higher-risk[^log] |
| `api_key_created`, `api_key_used` (own names) | Key issued, and each use with key id (never the key) | New key plus bulk reads is a classic pattern |
| `agent_tool_call` (own name) | Each tool call an AI agent makes, with approval id and result | See [monitor agent actions](../../../skills/defensive_security/ai_defense/monitor_agent_actions/SKILL.md) |
| `sys_monitor_disabled`, `sys_startup`, `sys_shutdown` | Logging or monitoring is turned off; services start and stop | In OWASP's vocabulary[^vocab] |
| `input_validation_fail`, `malicious_*` | Rejected input and known attack signs | OWASP says to treat validation failures as suspicious, not as proof of an attack[^log] |

## Fields every event carries

OWASP asks that each entry record when, where, who and what.[^log] For a multi-tenant service this becomes a fixed set: a timestamp in an international format, the service and version, the **tenant**, the actor (user, service account or agent), the source address, the event name, the object acted on, and the outcome with a reason. Add an interaction or request identifier so the events of one request can be joined; OWASP notes the application knows they belong together, and recording that saves a later reconstruction.[^log]

Use structured logs. OWASP says "Do not use unstructured text log formats" because carriage-return and line-feed characters in user input can forge entries, and recommends "use structured log formats, such as JSON."[^log] Also bound the length of any user value.[^log] The sample below does both, redacts by key name, and logs identifiers rather than records.

<!-- check: run -->
```python
import json
from datetime import datetime, timezone

SECRET_KEYS = {"password", "token", "access_token", "refresh_token",
               "api_key", "authorization", "cookie", "session_id"}
MAX_LEN = 200  # bound every string so one request cannot flood the log


def clean(key, value):
    if key.lower() in SECRET_KEYS:
        return "[redacted]"
    if isinstance(value, str):
        return value[:MAX_LEN]
    return value


def log_event(event, *, tenant, actor, outcome, ts=None, **fields):
    """Return one JSON line. json.dumps escapes CR and LF, so a hostile
    value cannot start a fake second entry."""
    record = {
        "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,        # a name from the OWASP vocabulary where one fits
        "tenant": tenant,
        "actor": actor,
        "outcome": outcome,
    }
    record.update({k: clean(k, v) for k, v in fields.items()})
    return json.dumps(record, sort_keys=True)


print(log_event("authn_login_fail", tenant="t_42", actor="u_7",
                outcome="fail", ts="2026-12-19T10:00:00+00:00",
                src_ip="203.0.113.9", reason="bad_password",
                password="hunter2"))
print(log_event("authz_fail", tenant="t_42", actor="u_7", outcome="deny",
                ts="2026-12-19T10:00:05+00:00", resource="invoice/991",
                note="x\n{\"event\": \"authn_login_success\"}"))
```

Output:

<!-- check: output -->
```
{"actor": "u_7", "event": "authn_login_fail", "outcome": "fail", "password": "[redacted]", "reason": "bad_password", "src_ip": "203.0.113.9", "tenant": "t_42", "ts": "2026-12-19T10:00:00+00:00"}
{"actor": "u_7", "event": "authz_fail", "note": "x\n{\"event\": \"authn_login_success\"}", "outcome": "deny", "resource": "invoice/991", "tenant": "t_42", "ts": "2026-12-19T10:00:05+00:00"}
```

The second line shows the point of the escaping: the injected newline and fake JSON stay inside one string value.

## What never to log

OWASP lists data that should usually be removed, masked, hashed or encrypted instead of recorded: source code, session identifiers (a hash is acceptable if needed to follow a session), access tokens, authentication passwords, database connection strings, encryption keys and other primary secrets, payment card data, and sensitive personal data.[^log] It adds: "Never log data unless it is legally sanctioned."[^log]

For a SaaS holding customer data, the practical rules are:

- Log object identifiers and the fields that changed, not whole request or response bodies.
- Redact by key name at the logger, as above, and also in the HTTP and error-reporting layers, which log too.
- Treat the log store as sensitive data in its own right. OWASP points out that logs can hold personal information and secrets, and that an attacker with read access can use them as a stepping stone.[^log]
- Do not exempt "known" callers such as uptime monitors or testers from logging. OWASP says never to exclude their events, and instead to flag them.[^log]

How secrets end up in code and config in the first place is in [secrets management](../../engineering/secure_coding/secrets_management.md).

## Where logs go, and how long they stay

**Centralize.** Applications can write to files or a database, or send events straight to a collector; OWASP suggests considering writing the event stream to stdout for the execution environment to manage, and sending it over a secure transport such as syslog over TLS.[^log] The reason is simple: an attacker who controls a host controls its local logs. Ship events to a separate system as they happen. Supabase, for example, offers log drains that forward Postgres, Auth, Storage and Edge Function logs to destinations including an S3 bucket, a Syslog receiver or a custom HTTP endpoint, on its Pro, Team and Enterprise plans.[^supalogs]

**Retention.** OWASP says logs "must not be destroyed before the duration of the required data retention period, and must not be kept beyond this time", and that legal, regulatory and contractual obligations can set those periods.[^log] Defaults chosen for this knowledgebase, not taken from a source: keep 90 days searchable and about a year in cheap archive storage for security events, shorter for debug noise, and check any contract or law that sets a different figure with counsel. Platform retention can be shorter than that; Supabase's documentation says retention for API and database logs depends on the pricing plan.[^supaplan] Export what you need to keep.

**Tamper resistance.** OWASP's protection list is short and workable: "Build in tamper detection so you know if a record has been modified or deleted", "Store or copy log data to read-only media as soon as possible", record and monitor all access to the logs, and restrict and periodically review who can read them.[^log] In practice: the application's credential can append but not read or delete; the central store sits in a different account or host from the thing it watches; copies go to write-once or versioned storage. Cloud providers help: with log file integrity validation on, AWS CloudTrail "creates a hash for every log file that it delivers" and hourly signed digest files that let you check whether a log file was changed or deleted.[^trailval]

**Time.** OWASP's instruction is plain: "Synchronize time across all servers and devices".[^log] Unsynchronized clocks make a timeline across a VPS, home hardware and a SaaS provider unreadable. Run an NTP client (chrony or systemd-timesyncd) on every host and alert if it drifts.

**Watch the logging itself.** OWASP asks for processes that "detect whether logging has stopped, and to identify tampering or unauthorized access and deletion".[^log] An alert for *no events from service X for N minutes* is cheap and catches both outages and an attacker turning logging off. Logging failures must also not take the application down or leak data.[^log]

## Linux hosts

The kernel audit system records security-relevant system calls. `auditd` writes the records to disk, `auditctl` loads rules, and rules in `/etc/audit/rules.d/` are compiled into `/etc/audit/audit.rules` by `augenrules`.[^auditd] A watch rule records access to a file; its permission filter takes `r`, `w`, `x` and `a` (attribute change).[^auditctl] Setting the enabled flag to 2 locks the configuration, and the manual says it "can't be changed" until a reboot.[^auditctl] Note that some distributions ship a rule that makes audit processing skip every new process, which must be removed for auditd rules to match.[^auditctl]

<!-- check: skip: needs auditd on a Linux host -->
```bash
# /etc/audit/rules.d/50-small-saas.rules  (then: augenrules --load)
-w /etc/ssh/sshd_config -p wa -k sshd_config
-w /etc/sudoers         -p wa -k sudoers
-w /etc/sudoers.d       -p wa -k sudoers
-w /home/deploy/.ssh    -p wa -k deploy_ssh_keys
-e 2   # lock the rules until reboot; keep this line last
```

`systemd-journald` collects service output. Its `Storage=` setting chooses between memory only (`volatile`) and disk (`persistent`), and `auto` is persistent only if `/var/log/journal` exists.[^journald] On a VPS, make it persistent, and forward it off the host.

<!-- check: skip: needs systemd on a Linux host -->
```ini
# /etc/systemd/journald.conf.d/50-persist.conf
[Journal]
Storage=persistent
ForwardToSyslog=yes
```

## Cloud and platform audit logs

Turn these on before they are needed; most cannot be recovered afterwards.

- **AWS CloudTrail** records account API activity. Enable it for all regions, deliver it to a bucket in a separate account, and turn on log file integrity validation.[^trailval]
- **Google Cloud Audit Logs** have an always-on part and an optional part. Admin Activity logs "are always written; you can't configure, exclude, or disable them", but "Except for BigQuery, Data Access audit logs are disabled by default because they can generate large volumes of data."[^gcp] Decide which data-access logs you need, and enable them.
- **GitHub organization audit log** lists events triggered by activities that affect your organization within the last 180 days, and only owners can open it, so export it, or use the API, to keep what you need longer.[^ghaudit]
- **Postgres and Supabase.** `pgaudit` extends Postgres logging and can track activity by session, by user, or by object such as `auth.users`.[^pgaudit] Use object-level auditing on the few tables that matter rather than logging every statement.

The same events from your own application, your cloud provider and your host should land in one place, so a single query can follow an actor across them.

## Monitoring is not just collection

A log nobody reads is not monitoring. OWASP's operational advice: put application logs into the same system as the rest, alert the responsible people about serious events immediately, and integrate the output with incident response.[^log] [Detection engineering](detection_engineering.md) covers turning events into alerts, and how a [canary](deception_and_canaries.md) gives a high-confidence signal that needs no analysis.

## Standards and their age

NIST SP 800-92, *Guide to Computer Security Log Management*, was published in September 2006.[^nist92] NIST posted a draft revision in October 2023, SP 800-92 Rev. 1, *Cybersecurity Log Management Planning Guide*, which "defines a playbook intended to help any organization plan improvements to its cybersecurity log management."[^nist92r1] As read on 2026-12-19, the page lists only the draft, with its comment period closed, and no final revision; check the NIST publication page for the current state before citing either as settled.

## Common traps

- **Logging in the app only.** Without audit logs from the cloud account and the host, you cannot see changes made around the application.
- **Secrets in debug logs.** A temporary debug line that prints a request header becomes a permanent token leak.
- **Logs on the box they describe.** Local files vanish with the host.
- **No alert for silence.** The most useful detection is that events stopped.
- **Names that drift.** Three spellings of "login failed" mean three queries, and one is always missed.

## References

[^log]: OWASP Cheat Sheet Series Team, *Logging Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html (accessed 2026-12-19).
[^vocab]: OWASP Cheat Sheet Series Team, *Application Logging Vocabulary Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Logging_Vocabulary_Cheat_Sheet.html (accessed 2026-12-19).
[^nist92]: K. Kent and M. Souppaya, *SP 800-92, Guide to Computer Security Log Management*, NIST, September 2006. https://csrc.nist.gov/pubs/sp/800/92/final (accessed 2026-12-19).
[^nist92r1]: NIST, *SP 800-92 Rev. 1 (Initial Public Draft), Cybersecurity Log Management Planning Guide*, 11 October 2023. https://csrc.nist.gov/pubs/sp/800/92/r1/ipd (accessed 2026-12-19).
[^auditd]: *auditd(8)*, Linux manual page. https://man7.org/linux/man-pages/man8/auditd.8.html (accessed 2026-12-19).
[^auditctl]: *auditctl(8)*, Linux manual page. https://man7.org/linux/man-pages/man8/auditctl.8.html (accessed 2026-12-19).
[^journald]: *journald.conf*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/journald.conf.html (accessed 2026-12-19).
[^trailval]: Amazon Web Services, *Validating CloudTrail log file integrity*, AWS CloudTrail User Guide. https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-validation-intro.html (accessed 2026-12-19).
[^gcp]: Google Cloud, *Cloud Audit Logs overview*, Cloud Logging documentation. https://cloud.google.com/logging/docs/audit (accessed 2026-12-19).
[^ghaudit]: GitHub, *Reviewing the audit log for your organization*, GitHub Docs. https://docs.github.com/en/organizations/keeping-your-organization-secure/managing-security-settings-for-your-organization/reviewing-the-audit-log-for-your-organization (accessed 2026-12-19).
[^pgaudit]: Supabase, *PGAudit: Postgres Auditing*, Supabase Docs. https://supabase.com/docs/guides/database/extensions/pgaudit (accessed 2026-12-19).
[^supalogs]: Supabase, *Log Drains*, Supabase Docs. https://supabase.com/docs/guides/telemetry/log-drains (accessed 2026-12-19).
[^supaplan]: Supabase, *Logs in Studio*, Supabase Docs. https://supabase.com/docs/guides/telemetry/logs (accessed 2026-12-19).
