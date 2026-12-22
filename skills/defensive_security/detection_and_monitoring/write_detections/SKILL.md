---
name: write_detections
description: >
  Write, test and route security detection rules in the Sigma format for a
  small team, with ATT&CK tags and a starter set for a multi-tenant SaaS. Use
  when turning logs into alerts, reviewing noisy alerts, or setting up alert
  routing.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/detection_engineering.md
external: []
---

# Write Detections

**Use this when:** security events are being logged ([security_logging](../security_logging/SKILL.md)) and someone must find the bad ones. Scope: a small team with one log store.
## Rules
- Every rule is a file in git: Sigma YAML, with `title`, a random v4 UUID `id`, `status`, `logsource`, `detection`, `falsepositives`, `level` and ATT&CK `tags`.
- Prefer behaviour over indicators: detect *what the attacker does on your system*, not a list of addresses or hashes.
- A rule needs a log source that exists. No event logged, no rule.
- Each rule has an owner, a note on what to do when it fires, and a review date.
- Every rule ships with two sample events: one that must alert and one near-miss that must not. Run them in CI.
- Only `high` and `critical` rules page a person. Medium and low go to a daily digest read by a named person.
- A rule that has only produced false alarms is tuned or deleted.

## Steps
1. Pick the behaviour and the techniques it maps to (ATT&CK id in `tags`).
2. Write the Sigma rule; use a custom `logsource` (`product: myapp`) for your own events; use a correlation rule (`value_count`, `event_count`) for "many X in a window", with `group-by` spelled with a hyphen.
3. Lint it (required fields, UUID, level, condition names a selection) and convert with sigma-cli and the backend for your store.
4. Replay the last weeks of real logs through it; read every hit; note the false-positive count.
5. Trigger it once on purpose in a test tenant and confirm the alert reaches the right person.
6. Start at a lower level or in log-only mode; promote after it has earned trust.
7. Review all rules quarterly.

## Starter set (tune the thresholds to your traffic)
- Admin login from a new country or an impossible-travel pair.
- MFA removed or reset on an admin or support account.
- One actor refused (401/403) in three or more tenants within ten minutes.
- New API key followed by a bulk export within an hour.
- Outbound connection to a never-seen domain from an agent host.
- Logging stopped or a monitor disabled.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Portable detection rule format | Sigma YAML (`SigmaHQ/sigma`) | Native SIEM rules (KQL, SPL, LogQL) | DRL 1.1; store rules in git with UUIDv4 `id` and ATT&CK `tags` |
| Rule conversion & CI matching | `sigma-cli` (`pySigma`) | OpenSearch Security Analytics (native Sigma); Hayabusa (offline EVTX) | LGPL-2.1; install backend plugin for Elasticsearch, Splunk, OpenSearch, etc. |
| ATT&CK coverage mapping | `sigma analyze attack` | MITRE ATT&CK Navigator (Apache-2.0) | `sigma-cli` caches STIX data online unless `--attack-data` is local |
| Reference rule libraries | `SigmaHQ/sigma` | Elastic `detection-rules` (Elastic License 2.0); Splunk `security_content` (Apache-2.0) | Tune against your own logs; never enable bulk packs straight to a pager |

## Decisions
- If a rule fires more than a couple of times a week and nobody acts → raise the threshold or lower its level.
- If a rule needs context you do not log → add the log field first.
- If an agent host should reach only a short list of destinations → block everything else ([segment_network](../../network_defense/segment_network/SKILL.md)); a new destination is then an event.
- If a detection needs a service you do not run (EDR, SIEM) → write the rule against what you have and note the gap.
- If unsure → grill the maintainer.
