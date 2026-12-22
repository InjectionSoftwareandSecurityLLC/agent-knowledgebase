---
name: segment_network
description: >
  Divide a home lab, VPS fleet and cloud account into zones with default-deny
  between them, make the mesh VPN the only admin path, and keep databases and
  model servers off public interfaces. Use when setting up or reviewing network
  layout, firewall rules, a Tailscale policy, or security groups.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/network_defense/network_segmentation.md
external:
  - path: ../../../engineering/infrastructure/expose_service_securely/SKILL.md
    by: author
    summary: >
      The general procedure for putting a service behind a reverse proxy with
      TLS. This skill only sets the zone and firewall baseline around it.
---

# Segment the Network

**Use this when:** you add a server, a service port, a home device class, a cloud security group or a mesh VPN rule, or review the layout.
## Rules
- Deny by default between zones; every allow rule names source, destination and port.
- Zones: public edge, workloads, data, management; at home, trusted, IoT/guest, lab.
- Admin access (SSH, dashboards, database consoles, model servers) only over the mesh VPN. Never on a public interface.
- Databases, caches and model servers bind to loopback or a private address. Widening a bind is a decision you record.
- IoT and guest devices get an internet-only network with no route to trusted or lab zones.
- One cloud security group per tier; the data tier accepts traffic only from the workload group. No `0.0.0.0/0` except 80/443 on the edge.
- Restrict egress for workloads that handle untrusted input ([filter_dns_and_egress](../filter_dns_and_egress/SKILL.md)).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Linux host firewall | `nftables` or `ufw` | `iptables` (legacy) | Free, built-in; Docker `nat` rules bypass `ufw`, so publish containers to `127.0.0.1` or filter in `DOCKER-USER` ([audit_exposure](../audit_exposure/SKILL.md)) |
| Home lab / small-office router firewall | OPNsense | pfSense CE | Free, OSS (BSD-2-Clause / Apache-2.0); supports VLAN isolation, guest networks, and per-zone rules |
| Cloud tier boundaries | AWS Security Groups (one per tier) | Cloud VPC firewalls / Network ACLs | Free with VPC; stateful, default-deny inbound; note outbound defaults to allow-all unless restricted |
| Mesh VPN for admin plane | Tailscale (grants + tags + `tests`) | WireGuard (manual keys), Headscale (self-hosted control plane) | Tailscale free personal/small tier (BSD-3-Clause client, proprietary SaaS control plane; node/policy metadata sits on Tailscale unless using Headscale) |

## Steps
1. List assets and what must talk to what: edge to app, app to database, admins to everything.
2. Sketch zones and write the allow list as a table (source, destination, port, why).
3. Home: create guest/IoT networks on the router; put lab and trusted on their own segments; disable UPnP.
4. VPS: host firewall default deny incoming; allow SSH only on the VPN interface; allow 80/443 on the edge host only.
5. Mesh VPN: replace the allow-all default policy with tag-based grants (`tag:web`, `tag:db`, `tag:model`); add `tests` that must fail on any widening; apply the example in the paired article.
6. Cloud: one security group per tier; reference groups, not CIDRs, between tiers.
7. Containers: publish only the proxy's ports; use `127.0.0.1:` binds elsewhere ([harden_containers](../../hardening/harden_containers/SKILL.md)).
8. Verify from outside and from each zone ([audit_exposure](../audit_exposure/SKILL.md)); confirm the guest network cannot reach the lab.

## Decisions
- If a service must be public → put it on the edge only, behind the proxy, and log it.
- If a tailnet has no `acls`/`grants` section → it is allow-all; fix before adding servers.
- If a model server needs remote use → mesh VPN or authenticated proxy, never a bare port.
- If the router has no VLAN support → use its guest network for IoT and visitors.
- If identity-based access is the real need → see zero_trust_access (identity_and_access).
- If unsure → grill the maintainer.
