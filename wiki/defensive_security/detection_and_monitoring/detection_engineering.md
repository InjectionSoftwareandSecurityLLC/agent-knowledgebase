---
title: Detection Engineering for a Small Team
summary: "How to turn security logs into a few trustworthy alerts: writing rules in the Sigma format, mapping them to MITRE ATT&CK, choosing what to detect with the Pyramid of Pain, a starter set for a multi-tenant SaaS, testing rules against sample events, and routing alerts so they are read."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/write_detections/SKILL.md
external:
  - path: ../../engineering/infrastructure/observability.md
    by: author
    summary: >
      General alerting practice for services (what to page on, dashboards).
      This article covers security detections only.
last_verified: 2026-12-19
---

# Detection Engineering for a Small Team

> **In short:** A detection is a written hypothesis about what an attack looks like in the logs you already collect. Write each as a small rule in a shared format (Sigma), tag it with the ATT&CK technique it covers, aim at attacker behaviour rather than throwaway indicators, test it against sample events, and send only the alerts a person will act on. Five to ten good rules beat a purchased rule pack nobody tuned.

This article starts where [security logging](security_logging_and_monitoring.md) ends: the events exist, now find the bad ones. How to respond to an alert is in the [incident response lifecycle](../incident_response/incident_response_lifecycle.md).

## Aim high on the Pyramid of Pain

David Bianco's Pyramid of Pain ranks the indicators you might detect by how much it hurts the attacker when you deny them. From the bottom: hash values, IP addresses, domain names, network and host artifacts, tools, and tactics, techniques and procedures (TTPs).[^pyramid] Hashes are accurate but trivial to change, since any change to a file "results in a completely different and unrelated hash value".[^pyramid] IP addresses are changed "with very little effort".[^pyramid] At the apex, "you are operating directly on adversary behaviors, not against their tools", and the attacker's only answer is to learn new behaviours.[^pyramid]

For a small team the lesson is practical. Blocklists of known-bad addresses are cheap and worth having, but they expire. Rules about behaviour on your own system last: *an admin loses their second factor*, *one key is refused in many tenants*, *a new key immediately exports everything*. They also need no threat-intelligence feed, only your own logs.

## The Sigma format

Sigma is an open, generic format for detection rules that a converter turns into the query language of whatever store you use.[^sigmarules] Writing rules once in Sigma keeps them reviewable in git and portable if you change log platforms. A rule has three parts: **detection** (what to look for, required), **logsource** (which logs, required), and **metadata** such as title, id, status, tags and level.[^sigmarules]

Key points from the Sigma documentation:

- The `id` should be a randomly generated version 4 UUID.[^sigmarules]
- `status` is one of `stable`, `test`, `experimental`, `deprecated`, `unsupported`.[^sigmarules]
- A YAML dictionary inside a selection means AND, a YAML list means OR.[^sigmarules]
- `condition` combines named selections, for example `(selection_one or selection_two) and not filter`.[^sigmarules]
- `level` is one of `critical`, `high`, `medium`, `low`, `informational`; Sigma says the high and critical rules "should trigger a dedicated alert", while low and medium ones suit a list or chart.[^sigmarules]
- `falsepositives` is documentation for the analyst; converters do not parse it, so filtering belongs in the condition.[^sigmarules]
- A logsource is not limited to vendor products: "Sigma does not restrict what a Sigma logsource can be defined as".[^sigmalogs] A custom `product: myapp` with a `service` per component fits your own application's events.

The rule below detects an MFA factor being removed or reset on an administrator account. It assumes the application logs an `authn_mfa_changed` event, one of the names this knowledgebase proposes beyond OWASP's vocabulary (see [security logging](security_logging_and_monitoring.md)). The script around it is a lint you can run in CI on every rule file: it checks the fields a rule must have and that the condition names a real selection. It does not replace `sigma check` from sigma-cli, but it needs only PyYAML.

