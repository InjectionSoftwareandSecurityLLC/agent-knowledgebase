---
name: secure_self_hosted_models
description: >
  Keep self-hosted model servers (Ollama, vLLM, llama.cpp, LM Studio) off the
  public internet: loopback or VPN-only binds, Docker port publishing, outside
  testing, patching, and response if one was exposed. Use when running or
  auditing a model server on a VPS, home server or workstation.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/ai_defense/self_hosted_model_exposure.md
external: []
---

# Secure Self-Hosted Models

**Use this when:** you run a model server anywhere that has a route to the internet (a VPS, a home server with port forwarding, a Docker host). Scope: Ollama is the worked example; other servers use other default ports and settings.
## Rules
- The model API has no authentication of its own (Ollama's local API has none). Network position is the control.
- Bind to loopback (default) or to the VPN interface only. Never `0.0.0.0` on a host with a public address.
- Docker: publish as `127.0.0.1:PORT:PORT`. Do not rely on UFW for published ports.
- Remote access goes through a VPN (WireGuard, Tailscale) or a reverse proxy that authenticates. A proxy that only forwards is not authentication.
- No tools, keys or sign-ins on the model server beyond what it needs; turn off cloud features not used.
- Patch the server; restrict model pulls to approved registries; allow model uploads only from authenticated admins.
- Verify from a different network. A host-level check is not enough.
- Only probe address space you own. Report a stranger's exposed server to its owner or host; do not connect to it.

## Steps
1. Inventory model servers and their ports (11434, 8000, 8080, 1234 are common defaults).
2. Check each bind: `ss -H -ltn` and flag listeners on `0.0.0.0`, `[::]` or `*`.
3. Fix: set bind to loopback or the VPN address; change Docker `ports:` to `127.0.0.1:...`; remove firewall rules and cloud security-group rules for those ports.
4. From a machine on another network, try to connect to the public address on each port; expect refusal or timeout.
5. Add a recurring check (cron or CI) of step 2 and step 4, alerting on a hit. Optionally query a scanner's index for your own ranges.
6. Update the server; list installed models and confirm each is expected.
7. If a server was ever exposed: list models and logs for unknown models or odd pulls, rotate secrets it could read, rebuild the host, and follow [triage_compromised_host](../../incident_response/triage_compromised_host/SKILL.md).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Private remote access | Tailscale / WireGuard | SSH local port forward (`ssh -L`) | Free for small/personal use; keeps model ports off public interfaces |
| Authenticated HTTPS reverse proxy | Caddy + `oauth2-proxy` | Nginx + mutual TLS / OIDC proxy | Caddy (Apache-2.0) + `oauth2-proxy` (MIT); forwarding proxy alone adds no auth |
| Bind & external exposure check | `ss -H -ltn` + external port probe (`nc` / `nmap`) | Shodan / Censys query for your own IPs | Only probe address space you own |

## Decisions
- If you need access from a phone or laptop → VPN to the host; do not open the port.
- If an app must call the model across hosts → VPN address plus a network rule limiting source hosts.
- If the server was exposed even briefly → treat as possibly compromised; a clean model list is not proof.
- If the model server fronts an agent with tools → [design_agent_permissions](../design_agent_permissions/SKILL.md).
- If unsure → grill the maintainer.
