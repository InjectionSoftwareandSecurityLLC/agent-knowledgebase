---
title: Network Security Monitoring for a Small Team
summary: "Watching network traffic with Zeek, Suricata, Arkime, Security Onion, RITA and cloud flow logs: where to tap (SPAN/TAP, cloud mirroring vs. flow logs), what encrypted traffic hides, how JA4+ fingerprinting works without decrypting, and when a small cloud team does not need packet capture."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/monitor_network_traffic/SKILL.md
external: []
last_verified: 2026-12-21
---

# Network Security Monitoring for a Small Team

> **In short:** Network monitoring sees what hosts do on the wire, including unmanaged devices and processes that try to hide on disk. For a small team running exclusively in public cloud or serverless, start with VPC Flow Logs, DNS logs, and reverse-proxy logs rather than packet capture. When you run an office, home lab, or colocated rack—or need deep protocol inspection—pair **Zeek** (structured protocol logs) with **Suricata** (signature IDS alerts), add **Arkime** only if you need searchable PCAP retention, or deploy **Security Onion** to bundle them together.

This article sits alongside [endpoint telemetry](endpoint_telemetry.md) and [network segmentation](../network_defense/network_segmentation.md); where the resulting logs land is in [SIEM and log platforms](siem_and_log_platforms.md). The step-by-step procedure is the [monitor_network_traffic](../../../skills/defensive_security/detection_and_monitoring/monitor_network_traffic/SKILL.md) skill.

## What network monitoring sees—and what it misses

Host agents only report from machines where an agent runs and stays intact. Network monitoring watches traffic from outside the host:

- **Unmanaged and IoT devices** (routers, printers, cameras, appliances) that cannot run an agent.
- **Unauthorized egress and C2 beaconing**, even if an intruder disabled local host logging.
- **Lateral movement and scanning** across subnets (port scans, SMB/RDP sweeps, unexpected DNS resolvers).

Its blind spot is encryption and serverless boundaries. Inside modern TLS, payload inspection without decryption sees only IP headers, ports, timing, byte counts, and unencrypted handshake metadata. And if your product runs on managed SaaS, PaaS, or serverless functions with no virtual network interface you control, application and cloud audit logs ([security logging](security_logging_and_monitoring.md)) are your primary record.

## Where to tap: cloud flow logs vs. packet mirrors

Picking the collection point matters more than picking the analyzer.

| Environment | Practical collection point | What you get | Cost and effort |
|---|---|---|---|
| Public cloud SaaS (AWS, GCP) | **VPC Flow Logs** + DNS query logs + reverse-proxy access logs | Accepted/rejected 5-tuples, byte/packet counts, domain lookups | Low effort; volume charges apply—sample accepted flows or filter at ingest |
| Cloud workload needing deep inspection | **VPC Traffic Mirroring** (or equivalent) to a Suricata/Zeek target | Full packets from an ENI before the OS can tamper with them | High cost (extra traffic + sensor VM); reserve for high-value subnets or incident response |
| Office, home lab, or colocated rack | Managed switch **SPAN/mirror port** or an inline **network TAP** | Full copy of east-west and north-south frames | One-time hardware/switch setup; requires dedicated sensor NIC |
| Single Linux host / VPS | Local `tcpdump` on demand, or host firewall + `ss`/eBPF socket telemetry | Short captures during triage without permanent PCAP storage | Zero extra infrastructure |

**Cloud flow logs first.** AWS describes VPC Flow Logs as a feature that captures information about IP traffic going to and from network interfaces in a VPC, collected "outside of the path of your network traffic, and therefore does not affect network throughput or latency."[^aws-flow] Flow logs record metadata only (source/destination IP, ports, protocol, packets, bytes, accept/reject), never payloads. Because flow logs easily become half of a small team's log bill ([retention and cost control](siem_and_log_platforms.md#retention-and-cost-control)), start by logging rejected flows and high-value subnets, or summarize them before shipping.

**When to mirror packets.** AWS VPC Traffic Mirroring copies packets from an elastic network interface to out-of-band monitoring appliances, supporting filters and packet truncation so you extract only the traffic of interest.[^aws-mirror] On-premises, connect a dedicated promiscuous capture interface (no IP address assigned on the capture NIC) to a switch SPAN port or passive network TAP at the perimeter or core router, so you see both north-south internet traffic and east-west traffic between VLANs ([network segmentation](../network_defense/network_segmentation.md)).

