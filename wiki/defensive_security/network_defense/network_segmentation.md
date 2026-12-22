---
title: Network Segmentation
summary: "Why and how to divide a home lab, VPS fleet and cloud account into zones with default-deny between them, make the mesh VPN the only admin path, and keep databases and model servers off public interfaces."
sensitivity: public
skills:
  - ../../../skills/defensive_security/network_defense/segment_network/SKILL.md
  - ../../../skills/defensive_security/network_defense/audit_exposure/SKILL.md
external: []
last_verified: 2026-12-19
---

# Network Segmentation

> **In short:** Split what you run into a few zones (public edge, workloads, data, management, and at home trusted, IoT and guest), deny traffic between zones unless a rule allows it, and reach every admin interface through one authenticated path such as a mesh VPN. Segmentation limits how far one compromised machine can reach. It does not replace identity checks, patching or host hardening.

A solo or small-team setup usually grows into a flat network by accident: a home lab that shares a router with smart-TV and guest devices, a VPS with a database on a public port "just for now", a cloud account where everything sits in one subnet. Any one weak point then reaches everything else. Segmentation is the habit of putting a deliberate boundary between things that should not talk, and a rule at the boundary that says what may.

## What segmentation buys you

CISA describes network segmentation as a physical or virtual architectural approach that divides a network into multiple segments, each acting as its own subnetwork with additional security and control.[^cisa-seg] Its device-hardening guidance gives the payoff in one sentence: "Proper network segmentation is an effective security mechanism to prevent an intruder from propagating exploits or laterally moving around an internal network."[^cisa-infra] On a poorly segmented network, the same page says, intruders can extend their impact to critical devices and sensitive data.[^cisa-infra]

The same CISA infographic is candid about limits: it states segmentation is not "the only tool to secure a network."[^cisa-seg] Treat a segment boundary as one layer, next to patching ([linux_host_hardening](../hardening/linux_host_hardening.md)), strong identity ([zero_trust_architecture](../identity_and_access/zero_trust_architecture.md)) and logging ([security_logging_and_monitoring](../detection_and_monitoring/security_logging_and_monitoring.md)).

## Default deny between segments

NIST's firewall guidelines state the rule that makes a boundary meaningful: firewalls should block all inbound and outbound traffic that has not been expressly permitted, a practice called deny by default.[^nist-41] The reason given is that, because hosts, networks and applications change constantly, "deny by default is a more secure approach than permitting all traffic that is not explicitly forbidden."[^nist-41] An allow list also documents itself: each rule is a statement of why two things need to talk.

Two further points from the same guideline matter at small scale. First, a DMZ (an interface on a routing firewall for public-facing systems) is useful because traffic between the DMZ and the protected side "still goes through the firewall and can have firewall protection policies applied."[^nist-41] Second, ingress filtering (inbound) and egress filtering (outbound) are separate jobs; egress rules are what stop a compromised host calling out or attacking others.[^nist-41]

## A layout that fits a small team

The zones below are this knowledgebase's suggestion for the typical reader (VPS, home hardware, one cloud account). They are a design choice, not a quotation from a standard.

| Zone | What lives there | May reach | May be reached from |
|---|---|---|---|
| Public edge | Reverse proxy, the one public web port | The app tier on specific ports | The internet on 80/443 only |
| Workloads | App containers, workers, agents that read email or webhooks | The data zone on its database port; named outbound APIs | The edge on app ports |
| Data | Postgres, queues, object store | Nothing outbound except backups | Workloads on one port each |
| Management | SSH, dashboards, metrics, the model server | Everything it administers | Admin devices over the mesh VPN only |
| Home: trusted | Your laptops and phone | Management via the VPN | Nothing inbound from other home zones |
| Home: IoT and guest | TVs, cameras, plugs, visitors | The internet only | Nothing |
| Home: lab | Test boxes, self-hosted models | Internet through egress rules | Admin devices over the VPN |

Three rules do most of the work:

1. **Management is its own zone.** Admin interfaces (SSH, a database console, Grafana, a model server) are reachable only from the management path, never from the public edge.
2. **Nothing sensitive lives on a public interface.** A database, a cache and a model server bind to loopback or a private address by default, and you have to choose to widen them. PostgreSQL's `listen_addresses` defaults to `localhost`, which allows only loopback connections.[^pg-listen] Ollama likewise "binds 127.0.0.1 port 11434 by default", and widening the bind is done with the `OLLAMA_HOST` variable.[^ollama] Leave those defaults and put anything that needs to be reachable behind a proxy or the VPN. For model servers see [self_hosted_model_exposure](../ai_defense/self_hosted_model_exposure.md).
3. **IoT and guest devices are untrusted by definition.** They run firmware you cannot patch or inspect, so they get an internet-only network with client isolation and no route to the trusted or lab zones. CISA's guidance for network devices recommends private VLANs to isolate users from other broadcast domains and VLAN access control lists that deny packets from flowing to other VLANs.[^cisa-infra] Most small routers expose this as a guest network or a VLAN setting.

