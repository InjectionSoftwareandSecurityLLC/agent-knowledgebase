---
name: monitor_network_traffic
description: >
  Choose and operate network security monitoring (cloud flow logs, Zeek,
  Suricata, Arkime, RITA, JA4+ fingerprinting) and decide where to tap or
  mirror traffic without wasting storage on encrypted payloads. Use when
  adding wire-level visibility in cloud, office, lab or colo networks.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/network_security_monitoring.md
external: []
---

# Monitor Network Traffic

**Use this when:** adding network-level visibility in a cloud VPC, office, home lab, or colocated rack—or deciding whether packet capture is worth its cost.

## Rules
- Match collection to the environment: start with VPC Flow Logs + DNS logs + reverse-proxy logs on public cloud/SaaS; deploy Zeek and Suricata where you own a switch SPAN port, network TAP, or VPC Traffic Mirror.
- Never assign an IP address to a promiscuous capture interface connected to a SPAN or TAP.
- Sample or filter cloud flow logs before shipping to a SIEM; prioritize rejected flows and sensitive subnets so bulk accepted flows do not blow up log costs.
- Treat full PCAP capture (Arkime / `tcpdump`) as sensitive cleartext storage with short retention and strict encryption; start with structured Zeek/Suricata metadata unless deep forensics requires raw packets.
- Treat TLS JA4+ mismatches as hunting leads, never as standalone page-worthy alerts.
- Pair egress monitoring with network segmentation ([segment_network](../../network_defense/segment_network/SKILL.md)) so unexpected outbound destinations stand out.

## Steps
1. Pick your tap point:
   - **Public cloud:** enable VPC Flow Logs (to S3 or log pipeline) and DNS query logs; reserve VPC Traffic Mirroring for high-risk subnets or active incidents.
   - **Office / lab / colo:** mirror north-south and inter-VLAN traffic from your core switch/router via SPAN or an inline passive TAP to a dedicated capture NIC.
2. Deploy **Zeek** for structured JSON protocol logs (`conn.log`, `dns.log`, `ssl.log`, `http.log`) and **Suricata** with `suricata-update` (Emerging Threats Open) for EVE JSON signature alerts—or deploy Security Onion if you want the bundled stack ([build_detection_stack](../build_detection_stack/SKILL.md)).
3. Tune Suricata before paging: run `suricata -T` to verify config, disable noisy informational/policy rules, and enable paging only on verified high-confidence alerts.
4. Enable JA4/JA4+ logging where supported (Zeek plugin, Arkime, or Suricata) for TLS client/server visibility without TLS interception.
5. Ship Zeek/Suricata JSON logs to your central store, and optionally import Zeek logs into RITA for periodic beaconing and DNS-tunneling checks.
6. Verify visibility by generating a benign DNS lookup and outbound HTTPS request from a monitored subnet and confirming `dns.log`, `conn.log`, and `ssl.log` entries arrive.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Structured protocol metadata | Zeek | Suricata EVE protocol logs | BSD-3-Clause; produces `conn.log`, `dns.log`, `ssl.log` without keeping full PCAP |
| Signature IDS/IPS & EVE alerts | Suricata + `suricata-update` | Security Onion (bundles Suricata + Zeek) | GPL-2.0 (OISF); use Emerging Threats Open ruleset; tune out informational noise |
| Cloud traffic metadata | VPC Flow Logs (AWS/GCP) | VPC Traffic Mirroring (when packets needed) | Flow logs are low-effort 5-tuple metadata; Traffic Mirroring incurs ENI/mirror traffic costs |
| Full PCAP indexing & search | Arkime | Rotating `tcpdump` ring buffer for small sites | Apache-2.0; high disk/Elasticsearch footprint; retains sensitive cleartext payloads |
| Beaconing & DNS-tunnel hunting | RITA | Custom Python/SQL queries over Zeek `conn.log` | GPL-3.0; ingests Zeek TSV/JSON; best run as a scheduled hunt on Zeek output |
| Encrypted TLS fingerprinting | JA4 / JA4+ | Legacy JA3 (less resilient to TLS 1.3 grease) | JA4 is BSD-3-Clause; JA4+ extensions use FoxIO License 1.1 (restricts commercial SaaS resale) |

## Decisions
- If your workloads run entirely on managed PaaS/serverless with no VPC interfaces you control → skip Zeek/Suricata and rely on reverse-proxy, DNS, and cloud audit logs.
- If you run a home lab, office, or colo rack and have ≥24 GB RAM available → use Security Onion instead of wiring Zeek, Suricata, and Elastic separately.
- If flow logs exceed 30–40% of your SIEM bill → drop or sample accepted internal flows at the shipper and keep rejected/egress flows at 100%.
- If someone proposes TLS MITM inspection solely for monitoring → reject unless compliance requires it; prefer JA4+ metadata plus endpoint telemetry.
- If unsure → grill the maintainer.