## The core NSM tools

**Zeek** (`zeek/zeek`, BSD-3-Clause) is a passive network traffic analyzer rather than an alerting IDS.[^zeek-lic] In its own words, "Zeek ships with analyzers for many protocols, enabling high-level semantic analysis at the application layer" and "keeps extensive application-layer state about the network it monitors and provides a high-level archive of a network's activity."[^zeek-readme] Instead of storing raw packets forever, Zeek writes structured logs—`conn.log` for connections, `dns.log` for queries, `ssl.log`, `http.log`, `files.log`, and more—often in JSON for easy ingestion into a SIEM.[^zeek-docs]

**Suricata** (`OISF/suricata`, GPL-2.0) is maintained by the non-profit Open Information Security Foundation (OISF) and provides "real-time intrusion detection (IDS), inline intrusion prevention (IPS), network security monitoring (NSM), and offline pcap processing in a single engine."[^suricata-what] Where Zeek excels at rich protocol logs for hunting and forensics, Suricata excels at matching known malicious traffic patterns using signature rulesets (such as Emerging Threats Open) managed via its bundled `suricata-update` tool, outputting EVE JSON alerts alongside protocol metadata.[^suricata-what][^suricata-update]

**Security Onion** bundles Zeek, Suricata, log storage, and case management into one platform; see [SIEM and log platforms](siem_and_log_platforms.md) for its hardware floor (24 GB RAM minimum) and when to pick the bundle over standalone sensors.

**Arkime** (`arkime/arkime`, Apache-2.0) is "a large scale, open-source network analysis and packet capture system" that stores and indexes full PCAPs for web search and Wireshark export.[^arkime] Because full packet capture burns disk rapidly and retains sensitive payloads, most small teams start with Zeek and Suricata metadata and add Arkime (or short rotating `tcpdump` ring buffers) only when compliance or deep forensics demands raw packets.

**RITA** (`activecm/rita`, GPL-3.0) ingests Zeek logs in TSV or JSON format to hunt for beaconing, long-lived connections, DNS tunneling, and known-bad domains via threat intel feeds.[^rita][^repos] It is a natural add-on once you already generate Zeek logs.

## Encrypted traffic limits and JA4+ fingerprinting

With TLS 1.3 encrypting certificates and extensions such as Encrypted Client Hello (ECH) hiding server names in newer deployments, payload inspection cannot read HTTPS bodies without terminating TLS at a proxy. **Passive fingerprinting** extracts metadata from the unencrypted portions of handshakes and TCP headers instead.

**JA4+** (`FoxIO-LLC/ja4`) is a suite of human- and machine-readable network fingerprinting methods by FoxIO covering TLS clients (`JA4`), TLS servers (`JA4S`), HTTP clients (`JA4H`), X.509 certificates (`JA4X`), SSH (`JA4SSH`), and TCP (`JA4T`).[^ja4-readme] Rather than hashing raw ClientHello bytes like legacy JA3, JA4 groups readable prefixes (protocol, TLS version, SNI presence, cipher count, extension count, ALPN) with truncated SHA-256 hashes of sorted ciphers and extensions—meaning two connections with the same TLS stack produce the same fingerprint without decrypting traffic.

Check licensing before embedding JA4+: the core `JA4` TLS client specification is BSD-3-Clause, whereas the extended `JA4+` suite (`JA4S`, `JA4H`, `JA4X`, etc.) is published under the **FoxIO License 1.1**, which permits personal use, research, and internal business use while excluding commercial SaaS or managed-service redistribution.[^ja4-readme][^ja4-lic] Arkime, Zeek (via plugin), Wireshark, and Suricata all document JA4/JA4+ support.[^ja4-readme]

**Limits of fingerprinting.** Common browsers and shared HTTP libraries (`curl`, Go `net/http`, Python `urllib3`) share identical fingerprints across benign and malicious traffic. Treat a JA4 mismatch—for example, a process claiming a browser `User-Agent` that emits a Python or Go TLS fingerprint, or a rare JA4 seen on only one server—as a hunting lead rather than an automatic page-worthy alert.