## Cloud: security groups are the boundary

In AWS a security group "controls the traffic that is allowed to reach and leave the resources that it is associated with."[^aws-sg] A new group "has no inbound rules. Therefore, no inbound traffic is allowed until you add inbound rules", and you can write allow rules but not deny rules.[^aws-rules] That is deny by default for free. The common mistakes are all additions: a `0.0.0.0/0` source on a database or SSH port, or one shared group for every tier. Give each tier its own group and let the data tier's group accept traffic only from the workload group. Subnet layout and roles are in [cloud_networking_and_identity](../../engineering/infrastructure/cloud_networking_and_identity.md).

## The mesh VPN as the only admin path

With a mesh VPN such as Tailscale, admin devices reach servers over an authenticated overlay, and the servers' SSH and dashboard ports never need to face the internet. Three details decide whether that is actually a boundary.

**Start from deny.** Tailscale's access controls "follow a deny-by-default principle", but a new tailnet starts with a policy that allows all devices to talk to each other, and a policy file with no `acls` section applies the default allow-all.[^ts-acls] The first job after joining a server is to replace the default with explicit rules. Tailscale recommends favoring grants, the newer syntax, over legacy ACLs for most uses.[^ts-grants]

**Name roles with tags, not people.** Applying a tag to a device removes user-based authentication from it, and only the tag's designated owners can apply it.[^ts-tags] Tag servers by role (`tag:web`, `tag:db`, `tag:model`) and write rules against tags.

**Know what the policy does not cover.** Tailscale states that ACLs "don't affect local network traffic."[^ts-acls] Two machines on the same home LAN reach each other without the tailnet, so the VLANs above still matter. A subnet router uses source NAT by default, so traffic from the tailnet "appears to come from the router itself, not the original device", and the LAN side cannot tell which tailnet user sent it.[^ts-subnets] ACLs also do not limit the discovery of routes. To keep a device off a subnet, make sure no rule grants access to it, and write a test that fails if one ever does.[^ts-syntax]

<!-- check: skip: needs a Tailscale tailnet -->
```json
{
  "tagOwners": {
    "tag:web": ["group:admins"],
    "tag:db": ["group:admins"],
    "tag:model": ["group:admins"]
  },
  "grants": [
    { "src": ["group:admins"], "dst": ["tag:web", "tag:db", "tag:model"], "ip": ["tcp:22"] },
    { "src": ["tag:web"], "dst": ["tag:db"], "ip": ["tcp:5432"] },
    { "src": ["tag:web"], "dst": ["tag:model"], "ip": ["tcp:11434"] }
  ],
  "tests": [
    { "src": "admin@example.com", "accept": ["tag:db:22"], "deny": ["tag:db:5432", "tag:model:11434"] }
  ]
}
```

Reading it: admins reach SSH on the three server roles; web servers reach Postgres and the model server on one port each; nothing else is allowed. The `ip` field names protocol and port, as in `"ip": ["tcp:443", "udp:53"]`.[^ts-grants] The `tests` block (here for a user in the admins group) runs on every policy change and rejects an update whose assertions fail, so a later accidental widening is refused on save instead of found in production.[^ts-syntax]

A policy file is also data, so lint it. This small script fails when any grant allows everything to everything, which is the default a fresh tailnet ships with.

<!-- check: run -->
```python
import json
import sys

POLICY = """
{
  "grants": [
    {"src": ["group:admins"], "dst": ["tag:web"], "ip": ["tcp:22"]},
    {"src": ["*"], "dst": ["*"], "ip": ["*"]}
  ]
}
"""

def too_broad(policy):
    bad = []
    for i, grant in enumerate(policy.get("grants", [])):
        if "*" in grant.get("src", []) and "*" in grant.get("dst", []):
            bad.append(i)
    return bad

policy = json.loads(POLICY)
bad = too_broad(policy)
if not policy.get("grants"):
    print("no grants section: default allow-all applies")
    sys.exit(1)
for i in bad:
    print(f"grant {i} allows every source to every destination")
print("checked", len(policy["grants"]), "grants;", len(bad), "too broad")
sys.exit(1 if bad and "--strict" in sys.argv else 0)
```

