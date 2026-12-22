---
title: Threat Hunting for a Small Team
summary: "Hypothesis-driven threat hunting on a small team's budget: using MITRE ATT&CK and the Pyramid of Pain to pick targets, converting and matching Sigma rules with pySigma and sigma-cli, hunting Windows event logs with Chainsaw and Hayabusa, stacking Linux and cloud logs, and graduating hunts into permanent detections."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/hunt_threats/SKILL.md
external: []
last_verified: 2026-12-21
---

# Threat Hunting for a Small Team

> **In short:** Threat hunting is a scheduled, hypothesis-driven search for attacker behaviour that bypassed your existing alerts. Keep it small and concrete: pick one ATT&CK technique or newly exploited vulnerability that matches your stack, confirm you have the logs to see it, run a repeatable query (with `sigma-cli`, Chainsaw, Hayabusa, or frequency stacking), and turn anything worth keeping into a permanent Sigma rule or hardening fix.

Detection rules ([detection engineering](detection_engineering.md)) automate what you already know to look for; threat hunting looks for what you have not automated yet. The step-by-step workflow is the [hunt_threats](../../../skills/defensive_security/detection_and_monitoring/hunt_threats/SKILL.md) skill.

## Hypothesis-driven hunting

Ad-hoc log browsing wastes hours and produces no repeatable improvement. A small team gets better mileage from a one-hour weekly or post-advisory hunt built around a falsifiable hypothesis:

1. **Trigger.** Pick a high-value asset, a technique from [MITRE ATT&CK](detection_engineering.md#map-to-mitre-attack) high on the [Pyramid of Pain](detection_engineering.md#aim-high-on-the-pyramid-of-pain), or a newly exploited item in CISA's KEV catalog affecting software you run ([vulnerability prioritization](../vulnerability_management/vulnerability_prioritization.md)).
2. **Hypothesis.** State what an attacker doing that technique would leave behind in *your* environment—for example, *if someone achieved execution in a worker container, the app runtime would spawn a shell or curl binary*, or *if an IAM key was stolen, an API call would come from outside our CI and office egress ranges*.
3. **Telemetry check.** Confirm the needed log source exists before writing queries ([security logging](security_logging_and_monitoring.md), [endpoint telemetry](endpoint_telemetry.md), [network security monitoring](network_security_monitoring.md)). If the log is absent, the hunt immediately finds a logging gap.
4. **Search and stack.** Query for the behaviour or rank values by rarity (least-frequency *stacking*—rare parent-child process pairs, rare user agents, rare CloudTrail `userIdentity` callers).
5. **Close the loop.** Record what you checked and what came back. Never run the same manual hunt twice without automating the query or deciding the signal is too noisy to keep.

## Hunting with Sigma, pySigma, and sigma-cli

You do not need to write every hunt query from scratch. The `SigmaHQ/sigma` repository maintains "[a] continuously growing list of detection and hunting rules, peer reviewed by a community of professional Detection Engineers."[^sigma-readme] Many rules in the repository sit at `experimental` or `test` status—too noisy to page on directly, which makes them ideal starting queries for a manual hunt.

**`pySigma` and `sigma-cli`** (`SigmaHQ/pySigma` and `SigmaHQ/sigma-cli`, both LGPL-2.1) turn Sigma YAML into queries for your log platform (`sigma convert -t <backend> -p <pipeline> ...`) via installable backend plugins for Elasticsearch, OpenSearch, Splunk, and others.[^sigma-cli][^pysigma][^repos]

When logs live as exported JSON Lines, CSV, or Windows `.evtx` files without a running SIEM, `sigma-cli` can evaluate rules locally: its documentation notes that "Sigma CLI can match log events directly against Sigma rules with the matching engine of pySigma, without conversion into a query language."[^sigma-cli] That makes it practical for hunting over a week of downloaded CloudTrail or `auditd`/Laurel logs on a laptop.

<!-- check: skip: needs sigma-cli -->
```bash
# Run community hunting rules locally over exported JSON Lines logs
sigma match -p ecs_windows --product windows --category process_creation \
  -F jsonl -e exported_events.jsonl sigma/rules/windows/process_creation
```

## Offline Windows event log hunting: Chainsaw and Hayabusa

During an incident or periodic hunt on Windows endpoints without a live SIEM—or when collecting `.evtx` files via Velociraptor ([endpoint telemetry](endpoint_telemetry.md))—two fast Rust CLI tools scan raw Windows Event Logs locally:

- **Chainsaw** (`WithSecureLabs/chainsaw`, GPL-3.0) offers "a generic and fast method of searching through event logs for keywords, and by identifying threats using built-in support for Sigma detection rules, and via custom Chainsaw detection rules."[^chainsaw] Beyond `.evtx` files, Chainsaw parses `$MFT`, Shimcache/Amcache execution timelines, and SRUM databases, making it strong for broad post-compromise triage.[^chainsaw]
- **Hayabusa** (`Yamato-Security/hayabusa`) is a "Windows event log fast forensics timeline generator and threat hunting tool" written in Rust that compiles single-host or fleet-wide `.evtx` logs into CSV, JSON, or JSONL timelines and evaluates Sigma rules including v2 correlation rules.[^hayabusa] Note its license: Hayabusa is distributed under the Reciprocal Public License 1.5 (`RPL-1.5`), which imposes copyleft obligations on internal deployment modifications if you modify and deploy it for others—check the license text if you plan to customize or embed it.[^hayabusa-lic]

<!-- check: skip: needs chainsaw -->
```bash
# Hunt across collected Windows .evtx files using Sigma rules and Chainsaw's mapping
chainsaw hunt ./collected_evtx/ -s ./sigma/rules/ --mapping mappings/sigma-event-logs-all.yml
```

Choose **Chainsaw** when you want `.evtx` Sigma hunting alongside `$MFT`, Shimcache, and SRUM forensic artefacts; choose **Hayabusa** when you want a multi-threaded CSV/JSONL timeline across many hosts or Sigma v2 correlation support.

## Hunting Linux, cloud, and network logs

On a small Linux and cloud stack, most worthwhile hunts are simple aggregation queries over logs you already collect:

- **Linux processes (`auditd` + Laurel or Falco):** Group by `(parent_exe, exe)` over 7 days and inspect pairs seen fewer than three times—web servers or database engines suddenly spawning `/bin/sh`, `curl`, `python3`, or `nc` stand out immediately.
- **Persistence checks (`osquery` / Velociraptor):** Query `crontab`, `systemd_units`, `authorized_keys`, and `listening_ports` across hosts for entries added outside your configuration management window ([endpoint telemetry](endpoint_telemetry.md)).
- **Cloud control plane (CloudTrail / GCP Audit Logs):** Hunt for `CreateAccessKey`, `AssumeRole` from unexpected ASN/countries, `StopLogging`, or `ConsoleLogin` without MFA across the last 30 days.
- **Network traffic (Zeek + RITA):** Use RITA (`activecm/rita`, GPL-3.0) on Zeek logs to rank beaconing intervals, long connections, and DNS tunneling candidates ([network security monitoring](network_security_monitoring.md)).

## Stacking rare process pairs in Python

The script below demonstrates least-frequency stacking on JSON Lines process telemetry (such as Laurel or normalized endpoint logs) without requiring a SIEM. It counts `(parent_exe, exe)` pairs and surfaces the rarest executions first for analyst review.

<!-- check: run -->
```python
import json
from collections import Counter

EVENTS = [
    {"host": "web-1", "parent_exe": "/usr/sbin/nginx", "exe": "/usr/sbin/nginx", "argv": ["nginx"]},
    {"host": "web-1", "parent_exe": "/usr/sbin/nginx", "exe": "/usr/sbin/nginx", "argv": ["nginx"]},
    {"host": "web-2", "parent_exe": "/usr/sbin/nginx", "exe": "/usr/sbin/nginx", "argv": ["nginx"]},
    {"host": "app-1", "parent_exe": "/usr/bin/python3", "exe": "/usr/bin/python3", "argv": ["python3", "worker.py"]},
    {"host": "app-1", "parent_exe": "/usr/bin/python3", "exe": "/usr/bin/python3", "argv": ["python3", "worker.py"]},
    {"host": "web-2", "parent_exe": "/usr/sbin/nginx", "exe": "/bin/sh", "argv": ["sh", "-c", "id"]},
]

counts = Counter((e["parent_exe"], e["exe"]) for e in EVENTS)
rare = sorted(counts.items(), key=lambda item: (item[1], item[0]))

for (parent, child), n in rare:
    if n == 1:
        hits = [e for e in EVENTS if (e["parent_exe"], e["exe"]) == (parent, child)]
        print(f"count={n} {parent} -> {child} on {hits[0]['host']}: {hits[0]['argv']}")
```

Output:

<!-- check: output -->
```
count=1 /usr/sbin/nginx -> /bin/sh on web-2: ['sh', '-c', 'id']
```

## Graduating a hunt into a detection

A hunt only pays off permanently when its outcome changes the baseline:

1. **Confirmed compromise or policy breach.** Hand off immediately to [incident response](../incident_response/incident_response_lifecycle.md).
2. **True signal, repeatable query.** Turn the logic into a versioned Sigma rule ([detection engineering](detection_engineering.md)) with positive and negative test fixtures ([detection validation](detection_validation.md)), tuned at `medium` or `low` first until false positives are understood.
3. **Too noisy for an alert, real misconfiguration.** Fix the root cause instead—for example, remove unnecessary shells or compilers from containers ([container hardening](../hardening/container_hardening.md)), restrict outbound egress ([network segmentation](../network_defense/network_segmentation.md)), or add a missing log field ([security logging](security_logging_and_monitoring.md)).

## Where data leaves your control

Running `sigma-cli`, Chainsaw, Hayabusa, or local Python stacking scripts over exported logs keeps everything offline on your analyst workstation or jump host. Note that `sigma analyze attack` downloads and caches the MITRE ATT&CK STIX bundle from the internet unless `--attack-data` points to a local copy, and sending exported logs to external sandboxes or hosted LLM tools leaks internal hostnames, usernames, and any stray secrets in command lines ([what never to log](security_logging_and_monitoring.md#what-never-to-log)).[^sigma-cli]

## Tool landscape

Maturity is as of 2026-12-21 from each project's repository via the GitHub API (`archived` status, latest release tag and date, and last push date).[^repos]

| Tool | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| Sigma rules (`SigmaHQ/sigma`) | Community Sigma rule repository | Detection Rule License (DRL 1.1) / repository terms | SigmaHQ | `r2026-07-01`, 2026-07-09; active, commits to 2026-12-19[^repos] |
| pySigma | Python library for Sigma conversion and matching | LGPL-2.1[^repos] | SigmaHQ | `v2.5.0`, 2026-12-15; active[^repos] |
| sigma-cli | CLI to convert, match, and analyze Sigma rules | LGPL-2.1[^repos] | SigmaHQ | `v4.2.0`, 2026-12-13; active, commits to 2026-12-15[^repos] |
| Chainsaw | Fast Windows `.evtx`, MFT, Shimcache, SRUM hunter | GPL-3.0[^repos] | WithSecure Labs | `v2.18.1`, 2026-11-29; active, commits to 2026-12-12[^repos] |
| Hayabusa | Fast Windows `.evtx` timeline and Sigma v2 hunter | RPL-1.5[^hayabusa-lic] | Yamato Security | `v4.5.2`, 2026-12-08; active, commits to 2026-12-18[^repos] |
| RITA | Zeek log beacon and DNS tunnel hunter | GPL-3.0[^repos] | Active Countermeasures | `v5.1.2`, 2026-05-07; active, commits to 2026-12-17[^repos] |

## Common traps

- **Hunting without a hypothesis.** Scrolling through raw logs until something looks weird rarely catches real compromises and burns out the team.
- **Hunting data you do not have.** Verify the event source and fields exist before spending time crafting queries.
- **Running un-tuned community rules straight to a pager.** Treat SigmaHQ `experimental` rules as hunt queries first, then promote after testing against your own traffic.
- **Forgetting to save the hunt.** If a weekly hunt finds nothing useful or catches a real issue, log the query and outcome anyway—otherwise you repeat the same work next month.

## Further reading

- [Detection engineering](detection_engineering.md): turning a validated hunt into a Sigma rule and routing its alerts.
- [Detection validation](detection_validation.md): testing rules in CI and verifying telemetry with adversary emulation.
- [Endpoint telemetry](endpoint_telemetry.md) and [network security monitoring](network_security_monitoring.md): the host and wire sources behind most hunts.

## References

[^sigma-readme]: SigmaHQ, *README*, SigmaHQ/sigma repository. https://raw.githubusercontent.com/SigmaHQ/sigma/master/README.md (accessed 2026-12-21).
[^pysigma]: SigmaHQ, *README*, SigmaHQ/pySigma repository. https://raw.githubusercontent.com/SigmaHQ/pySigma/main/README.md (accessed 2026-12-21).
[^sigma-cli]: SigmaHQ, *README*, SigmaHQ/sigma-cli repository. https://raw.githubusercontent.com/SigmaHQ/sigma-cli/main/README.md (accessed 2026-12-21).
[^chainsaw]: WithSecure Labs, *README*, WithSecureLabs/chainsaw repository. https://raw.githubusercontent.com/WithSecureLabs/chainsaw/master/README.md (accessed 2026-12-21).
[^hayabusa]: Yamato Security, *README*, Yamato-Security/hayabusa repository. https://raw.githubusercontent.com/Yamato-Security/hayabusa/main/README.md (accessed 2026-12-21).
[^hayabusa-lic]: Yamato Security, *LICENSE.txt*, Yamato-Security/hayabusa repository. https://raw.githubusercontent.com/Yamato-Security/hayabusa/main/LICENSE.txt (accessed 2026-12-21).
[^repos]: Repository metadata (archived flag, license identifier, last push date) and latest release data retrieved via the GitHub API on 2026-12-21 for SigmaHQ/sigma, SigmaHQ/pySigma, SigmaHQ/sigma-cli, WithSecureLabs/chainsaw, Yamato-Security/hayabusa, and activecm/rita. https://github.com (accessed 2026-12-21).
