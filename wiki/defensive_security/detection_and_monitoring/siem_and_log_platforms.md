---
title: SIEM and Log Platforms for a Small Team
summary: "The landscape of platforms that collect, search and alert on security logs (Wazuh, Elastic Security, Security Onion, OpenSearch Security Analytics, Graylog, Grafana Loki, Microsoft Sentinel, Splunk, Datadog, Panther), how to choose between them by team size, hosting and cost, how logs get shipped, and how to control volume and retention."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/build_detection_stack/SKILL.md
external: []
last_verified: 2026-12-19
---

# SIEM and Log Platforms for a Small Team

> **In short:** A SIEM is a place where logs from many systems land, can be searched, and raise alerts. For a small team running Linux and cloud services, the realistic free choices are Wazuh (a SIEM and host agent in one) or a log store such as Grafana Loki or Elastic with detections written as Sigma rules; Security Onion is the pick when network traffic is the main concern. Hosted products (Microsoft Sentinel, Splunk, Datadog, Panther) trade money and data volume for not running anything. Whichever you choose, cost is driven by how much you ingest, so decide what to ingest first and filter before the data reaches the platform.

This article compares platforms and shippers. *What* to log is in [security logging and monitoring](security_logging_and_monitoring.md); turning logs into alerts is in [detection engineering](detection_engineering.md); the host and network sensors that feed a platform are in [endpoint telemetry](endpoint_telemetry.md) and [network security monitoring](network_security_monitoring.md). The procedure for picking and standing one up is the [build_detection_stack](../../../skills/defensive_security/detection_and_monitoring/build_detection_stack/SKILL.md) skill.

## What a platform has to do

Four jobs, which different products cover to different degrees:

1. **Collect and normalize.** Take logs from agents, syslog, cloud APIs and files and give the fields consistent names.
2. **Store and search.** Keep the data for the retention period and answer queries quickly.
3. **Detect.** Run rules, ideally ones you can write in a portable format ([Sigma](detection_engineering.md#the-sigma-format)), and raise alerts.
4. **Investigate and respond.** Cases, dashboards, enrichment, sometimes automated response.

A *logs-only* store (Loki) does jobs 1 and 2 and leaves detection to rules you run elsewhere. A full SIEM does all four. A platform that bundles sensors (Wazuh, Security Onion) also does the collecting at the source.

## The platforms

**Wazuh.** *Wazuh is a free and open source security platform that unifies XDR (Extended Detection and Response) and SIEM (Security Information and Event Management) capabilities*, in the project's own words.[^wazuh-gs] It has three central components and one universal agent, and its documentation includes file integrity monitoring, configuration assessment and vulnerability detection.[^wazuh-gs] The all-in-one install supports up to 100 endpoints and retains 90 days of findings; for 1 to 25 agents the documented hardware is 4 vCPU, 8 GB of RAM and 120 GB of storage.[^wazuh-qs] A hosted version exists: "Wazuh Cloud: The software as a service (SaaS) version of Wazuh", with a 14-day free trial.[^wazuh-gs] The code is under GPLv2, AGPLv3 and Apache 2.0 depending on the component.[^wazuh-lic] It is the best single default for a small team with a mixed Linux and Windows estate and no budget, because the agent, rules and dashboard come together.

**Elastic Security.** Elasticsearch, Kibana and the Elastic Agent form a general search stack with a security solution on top. The Kibana repository says its code is covered by a triple license (AGPL v3.0 only, SSPL v1 and Elastic License 2.0) unless a file header says otherwise, and the Elastic Agent repository is under Elastic License 2.0.[^kibana-lic][^agent-lic] Elastic's guide to detections describes a library of prebuilt rules that you enable by priority tactic and a place to build custom ones.[^elastic-det] Some response features depend on the subscription: the endpoint response-actions page says they "require the appropriate subscription in Elastic Stack or project feature tier in Serverless".[^elastic-resp] The subscriptions page lists anomaly-detection alert rules as available only on Platinum and Enterprise tiers and says Platinum is no longer sold to new customers.[^elastic-subs] Read that page before relying on a feature, because the free tier is real but narrower than the product pages suggest. It is a good choice if you want one search engine for logs, metrics and security, and are willing to run and size Elasticsearch.

**Security Onion.** *"Security Onion is a free and open platform built by defenders for defenders."* It bundles network visibility, host visibility, intrusion detection honeypots, log management and case management.[^so-about] It is the network-first option: it expects a tap or span port and runs Suricata and Zeek ([network security monitoring](network_security_monitoring.md)). The hardware is not small. A standalone deployment needs, in the documentation's words, "at minimum 24GB RAM, 4 CPU cores, and 200GB storage", and the same page suggests keeping no more than 30 days of hot indices.[^so-hw] The source repository carries the Elastic License 2.0.[^so-lic] Use it when you have a network to watch (an office, a lab, a colocated rack); it adds little if everything you run is in a public cloud.

**OpenSearch Security Analytics.** OpenSearch is the Apache-2.0 fork of the Elasticsearch search engine; its Security Analytics plugin ships rules and lets you import your own: "Security Analytics uses prepackaged, open source Sigma rules as a starting point for describing relevant log events."[^os-sa] Consider it if you already run OpenSearch (for example through a managed AWS service) and want Sigma-native detection without a license question. Its community and content are smaller than Wazuh's or Elastic's.

**Graylog.** A log management server whose open edition is described as "Collect, store, search, and analyze log data at your own pace.", with paid Enterprise and Security editions above it.[^graylog-page] The server source is under the Server Side Public License v1.[^graylog-lic] Choose it if its stream and pipeline model suits you; for security detections you will lean on the paid editions or on your own rules.

**Grafana Loki (logs only).** Loki "does not index the contents of the logs, but only indexes metadata about your logs as a set of labels for each log stream", and stores compressed chunks in object storage such as S3.[^loki] That is why it is cheap to run. The trade-off is that detection is not built in: you would write alert rules in LogQL, or convert Sigma rules with a pySigma backend ([threat hunting](threat_hunting.md)). Loki is AGPL-3.0.[^repos] Pick it when you already use Grafana, your logs are mostly application and cloud audit logs, and a few alerts matter more than a full SIEM.

**Hosted SIEMs.**

- *Microsoft Sentinel* bills on the data you ingest: "Pay-as-you-go is the default model, based on the actual data volume stored", with commitment tiers that start at 100 GB per day, and a trial in which "the first 10 GB/day ingested using the Analytics logs plan is free for 31 days".[^sentinel] It also has a cheaper data-lake tier for data you rarely query.[^sentinel] It makes sense if you live in Microsoft 365, Entra ID and Azure; it is a poor fit for a solo Linux operator.
- *Splunk* and *Datadog Cloud SIEM* are established commercial products with Sigma backends or equivalent content; Datadog documents a free trial of Cloud SIEM.[^datadog] Both are metered, so get a current quote and compare what each one meters (ingested volume, analysed volume or hosts) against your own volume estimate before you commit.
- *Panther* describes itself as detection-as-code on an open data lake on Snowflake or Databricks that you own.[^panther] It suits a team that already has a warehouse and wants rules in git.

For a small team the real cost of hosted SIEMs is the first surprise bill: log volume grows silently. Set a daily ingest cap or alert on volume before turning on a noisy source.

## How to choose

| Situation | Start with | Why |
|---|---|---|
| Solo operator or two to five people, Linux VPSs and a cloud account, no budget | Wazuh all-in-one, or Loki plus Grafana with a few alert rules | Free, one machine, agent and rules included (Wazuh) or lowest storage cost (Loki) |
| Mixed Windows and Linux endpoints you must watch for malware and persistence | Wazuh, or Elastic Security | Both have agents and prebuilt detections; Wazuh needs no subscription |
| Network is the thing to watch (office, lab, colo) | Security Onion | Sensors, packet capture and case management in one install |
| Already a Microsoft 365 and Azure shop | Microsoft Sentinel | Connectors for your existing logs, pay by volume |
| You must retain logs for compliance and rarely query them | Cheap object storage plus Loki, or Sentinel's data-lake tier | Storage cost dominates |
| You want your detections portable | Write them in Sigma and convert for whatever you pick | Avoids lock-in |

Three further rules of thumb, which are this knowledgebase's judgment rather than a source's:

- **Time to run it counts.** A self-hosted SIEM needs patching, disk monitoring and backups like any service. If nobody will own it, a hosted option is safer than a neglected one.
- **Start with one node.** Wazuh's single server serves 100 endpoints by the vendor's own table; do not design a cluster first.
- **Protect the platform.** It holds logs from everything, so it is a target. Put it behind your zero-trust access path ([zero trust architecture](../identity_and_access/zero_trust_architecture.md)) and keep the application's credential append-only, as the logging article advises.

## Shipping logs

A shipper reads logs on each host and sends them on. Choose it separately from the platform when you want to filter or route.

- **Vector** is "built in Rust" and is maintained by Datadog's Community Open Source Engineering team.[^vector] It has sources for files and journald, a transform language (VRL) and sinks for Loki, Elasticsearch and S3, which is why it works as a neutral router.[^vector-docs] MPL-2.0.[^repos]
- **Fluent Bit** is "a CNCF graduated project under the umbrella of Fluentd" and "an open source telemetry agent that processes logs, metrics, traces, and profiles".[^fluentbit] Apache-2.0.[^repos] A common choice in Kubernetes.
- **Elastic Agent and Beats** feed Elasticsearch and Elastic Security; Beats are Apache-2.0 outside the `x-pack` folder, which is under the Elastic License.[^beats-lic]
- **The Wazuh agent** ships host events to the Wazuh server; it is not a general shipper.
- **Grafana Alloy** is the agent the Loki documentation names for pushing streams to Loki.[^loki]

Filtering at the shipper is the cheapest control you have: events dropped there are never stored. The sample is a Vector configuration that reads the journal, keeps only authentication-related units, tags events, and writes them to Loki and to an S3 bucket for the archive. It is parsed as TOML by the check but not run against Vector.

<!-- check: skip: needs vector -->
```toml
# /etc/vector/vector.toml
[sources.journal]
type = "journald"
include_units = ["sshd.service", "sudo.service"]

[transforms.tag]
type = "remap"
inputs = ["journal"]
source = '''
.env = "prod"
.host_role = "app"
'''

[sinks.loki]
type = "loki"
inputs = ["tag"]
endpoint = "https://loki.internal.example:3100"
encoding.codec = "json"
labels.env = "{{ env }}"
labels.host_role = "{{ host_role }}"

[sinks.archive]
type = "aws_s3"
inputs = ["tag"]
bucket = "example-security-archive"
region = "eu-west-1"
key_prefix = "journal/date=%F/"
compression = "gzip"
encoding.codec = "json"
```

Key names above are taken from Vector's reference pages for the journald source, the remap transform and the Loki and S3 sinks;[^vector-docs] validate the file with Vector's own `validate` command before use.

## Retention and cost control

Cost follows volume, so estimate it before you ingest. The script below is a calculator with placeholder numbers: replace the sources and sizes with counts from one week of your own logs. The overhead and compression factors are assumptions, not measured values.

<!-- check: run -->
```python
# Rough log volume and storage estimate. Every number below is a placeholder:
# replace it with a count from your own logs after one week of collection.
SOURCES = [
    # name, events per day, average bytes per event
    ("app_auth_and_audit", 200_000, 600),
    ("cloudtrail", 500_000, 1_200),
    ("linux_auditd_laurel", 2_000_000, 900),
    ("vpc_flow_logs", 20_000_000, 250),
    ("web_proxy_access", 5_000_000, 500),
]
HOT_DAYS = 90        # searchable
ARCHIVE_DAYS = 365   # cheap object storage
HOT_FACTOR = 1.2     # index + replicas overhead vs raw size (assumption)
ARCHIVE_COMPRESSION = 0.1  # compressed size vs raw size (assumption)


def gb(n_bytes):
    return n_bytes / 1e9


total = 0.0
for name, events, size in SOURCES:
    per_day = gb(events * size)
    total += per_day
    print(f"{name:22s} {per_day:7.2f} GB/day")
hot = total * HOT_DAYS * HOT_FACTOR
archive = total * ARCHIVE_DAYS * ARCHIVE_COMPRESSION
print(f"{'total raw':22s} {total:7.2f} GB/day")
print(f"hot, {HOT_DAYS} days: {hot:.0f} GB   archive, {ARCHIVE_DAYS} days: {archive:.0f} GB")
big = max(SOURCES, key=lambda s: s[1] * s[2])
share = big[1] * big[2] / (total * 1e9)
print(f"largest source: {big[0]} is {share:.0%} of volume")
```

Output:

<!-- check: output -->
```
app_auth_and_audit        0.12 GB/day
cloudtrail                0.60 GB/day
linux_auditd_laurel       1.80 GB/day
vpc_flow_logs             5.00 GB/day
web_proxy_access          2.50 GB/day
total raw                10.02 GB/day
hot, 90 days: 1082 GB   archive, 365 days: 366 GB
largest source: vpc_flow_logs is 50% of volume
```

With these made-up numbers one source, network flow logs, is half of the volume while holding the least security value per byte for a small team. That pattern is common and is why the order below matters. Levers, in order of effect:

1. **Ingest the high-value sources first.** In this knowledgebase's judgment: identity and authentication events, cloud audit logs (CloudTrail and the equivalents in [security logging](security_logging_and_monitoring.md#cloud-and-platform-audit-logs)), host authentication and process execution, your application's own audit events ([application logs matter most](security_logging_and_monitoring.md#application-logs-matter-most)), then DNS and proxy logs, and last bulk network flow data.
2. **Filter and trim at the shipper.** Drop debug and health-check noise, remove fields nobody queries, and for flow logs keep rejected traffic and sample accepted traffic.
3. **Tier the storage.** Keep 30 to 90 days searchable and the rest compressed in object storage; the 30-day hot guidance from Security Onion's documentation is one data point.[^so-hw] Loki and Sentinel's data-lake tier exist for this reason.[^loki][^sentinel]
4. **Cap and alert on volume.** A sudden rise is often a misconfigured service, and sometimes an attack.
5. **Never trim what the detections need.** Authentication, authorization and admin events stay at full fidelity, as the [security logging skill](../../../skills/defensive_security/detection_and_monitoring/security_logging/SKILL.md) says.

## Where data leaves your control

A self-hosted platform keeps logs on your machines, but check what it contacts. Wazuh's console offers a CTI service that supplies detection content and vulnerability intelligence that a deployment synchronizes, so the manager makes outbound requests.[^wazuh-gs] Hosted SIEMs receive your logs by definition: logs contain usernames, addresses and sometimes tokens that slipped through ([what never to log](security_logging_and_monitoring.md#what-never-to-log)). Treat a hosted SIEM as a processor of personal data and record it in your vendor register ([manage vendors and DPAs](../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md)).

## Tool landscape

Maturity is as of 2026-12-19, from each project's repository (latest release date, archived status). "Maintainer" is the organization named in the project's documentation or repository.

| Tool | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| Wazuh | SIEM and XDR with host agent | GPLv2, AGPLv3, Apache 2.0 by component[^wazuh-lic] | Wazuh Inc. | v5.0.0, 2026-12-15; active, not archived[^repos] |
| Elastic Security (Kibana, Elastic Agent) | Search stack with security solution | AGPL, SSPL and Elastic License 2.0 (Kibana); Elastic License 2.0 (Agent)[^kibana-lic][^agent-lic] | Elastic | v9.6.0, 2026-12-07; active[^repos] |
| Elastic prebuilt rules (detection-rules) | Elastic's detection rule library | Elastic License 2.0[^repos] | Elastic | dev-v3.0.0, 2026-09-25; commits to 2026-12-19[^repos] |
| Security Onion | Network-first SIEM and sensor distribution | Elastic License 2.0[^so-lic] | Security Onion Solutions | 3.5.0-20261208, 2026-12-09; active[^repos] |
| OpenSearch Security Analytics | Sigma-based detection plugin for OpenSearch | Apache-2.0[^repos] | OpenSearch project | No GitHub release entry; commits to 2026-12-16[^repos] |
| Graylog | Log management server | Server Side Public License v1[^graylog-lic] | Graylog | No GitHub release entry; commits to 2026-12-19[^repos] |
| Grafana Loki | Label-indexed log store | AGPL-3.0[^repos] | Grafana Labs | v3.7.11, 2026-11-27; active[^repos] |
| Vector | Log and metrics pipeline | MPL-2.0[^repos] | Datadog[^vector] | v0.64.0, 2026-12-14; active[^repos] |
| Fluent Bit | Log and telemetry agent | Apache-2.0[^repos] | CNCF graduated project[^fluentbit] | v5.2.2, 2026-12-15; active[^repos] |
| Microsoft Sentinel | Hosted SIEM on Azure | Commercial | Microsoft | Hosted service, billed per GB[^sentinel] |
| Splunk, Datadog Cloud SIEM, Panther | Hosted or commercial SIEMs | Commercial | Vendors | Hosted services; Panther's older open-source repository was not found under `panther-labs/panther` on 2026-12-19[^repos] |

## Common traps

- **Buying a platform before knowing the volume.** Run the estimate first.
- **Ingesting everything "just in case".** Flow logs and debug logs bury the few events that matter.
- **No owner.** A self-hosted SIEM that nobody patches becomes the easiest host to compromise.
- **Alerts without logs.** A rule needs the log source behind it; see [detection engineering](detection_engineering.md#common-traps).
- **Paid-feature surprise.** Check the free tier of Elastic, Graylog and Wazuh features against the one you need, in the vendor's own table.

## Further reading

- [Security logging and monitoring](security_logging_and_monitoring.md): what events to log and keep.
- [Detection engineering](detection_engineering.md): writing and testing rules in Sigma.
- [Vulnerability prioritization](../vulnerability_management/vulnerability_prioritization.md): the vulnerability findings that Wazuh and other platforms report need ranking too.

## References

[^wazuh-gs]: Wazuh, *Getting started with Wazuh*, Wazuh documentation. https://documentation.wazuh.com/current/getting-started/index.html (accessed 2026-12-19).
[^wazuh-qs]: Wazuh, *Quickstart*, Wazuh documentation. https://documentation.wazuh.com/current/quickstart.html (accessed 2026-12-19).
[^wazuh-lic]: Wazuh Inc., *LICENSE*, wazuh/wazuh repository. https://github.com/wazuh/wazuh/blob/main/LICENSE (accessed 2026-12-19).
[^kibana-lic]: Elastic, *LICENSE.txt*, elastic/kibana repository. https://github.com/elastic/kibana/blob/main/LICENSE.txt (accessed 2026-12-19).
[^agent-lic]: Elastic, *LICENSE.txt*, elastic/elastic-agent repository. https://github.com/elastic/elastic-agent/blob/main/LICENSE.txt (accessed 2026-12-19).
[^beats-lic]: Elastic, *LICENSE.txt*, elastic/beats repository. https://github.com/elastic/beats/blob/main/LICENSE.txt (accessed 2026-12-19).
[^elastic-det]: Elastic, *Detections and alerts*, Elastic Docs. https://www.elastic.co/docs/solutions/security/detect-and-alert (accessed 2026-12-19).
[^elastic-resp]: Elastic, *Endpoint response actions*, Elastic Docs. https://www.elastic.co/docs/solutions/security/endpoint-response-actions (accessed 2026-12-19).
[^elastic-subs]: Elastic, *Elastic self-managed subscriptions*. https://www.elastic.co/subscriptions (accessed 2026-12-19).
[^so-about]: Security Onion Solutions, *About*, Security Onion Documentation 2.4. https://docs.securityonion.net/en/2.4/about.html (accessed 2026-12-19).
[^so-hw]: Security Onion Solutions, *Hardware Requirements*, Security Onion Documentation 2.4. https://docs.securityonion.net/en/2.4/hardware.html (accessed 2026-12-19).
[^so-lic]: Security Onion Solutions, *LICENSE*, Security-Onion-Solutions/securityonion repository. https://github.com/Security-Onion-Solutions/securityonion/blob/3/main/LICENSE (accessed 2026-12-19).
[^os-sa]: OpenSearch Project, *About Security Analytics*, OpenSearch Documentation. https://docs.opensearch.org/latest/security-analytics/ (accessed 2026-12-19).
[^graylog-page]: Graylog, *Graylog Open and editions*. https://graylog.org/products/source-available/ (accessed 2026-12-19).
[^graylog-lic]: Graylog, *LICENSE*, Graylog2/graylog2-server repository. https://github.com/Graylog2/graylog2-server/blob/master/LICENSE (accessed 2026-12-19).
[^loki]: Grafana Labs, *Loki overview*, Grafana Loki documentation. https://grafana.com/docs/loki/latest/get-started/overview/ (accessed 2026-12-19).
[^sentinel]: Microsoft, *Plan costs and understand pricing and billing*, Microsoft Sentinel, Microsoft Learn. https://learn.microsoft.com/en-us/azure/sentinel/billing (accessed 2026-12-19).
[^datadog]: Datadog, *Cloud SIEM*, Datadog documentation. https://docs.datadoghq.com/security/cloud_siem.md (accessed 2026-12-19).
[^panther]: Panther Labs, *Panther platform*. https://panther.com/pricing (accessed 2026-12-19).
[^vector]: Datadog, *README*, vectordotdev/vector repository. https://raw.githubusercontent.com/vectordotdev/vector/master/README.md (accessed 2026-12-19); Vector, *Vector*. https://vector.dev/ (accessed 2026-12-19).
[^vector-docs]: Vector, *Remap with VRL*, *JournalD*, *Loki* and *AWS S3* reference pages. https://vector.dev/docs/reference/configuration/transforms/remap/ ; https://vector.dev/docs/reference/configuration/sources/journald/ ; https://vector.dev/docs/reference/configuration/sinks/loki/ ; https://vector.dev/docs/reference/configuration/sinks/aws_s3/ (accessed 2026-12-19).
[^fluentbit]: Fluent Bit, *What's Fluent Bit?*, Fluent Bit manual. https://docs.fluentbit.io/manual/about/what-is-fluent-bit (accessed 2026-12-19).
[^repos]: Repository metadata (license identifier, archived flag, last push) and latest-release data read through the GitHub API on 2026-12-19 for wazuh/wazuh, elastic/kibana, elastic/beats, elastic/elastic-agent, elastic/detection-rules, Security-Onion-Solutions/securityonion, opensearch-project/security-analytics, Graylog2/graylog2-server, grafana/loki, vectordotdev/vector, fluent/fluent-bit and panther-labs/panther (not found). https://github.com (accessed 2026-12-19).