## Spot-checking Zeek-style connection logs

Even without a full SIEM, a few lines of Python over Zeek's JSON `conn.log` or `dns.log` can surface suspicious external beacons (many uniform-interval connections) or DNS probing (high NXDOMAIN counts from one internal host). The sample below runs locally against synthetic records.

<!-- check: run -->
```python
import json
from collections import Counter

CONN_AND_DNS_SAMPLE = [
    json.dumps({"log": "dns", "src": "10.0.2.15", "qname": "a1b2.example.invalid", "rcode": "NXDOMAIN"}),
    json.dumps({"log": "dns", "src": "10.0.2.15", "qname": "c3d4.example.invalid", "rcode": "NXDOMAIN"}),
    json.dumps({"log": "dns", "src": "10.0.2.15", "qname": "e5f6.example.invalid", "rcode": "NXDOMAIN"}),
    json.dumps({"log": "dns", "src": "10.0.2.20", "qname": "api.github.com", "rcode": "NOERROR"}),
    json.dumps({"log": "conn", "src": "10.0.2.15", "dst": "198.51.100.44", "dst_port": 443, "orig_bytes": 320}),
    json.dumps({"log": "conn", "src": "10.0.2.15", "dst": "198.51.100.44", "dst_port": 443, "orig_bytes": 320}),
]

nx_by_host = Counter()
beacons = Counter()
for raw in CONN_AND_DNS_SAMPLE:
    ev = json.loads(raw)
    if ev["log"] == "dns" and ev.get("rcode") == "NXDOMAIN":
        nx_by_host[ev["src"]] += 1
    elif ev["log"] == "conn":
        beacons[(ev["src"], ev["dst"], ev["dst_port"], ev["orig_bytes"])] += 1

print("nxdomain_top:", nx_by_host.most_common(1))
print("repeated_uniform_flows:", [(k, n) for k, n in beacons.items() if n > 1])
```

Output:

<!-- check: output -->
```
nxdomain_top: [('10.0.2.15', 3)]
repeated_uniform_flows: [(('10.0.2.15', '198.51.100.44', 443, 320), 2)]
```

Updating Suricata signatures cleanly before starting the sensor uses `suricata-update` (bundled with Suricata):

<!-- check: skip: needs suricata -->
```bash
sudo suricata-update
sudo suricata -T -c /etc/suricata/suricata.yaml
```

## Where data leaves your control

