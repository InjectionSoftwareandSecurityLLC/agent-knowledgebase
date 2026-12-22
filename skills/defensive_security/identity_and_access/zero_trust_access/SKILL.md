---
name: zero_trust_access
description: >
  Put SSH, databases, dashboards and other admin surfaces behind a mesh VPN
  with deny-by-default rules (Tailscale grants, tags, SSH check mode, policy
  tests; or plain WireGuard). Use when exposing an admin service, joining
  home hardware to a VPS, or reviewing who can reach what.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/identity_and_access/zero_trust_architecture.md
external: []
---

# Zero Trust Access

**Use this when:** a service for operators (not customers) must be reachable, or you are connecting VPS and home hardware. Scope: small teams on Tailscale (default) or WireGuard.

## Rules
- Admin surfaces (SSH, databases, queue and model servers, dashboards, agent control panels) have no public listener. Verify with [audit_exposure](../../network_defense/audit_exposure/SKILL.md).
- Replace the default allow-all tailnet policy on day one. Rules name a source, a destination and ports.
- Servers use tags; people use user identities. Never tag a person's laptop.
- Tag owners are a privilege: few owners, reviewed.
- Production hosts use SSH `check` mode; `root` always `check` or denied.
- Policy file in a repository; every rule change reviewed; `tests` and `sshTests` assert both access that must work and access that must not.
- Human sign-in to the mesh uses a phishing-resistant method; key expiry stays on for user devices.
- The mesh is not service authentication: each service still has credentials and TLS.
- Log connections and policy changes.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Mesh VPN & access policy | Tailscale | Headscale (self-hosted control server); NetBird; plain WireGuard for a few fixed hosts | Tailscale BSD-3-Clause client / proprietary SaaS (Free up to 6 users); Headscale BSD-3-Clause self-hosted; NetBird BSD-3-Clause/AGPL-3.0 |
| Clientless HTTP/app access proxy | Pomerium (self-hosted) | Cloudflare Access (`cloudflared`); Teleport for SSH/K8s/DB + web apps | Pomerium Apache-2.0/modified Apache-2.0; Cloudflare Access free up to 50 users (requires Cloudflare account & traffic through Cloudflare) |

## Steps
1. List services and who legitimately reaches each (person, machine, port).
2. Install the mesh agent on each host; tag servers by role (`tag:prod`, `tag:db`, `tag:ci`).
3. Write grants from the list (least ports), SSH rules, and tests for each allow and for key denies (admin to database, production to laptops).
4. Remove the default rule; confirm the tests pass; apply.
5. Close public ports on the host firewall and cloud security group for every admin service; keep only the mesh interface.
6. Review tagged devices and their expiry quarterly; remove stale machines.
7. For plain WireGuard: generate keys under `umask 077`, one peer entry per host with the narrowest allowed IPs, config in a repository without private keys.

## Decisions
- If more than a few machines or any changes of staff → Tailscale (or similar) over hand-managed WireGuard.
- If a subnet router or exit node is used → restrict it by its own rules and add a test that fails if access is granted by accident.
- If a service can't take a tag-based identity → host-based rule with a comment and review date.
- If an AI agent or CI needs access → its own tag and narrow grant, never a person's identity.
- If unsure → grill the maintainer.
