---
title: Exposed Self-Hosted Model Servers
summary: "How a local model server such as Ollama ends up on the public internet (one environment variable, one Docker port mapping), what has been found there, and how to keep yours on loopback or behind a private network, verify it from outside, and respond if it was exposed."
sensitivity: public
skills:
  - ../../../skills/defensive_security/ai_defense/secure_self_hosted_models/SKILL.md
external:
  - path: ../../engineering/ai/running_models_locally.md
    by: author
    summary: >
      Why and how to run open-weights models locally (llama.cpp, Ollama,
      quantization); this article covers securing the endpoint they expose.
last_verified: 2026-12-19
---

# Exposed Self-Hosted Model Servers

> **In short:** Ollama listens only on loopback by default and its local API has no authentication, so safety rests entirely on keeping the port private. Changing one bind setting, or publishing a Docker port without a loopback address, can put an unauthenticated model server on the internet, where surveys keep finding it. Keep the bind on 127.0.0.1, reach it over a private network, test from outside, and treat an exposed server as possibly compromised.

[Running models locally](../../engineering/ai/running_models_locally.md) is a sound choice for privacy and cost. The security catch is that a model server is an HTTP service that runs your hardware on request, and often reaches tools and files. This article uses Ollama as the worked example because its behaviour is documented and widely surveyed; the same reasoning applies to other servers (vLLM, llama.cpp's server, LM Studio), whose default ports and settings differ.[^cisco]

## What the defaults are

Ollama's FAQ says: "Ollama binds 127.0.0.1 port 11434 by default. Change the bind address with the OLLAMA_HOST environment variable."[^faq] Its API documentation says: "The local API at http://localhost:11434 does not require authentication."[^auth] Both are reasonable for a service reachable only from the same machine. The FAQ's own example for network access sets `OLLAMA_HOST="0.0.0.0:11434"`, which binds every interface.[^faq] The proxy examples in the FAQ forward requests to Ollama and do not add authentication, so a reverse proxy in front is a way to route traffic, not a security control, unless you configure one.[^faq]

## How a local server becomes public

SANS's Kenneth Hartman describes the two steps. First, people set `OLLAMA_HOST` to `0.0.0.0` "so they can reach the model from a phone, a laptop, or another container, and in doing so they bind the service to every interface on the host, including the public one." Second, with no authentication, anyone who can reach the port "can list the installed models, run inference on your hardware, and, where tool-calling is configured, ask the model to act on systems it can reach."[^sans]

Containers add a trap. Ollama's Docker instructions publish the port with `-p 11434:11434`. Many administrators assume a host firewall such as UFW still governs that port; per SANS's reading of Docker's documentation, it does not, because published ports are handled by rules Docker writes in the NAT table, so traffic is routed before it reaches the chain where UFW's rules live. SANS summarises the result as "a host where ufw status reports a locked-down firewall while the model server answers anyone on the internet."[^sans] (Docker's own page, "Packet filtering and firewalls", could not be fetched from the machine used for this article, so this point is cited to SANS rather than to Docker.)

<!-- check: run -->
```yaml
# docker-compose.yml: publish to loopback only
services:
  ollama:
    image: ollama/ollama
    ports:
      - "127.0.0.1:11434:11434"   # not "11434:11434"
    volumes:
      - ollama:/root/.ollama
volumes:
  ollama: {}
```

SANS gives the fix as publishing to loopback (`-p 127.0.0.1:11434:11434`) "or filter in the DOCKER-USER chain, whose rules Docker processes before the rules in its own DOCKER-FORWARD and DOCKER chains".[^sans]

## What has been found there

| Survey | Finding |
|---|---|
| Cisco, Shodan study (published 2025-09-01) | 1,139 exposed Ollama instances, over 1,000 of them found in the first 10 minutes; 214 (about 18.8%) were hosting live models; the other roughly 80% still allowed unauthenticated model uploads and configuration changes[^cisco] |
| SentinelLABS and Censys (January 2026), as reported by SANS | 175,108 unique Ollama hosts in 130 countries over 293 days; over 48% advertised tool-calling[^sans] |
| Rapid7 (November 2026), as reported by the Cloud Security Alliance | 4,209 of 7,675 exposed Ollama servers in its sample (54.8%) carried model names consistent with use by someone other than the owner, some months old[^csa] |

The counts vary with method and date, and the two later surveys are cited second-hand here (through SANS and CSA), so use them as evidence of scale, not as exact figures. The pattern is the point: exposure is common, quickly found, and used. CSA's note says exploitation attempts have begun "within hours" of an endpoint appearing in Shodan or Censys results, as reported by BleepingComputer.[^csa]

### Why it matters beyond free compute

- **Your hardware, their prompts.** Exposed servers are a compute layer outside commercial guardrails.[^sans]
- **Tool-calling.** An exposed server that fronts an agent can be asked to act on systems it reaches; keep tools and credentials off the model server (see [design agent permissions](../../../skills/defensive_security/ai_defense/design_agent_permissions/SKILL.md)).
- **Credentials on the server.** CSA notes Ollama's hybrid cloud mode can route requests to ollama.com using the signed-in account's key pair, so an exposed signed-in server "may let strangers use the owner's paid account".[^csa]
- **Software bugs.** Wiz Research disclosed CVE-2024-37032 ("Probllama"), a path traversal that could lead to remote code execution on exposed instances running vulnerable versions; SANS adds that an unauthenticated API turns each such flaw into an internet-scale problem on the day it is disclosed.[^sans] CSA reports attackers still probing for it, and a later unauthenticated memory-disclosure flaw (CVE-2026-7482, releases before 0.17.1).[^csa]

## Keeping it private

SANS's list, which matches the other sources:[^sans]

1. **Bind to loopback.** Leave `OLLAMA_HOST` at its default.
2. **Publish container ports to loopback.**
3. **Authenticate in front.** If remote access is needed, use a VPN such as WireGuard or Tailscale, "or through a reverse proxy that requires authentication."
4. **Enforce at the cloud layer.** Security groups apply before traffic reaches the instance, so a host firewall mistake cannot undo them.
5. **Verify from outside.** Test from a separate network, not from the host.

Cisco's recommendations are the same in kind: authentication or token-based access control, network-level restrictions to trusted ranges or VPNs, rate limiting and logging, and restricted, audited model uploads verified against a hash or known origin.[^cisco] CSA adds: run a current patched release, "filtering egress to approved registries", disable cloud features not needed, and keep an inventory with named owners.[^csa] Ollama's FAQ documents `OLLAMA_NO_CLOUD=1` to turn off cloud features.[^faq]

For a small team with a mesh VPN (the usual home-lab-plus-VPS layout), the simplest pattern is: model server bound to loopback or to the VPN interface only, other services reach it by VPN address, and the VPS's public firewall has no rule for the model port. The check below reads the output of `ss -H -ltn` and flags listeners on all interfaces for a list of ports; run it from cron and alert on any hit.

<!-- check: run -->
```python
import re

WATCH = {11434, 8000, 8080, 1234}   # Ollama, vLLM, llama.cpp, LM Studio defaults

def wildcard_listeners(ss_output):
    hits = []
    for line in ss_output.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0] != "LISTEN":
            continue
        addr, _, port = parts[3].rpartition(":")
        if int(port) in WATCH and addr in ("0.0.0.0", "*", "[::]", "::"):
            hits.append(parts[3])
    return hits

sample = """LISTEN 0 4096 127.0.0.1:11434 0.0.0.0:*
LISTEN 0 4096 0.0.0.0:8080 0.0.0.0:*
LISTEN 0 128 [::]:22 [::]:*
LISTEN 0 4096 100.64.0.5:1234 0.0.0.0:*"""
print(wildcard_listeners(sample))
```

<!-- check: output -->
```
['0.0.0.0:8080']
```

A bind check on the host does not see Docker's published ports in every case or any cloud-level rule, so pair it with the outside test: from a different network, try to connect to each model port on the public address.

## Finding your own exposure, and where to stop

SANS shows how to look for your own servers in an internet scanner's index without sending a packet to them, by combining the default port and Ollama's banner text with a filter for your own address ranges.[^sans] Use that for ranges you are responsible for, and validate a query against a host you control. Connecting to someone else's exposed server to see what it holds is a different act: SANS notes that computer misuse laws apply and that touching a host needs written authorization from its owner. If you find a stranger's exposed server, report it to the owner's security contact or the host's abuse channel instead.[^sans] This is not legal advice; check with counsel. For the wider routine see [audit exposure](../../../skills/defensive_security/network_defense/audit_exposure/SKILL.md).

## If a server was exposed

CSA's guidance on the Rapid7 findings: "An exposed Ollama server whose model list contains callback pulls or marker models should be handled as a compromised host", with secrets rotated and the host rebuilt, "not just correcting the bind address". Because "a clean model list does not prove a clean host", any exposed server warrants a compromise assessment.[^csa] Follow [triage a compromised host](../../../skills/defensive_security/incident_response/triage_compromised_host/SKILL.md), and rotate anything the server could read, including cloud sign-ins and API keys in its environment.

## References

[^faq]: Ollama, *Local FAQ*, Ollama Documentation. https://docs.ollama.com/faq (accessed 2026-12-19).
[^auth]: Ollama, *Authentication*, Ollama API Documentation. https://docs.ollama.com/api/authentication (accessed 2026-12-19).
[^sans]: Kenneth G. Hartman, *Your Local AI Server Is Not Local: Finding Exposed Ollama Hosts Without Crossing the Line*, SANS Institute blog, 2026-11-16. https://www.sans.org/blog/your-local-ai-server-is-not-local-finding-exposed-ollama-hosts-without-crossing-line (accessed 2026-12-19).
[^cisco]: Giannis Tziakouris and Elio Biasiotto, *Detecting Exposed LLM Servers: A Shodan Case Study on Ollama*, Cisco Blogs, 2025-09-01. https://blogs.cisco.com/security/detecting-exposed-llm-servers-shodan-case-study-on-ollama (accessed 2026-12-19).
[^csa]: Cloud Security Alliance AI Safety Initiative, *Open by Default, Already Occupied: Exposed Self-Hosted Model Servers*, CSA research note, November 2026, summarising Rapid7's 2026-11-18 blog post. https://labs.cloudsecurityalliance.org/research/csa-research-note-exposed-ollama-third-party-occupation-2026/ (accessed 2026-12-19).