<!-- check: run -->
```python
import uuid
import yaml

RULE = """
title: MFA Removed From Admin Account
id: 3f6c2a1e-8d4b-4b7e-9a52-1c0e7f5d2b61
status: experimental
description: A second factor was removed or reset on an account with an admin role
references:
  - https://attack.mitre.org/techniques/T1556/006/
author: example team
date: 2026-12-19
tags:
  - attack.persistence
  - attack.credential-access
  - attack.t1556.006
logsource:
  product: myapp
  service: auth
detection:
  selection:
    event: authn_mfa_changed
    change:
      - removed
      - reset
    target_role: admin
  condition: selection
falsepositives:
  - An admin replacing a lost phone through the documented support process
level: high
"""

REQUIRED = {"title", "id", "logsource", "detection"}
LEVELS = {"informational", "low", "medium", "high", "critical"}
STATUSES = {"stable", "test", "experimental", "deprecated", "unsupported"}


def lint(text):
    rule = yaml.safe_load(text)
    problems = []
    for key in sorted(REQUIRED - rule.keys()):
        problems.append(f"missing {key}")
    if "id" in rule:
        try:
            if uuid.UUID(rule["id"]).version != 4:
                problems.append("id is not a version 4 UUID")
        except ValueError:
            problems.append("id is not a UUID")
    if rule.get("level") not in LEVELS:
        problems.append("level not one of the five levels")
    if rule.get("status") not in STATUSES:
        problems.append("status not a known value")
    det = rule.get("detection", {})
    if "condition" not in det:
        problems.append("detection has no condition")
    else:
        names = {k for k in det if k != "condition"}
        if not any(n in det["condition"] for n in names):
            problems.append("condition names no selection")
    if not any(t.startswith("attack.t") for t in rule.get("tags", [])):
        problems.append("no ATT&CK technique tag")
    return problems


print(lint(RULE) or "ok")
print(lint(RULE.replace("level: high", "level: urgent")))
```

Output:

<!-- check: output -->
```
ok
['level not one of the five levels']
```

Counting across events needs a *correlation* rule. Sigma supports types including `event_count`, `value_count` (distinct values of a field), `temporal` and `temporal_ordered`, and the key is spelled `group-by` with a hyphen; an underscore is silently ignored.[^sigmacorr] This pair flags one actor refused in three or more tenants within ten minutes, the same logic as the test further down.

<!-- check: skip: needs sigma-cli to convert -->
```yaml
title: Access Denied
name: access_denied
logsource:
  product: myapp
  service: api
detection:
  selection:
    status:
      - 401
      - 403
  condition: selection
---
title: One Actor Denied Across Many Tenants
id: d7d86420-1745-4b9f-ac97-638fa0b49131
status: experimental
correlation:
  type: value_count
  rules:
    - access_denied
  group-by:
    - actor
  timespan: 10m
  condition:
    gte: 3
    field: tenant
level: high
```

Convert a rule with sigma-cli and a backend plugin for your store (Loki, Elasticsearch, Splunk and others); the sigma-cli documentation covers installing it, with `uvx` as the easiest way to run it without a permanent install.[^sigmastart] If your store is a hosted log service with its own rule language, writing the logic in Sigma first still gives you a reviewable, testable source of truth.

## Map to MITRE ATT&CK

MITRE ATT&CK is described by MITRE as "a globally-accessible knowledge base of adversary tactics and techniques based on real-world observations."[^attack] Tagging a rule with a technique tells a reader what the rule is for and shows which techniques you cover and which you do not. Sigma's `tags` field takes ATT&CK identifiers such as `attack.t1556.006`.[^sigmarules] Treat the map as a coverage checklist, not a score: one good rule per technique that matters to you is the goal, not a coloured matrix.

## A starter set for a multi-tenant SaaS