Full packet capture (PCAPs in Arkime or `tcpdump`) records every unencrypted credential, session cookie, API payload, and internal document crossing the wire. Store PCAPs on encrypted disks with strict access controls and short retention, separate from summary logs. Zeek logs, Suricata alerts, and VPC Flow Logs carry metadata rather than payloads, but still contain internal topology, hostnames, and client IP addresses; apply the same access and retention discipline as host logs ([security logging](security_logging_and_monitoring.md#what-never-to-log)). Avoid TLS man-in-the-middle decryption proxies on production servers unless a clear compliance requirement demands it, because breaking end-to-end TLS creates a high-value decryption key store and often breaks pinned clients.

## Tool landscape

Maturity is as of 2026-12-21 from each project's repository via the GitHub API (`archived` status, latest release tag and date, and last push date).[^repos]

| Tool | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| Zeek | Passive network protocol analyzer | BSD-3-Clause[^zeek-lic] | The Zeek Project | `v9.0.2`, 2026-12-02; active, commits to 2026-12-19[^repos] |
| Suricata | Signature IDS/IPS and NSM engine | GPL-2.0[^suricata-what] | OISF | `suricata-8.0.9`, 2026-12-15; active, commits to 2026-12-21[^repos] |
| Arkime | Full PCAP capture and session browser | Apache-2.0[^arkime] | Arkime contributors | `v6.9.3`, 2026-12-10; active, commits to 2026-12-21[^repos] |
| RITA | Zeek log beacon/tunnel hunter | GPL-3.0[^repos] | Active Countermeasures | `v5.1.2`, 2026-05-07; active, commits to 2026-12-17[^repos] |
| JA4 / JA4+ | TLS/HTTP/TCP/SSH network fingerprints | BSD-3-Clause (JA4); FoxIO License 1.1 (JA4+)[^ja4-readme][^ja4-lic] | FoxIO | `v1.1.0`, 2026-12-15; active, commits to 2026-12-17[^repos] |
| Security Onion | Bundled NSM + SIEM distribution | Elastic License 2.0 | Security Onion Solutions | See [SIEM and log platforms](siem_and_log_platforms.md) |
| VPC Flow Logs / Traffic Mirroring | Cloud IP metadata / ENI packet mirror | Commercial cloud service | Cloud providers (AWS, GCP, Azure) | Managed cloud features[^aws-flow][^aws-mirror] |

## Common traps

- **Deploying full PCAP before log basics.** Storing gigabytes of encrypted packets while failing to log cloud audit events and application auth wastes disk and misses the obvious clues.
- **Assigning an IP address to a sensor's capture interface.** A tap or SPAN NIC should listen passively without an IP stack exposed on the monitored segment.
- **Alerting on every Emerging Threats signature un-tuned.** Informational and policy rules from default rulesets create alert fatigue; enable blocking or high-severity categories first and promote after baseline observation.
- **Assuming TLS 1.3 hides everything—or that JA4 proves malice.** Metadata still reveals beacons, DNS tunneling, and mismatched clients, while shared fingerprints produce false positives if paged automatically.

## Further reading

- [SIEM and log platforms](siem_and_log_platforms.md): Security Onion hardware requirements and flow-log cost control.
- [Network segmentation](../network_defense/network_segmentation.md): isolating VLANs and restricting egress so unusual traffic stands out.
- [Threat hunting](threat_hunting.md): using Zeek logs and RITA to search proactively for beaconing and anomalies.

## References

[^zeek-readme]: The Zeek Project, *README*, zeek/zeek repository. https://raw.githubusercontent.com/zeek/zeek/master/README.md (accessed 2026-12-21).
[^zeek-docs]: The Zeek Project, *About Zeek*, Book of Zeek (9.0.2). https://docs.zeek.org/en/current/about.html (accessed 2026-12-21).
[^zeek-lic]: The Zeek Project, *COPYING*, zeek/zeek repository. https://raw.githubusercontent.com/zeek/zeek/master/COPYING (accessed 2026-12-21).
[^suricata-what]: OISF, *What is Suricata*, Suricata Documentation. https://docs.suricata.io/en/latest/what-is-suricata.html (accessed 2026-12-21).
[^suricata-update]: OISF, *Rule Management with Suricata-Update*, Suricata Documentation. https://docs.suricata.io/en/latest/rule-management/suricata-update.html (accessed 2026-12-21).
[^arkime]: Arkime contributors, *README*, arkime/arkime repository. https://raw.githubusercontent.com/arkime/arkime/main/README.md (accessed 2026-12-21).
[^rita]: Active Countermeasures, *README*, activecm/rita repository. https://raw.githubusercontent.com/activecm/rita/main/README.md (accessed 2026-12-21).
[^ja4-readme]: FoxIO, *README*, FoxIO-LLC/ja4 repository. https://raw.githubusercontent.com/FoxIO-LLC/ja4/main/README.md (accessed 2026-12-21).
[^ja4-lic]: FoxIO, *LICENSE*, FoxIO-LLC/ja4 repository. https://raw.githubusercontent.com/FoxIO-LLC/ja4/main/LICENSE (accessed 2026-12-21).
[^aws-flow]: Amazon Web Services, *Logging IP traffic using VPC Flow Logs*, Amazon VPC User Guide. https://docs.aws.amazon.com/vpc/latest/userguide/flow-logs.html (accessed 2026-12-21).
[^aws-mirror]: Amazon Web Services, *What is Traffic Mirroring?*, Amazon VPC Traffic Mirroring Guide. https://docs.aws.amazon.com/vpc/latest/mirroring/what-is-traffic-mirroring.html (accessed 2026-12-21).
[^repos]: Repository metadata (archived flag, license identifier, last push date) and latest release data retrieved via the GitHub API on 2026-12-21 for zeek/zeek, OISF/suricata, arkime/arkime, activecm/rita, and FoxIO-LLC/ja4. https://github.com (accessed 2026-12-21).