<!-- check: output -->
```
grant 1 allows every source to every destination
checked 2 grants; 1 too broad
```

On a Linux server, the host firewall is the second layer. Docker bypasses it unless you publish ports carefully; that trap is covered in [attack_surface_management](attack_surface_management.md#the-docker-and-ufw-trap).

## Segmentation and zero trust

NIST's zero trust architecture document says zero trust "assumes there is no implicit trust granted to assets or user accounts based solely on their physical or network location."[^nist-207] That does not make segments pointless; it means a segment is a coarse layer, and each service should still authenticate its callers. In practice: segments and default-deny rules bound the blast radius, and identity-aware access (MFA, per-device policy, short-lived credentials) decides who gets through. For the identity side, see [zero_trust_architecture](../identity_and_access/zero_trust_architecture.md).

## When it matters at scale

At one VPS and a home router, four rules are enough: databases and model servers on loopback or private addresses, the VPN for admin, a guest or IoT network at home, one security group per tier in the cloud. More zones, firewall appliances and east-west inspection become worth their cost with more staff, more tenants' data in more places, or a compliance requirement that asks for evidence of separation.

## Common traps

- **A flat VPN.** Joining every device to a tailnet with allow-all means a stolen laptop reaches the database. Write the rules before adding servers.
- **Trusting "internal".** A home or cloud private subnet is not a security guarantee; the compromised app server sits inside it.
- **Forgetting egress.** Without outbound rules, a compromised workload can fetch tools and send data anywhere.
- **Docker-published ports.** A `-p 5432:5432` publishes on every interface, whatever the host firewall says.
- **Rules nobody tests.** After every change, try from a workload that the database port is reachable and from the guest network that it is not.

## Further reading

- NIST SP 800-41 Rev. 1 for firewall policy design; short and still the clearest on default deny and DMZs.
- Tailscale's ACL and tag pages for the exact policy syntax.
- [attack_surface_management](attack_surface_management.md) for checking from outside that the boundaries hold.

## References

[^cisa-seg]: CISA, *Layering Network Security Through Segmentation* (infographic), January 2022. https://www.cisa.gov/sites/default/files/publications/layering-network-security-segmentation_infographic_508_0.pdf (accessed 2026-12-19).
[^cisa-infra]: CISA, *Securing Network Infrastructure Devices*, section Segment and Segregate Networks and Functions. https://www.cisa.gov/news-events/news/securing-network-infrastructure-devices (accessed 2026-12-19).
[^nist-41]: K. Scarfone and P. Hoffman, *Guidelines on Firewalls and Firewall Policy*, NIST SP 800-41 Rev. 1, September 2009. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-41r1.pdf (accessed 2026-12-19).
[^nist-207]: S. Rose, O. Borchert, S. Mitchell and S. Connelly, *Zero Trust Architecture*, NIST SP 800-207, August 2020. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf (accessed 2026-12-19).
[^pg-listen]: PostgreSQL Global Development Group, *Connections and Authentication*, listen_addresses, PostgreSQL documentation (current). https://www.postgresql.org/docs/current/runtime-config-connection.html (accessed 2026-12-19).
[^ollama]: Ollama, *Local FAQ*, "How can I expose Ollama on my network?". https://raw.githubusercontent.com/ollama/ollama/main/docs/faq.mdx (accessed 2026-12-19).
[^aws-sg]: Amazon Web Services, *Control traffic to your AWS resources using security groups*, Amazon VPC User Guide. https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html (accessed 2026-12-19).
[^aws-rules]: Amazon Web Services, *Security group rules*, Amazon EC2 User Guide. https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules.html (accessed 2026-12-19).
[^ts-acls]: Tailscale, *Manage permissions using ACLs*. https://tailscale.com/kb/1018/acls (accessed 2026-12-19).
[^ts-syntax]: Tailscale, *Syntax reference for the tailnet policy file*. https://tailscale.com/kb/1337/policy-syntax (accessed 2026-12-19).
[^ts-grants]: Tailscale, *Grants*. https://tailscale.com/kb/1324/grants (accessed 2026-12-19).
[^ts-tags]: Tailscale, *Group devices with tags*. https://tailscale.com/kb/1068/tags (accessed 2026-12-19).
[^ts-subnets]: Tailscale, *Subnet routers*. https://tailscale.com/kb/1019/subnets (accessed 2026-12-19).