These six detections use logs from [security logging](security_logging_and_monitoring.md). The set and the thresholds are this knowledgebase's suggestions, not a standard; tune them against your own traffic. The ATT&CK column names the closest technique; where none fits cleanly the table says so.

| Detection | Signal | Closest ATT&CK technique |
|---|---|---|
| Admin login from a new country, or an impossible-travel pair | `authn_login_success` on an admin account with a country not seen in the last 30 days | T1078 Valid Accounts[^t1078] |
| MFA removed or reset on an admin or support account | `authn_mfa_changed` (see rule above) | T1556.006 Modify Authentication Process: Multi-Factor Authentication[^t1556] |
| One actor refused (401/403) in several tenants in minutes | `authz_fail` or HTTP status, grouped by actor | T1110 Brute Force covers guessing credentials[^t1110]; cross-tenant probing has no exact match, so tag only what is accurate |
| New API key followed by bulk export | `api_key_created` then `export_created` or many reads by that key within an hour | T1098 Account Manipulation[^t1098] and T1213 Data from Information Repositories[^t1213] |
| Outbound connection to a never-seen domain from an agent host | DNS or proxy logs for the host that runs agents, against a 30-day set of known domains | T1567 Exfiltration Over Web Service[^t1567] |
| Logging stopped or a monitor disabled | `sys_monitor_disabled`, or no events from a service for N minutes | Not mapped here; it is a meta-detection of the pipeline |

Two notes. The agent-host rule is strongest when the host is allowed to reach only a short list of destinations anyway ([network segmentation](../network_defense/network_segmentation.md)); then any new domain is by definition an event. And the first rule needs a place to get the countries seen before: a small table of (account, country, last seen) is enough, built from the same login events.

## Test every rule

A rule you have never seen fire is a guess. Three kinds of test are cheap:

1. **Unit tests with sample events.** Keep a few JSON events per rule: one that must alert, one near-miss that must not. Run them in CI. The sample below implements the cross-tenant rule in plain Python and tests an attack, a noisy single-tenant user, and a slow probe that stays outside the window.
2. **Replay history.** Run the converted query over the last weeks of real logs. Count the alerts; read every one. That count is your false-positive rate.
3. **Trigger it on purpose.** In a test tenant, do the thing (disable MFA on a test admin; use a key against another tenant) and confirm an alert arrives in the right place. This also tests routing.

<!-- check: run -->
```python
from collections import defaultdict
from datetime import datetime, timedelta


def cross_tenant_probe(events, window=timedelta(minutes=10), min_tenants=3):
    """Return the actors denied (401 or 403) in at least `min_tenants`
    different tenants within `window`."""
    by_actor = defaultdict(list)
    for e in events:
        if e["status"] in (401, 403):
            by_actor[e["actor"]].append((datetime.fromisoformat(e["ts"]), e["tenant"]))
    flagged = []
    for actor, hits in by_actor.items():
        hits.sort()
        for start, _ in hits:
            tenants = {t for when, t in hits if start <= when <= start + window}
            if len(tenants) >= min_tenants:
                flagged.append(actor)
                break
    return sorted(flagged)


def ev(minute, actor, tenant, status):
    return {"ts": f"2026-12-19T10:{minute}:00", "actor": actor,
            "tenant": tenant, "status": status}


attack = [ev("00", "k_9", "t1", 403), ev("01", "k_9", "t2", 403),
          ev("02", "k_9", "t3", 401), ev("03", "k_9", "t4", 403)]
noisy_user = [ev("00", "u_1", "t1", 403) for _ in range(20)]
slow = [ev("00", "k_5", "t1", 403), ev("30", "k_5", "t2", 403),
        ev("59", "k_5", "t3", 403)]

assert cross_tenant_probe(attack) == ["k_9"]
assert cross_tenant_probe(noisy_user) == []   # many denials, one tenant
assert cross_tenant_probe(slow) == []         # spread over an hour
print("3 detection tests passed")
```

Output:

<!-- check: output -->
```
3 detection tests passed
```

## Route alerts so they are read

Sigma's own guidance on levels is a good routing rule: levels high and critical "indicate an incident (if not a false positive)", and critical rules "should never trigger a false positive".[^sigmarules] Translate that into destinations:

- **Page a person** (phone, not email) for high and critical rules, and for canary alerts ([deception and canaries](deception_and_canaries.md)). Few rules should qualify; if more than a couple fire per week, tighten them.
- **A daily digest** for medium and low rules, read by one named person.
- **Dashboards only** for informational events.

OWASP warns that a checklist approach can lead to unnecessary "alarm fog" in which real problems go undetected.[^log] Fatigue is the failure mode of detection: when an alert is wrong twice, people stop reading it. So each rule has an owner, a note on what to do when it fires, and a review date; a rule that has only ever produced false alarms is tuned or deleted. Start new rules at a low level or in log-only mode and promote them when they have earned trust.

Test the path once a quarter: does an alert reach a human who knows what to do? If the answer depends on one person's phone being charged, write that down as a risk.

## Common traps

- **Detections for attacks you cannot see.** A rule needs the log source behind it; a rule for an event never logged never fires.
- **Indicator-only rules.** A list of bad IP addresses ages out in days.
- **Thresholds from a blog.** Your traffic sets the numbers.
- **Alerting to a shared channel.** Everyone assumes someone else will look.
- **No test for the rule's failure.** A broken field name makes a rule silently match nothing.

## References

[^pyramid]: D. Bianco, *The Pyramid of Pain*, Enterprise Detection & Response, 1 March 2013. https://detect-respond.blogspot.com/2013/03/the-pyramid-of-pain.html (accessed 2026-12-19).
[^sigmarules]: SigmaHQ, *Rules*, Sigma Detection Format documentation. https://sigmahq.io/docs/basics/rules.html (accessed 2026-12-19).
[^sigmalogs]: SigmaHQ, *Logsources*, Sigma Detection Format documentation. https://sigmahq.io/docs/basics/log-sources.html (accessed 2026-12-19).
[^sigmacorr]: SigmaHQ, *Correlations*, Sigma Detection Format documentation. https://sigmahq.io/docs/meta/correlations.html (accessed 2026-12-19).
[^sigmastart]: SigmaHQ, *Getting Started*, Sigma Detection Format documentation. https://sigmahq.io/docs/guide/getting-started.html (accessed 2026-12-19).
[^attack]: MITRE, *MITRE ATT&CK*. https://attack.mitre.org/ (accessed 2026-12-19).
[^t1078]: MITRE, *Valid Accounts, Technique T1078*, ATT&CK Enterprise. https://attack.mitre.org/techniques/T1078/ (accessed 2026-12-19).
[^t1556]: MITRE, *Modify Authentication Process, Technique T1556*, ATT&CK Enterprise, which lists the sub-technique T1556.006 Multi-Factor Authentication. https://attack.mitre.org/techniques/T1556/ (accessed 2026-12-19).
[^t1110]: MITRE, *Brute Force, Technique T1110*, ATT&CK Enterprise. https://attack.mitre.org/techniques/T1110/ (accessed 2026-12-19).
[^t1098]: MITRE, *Account Manipulation, Technique T1098*, ATT&CK Enterprise. https://attack.mitre.org/techniques/T1098/ (accessed 2026-12-19).
[^t1213]: MITRE, *Data from Information Repositories, Technique T1213*, ATT&CK Enterprise. https://attack.mitre.org/techniques/T1213/ (accessed 2026-12-19).
[^t1567]: MITRE, *Exfiltration Over Web Service, Technique T1567*, ATT&CK Enterprise. https://attack.mitre.org/techniques/T1567/ (accessed 2026-12-19).
[^log]: OWASP Cheat Sheet Series Team, *Logging Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html (accessed 2026-12-19).
