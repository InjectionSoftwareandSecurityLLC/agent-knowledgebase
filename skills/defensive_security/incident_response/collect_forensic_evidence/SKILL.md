---
name: collect_forensic_evidence
description: >
  Acquire forensic evidence from Linux, Windows, and cloud accounts without
  destroying volatile state or tipping off an attacker: follow RFC 3227 order of
  volatility, capture cloud snapshots and audit logs first, run UAC or
  Velociraptor offline collectors, hash every artifact, and keep chain of
  custody. Use when preserving evidence from suspected hosts or cloud accounts.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/dfir_toolkit.md
  - ../../../../wiki/defensive_security/incident_response/digital_forensics_basics.md
external: []
---

# Collect Forensic Evidence

**Use this when:** you need to preserve disk, live state, memory, or cloud logs from a suspected host or account before containment destroys volatile evidence.

## Rules
- **Volatile before disk, external before host** (RFC 3227): capture cloud logs and provider disk snapshots from outside the host first so you do not tip off a live attacker or alter host state.
- **Never shut down or clean up first** unless immediate harm outweighs evidence loss; use provider firewall rules to isolate while preserving RAM.
- **Write evidence off-host** (SSH stream, object store pre-signed URL, or dedicated collector share); never fill or overwrite the suspect disk.
- **Do not trust host binaries** when a rootkit is suspected; treat live output as leads and the disk snapshot as authoritative.
- **Hash every collected artifact immediately** (SHA-256) and log UTC time, clock drift, collector, and storage path in `custody.tsv`.
- **Analyze copies only**; keep the original evidence encrypted and access-restricted.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Multi-host / Windows triage | Velociraptor offline collector | KAPE | Velociraptor is AGPL-3.0, free; encrypt collector output with a cert, not a hardcoded password. KAPE is closed source and requires a paid enterprise license for commercial engagements; avoid dormant CyLR |
| Linux / macOS triage | UAC (`uac -p ir_triage`) | Velociraptor offline collector | UAC is Apache-2.0, shell-only, no install, follows RFC 3227 order of volatility |
| Memory capture | AVML (Linux), WinPmem (Windows) | LiME (Linux LKM) | See [analyze_memory](../analyze_memory/SKILL.md) |
| Cloud disk & logs | Provider CLI (`aws ec2 create-snapshots`, CloudTrail) | Provider console | CloudTrail Event History keeps 90 days of management events; snapshots exclude RAM |
| M365 / Workspace logs | Microsoft-Extractor-Suite, GAM | Hawk (M365) | Export before retention windows expire (Entra free 7d / P1-P2 30d; Purview Standard 180d) |

## Steps
1. Record incident start, current UTC time, and host clock drift (`date -u` vs trusted clock) in an off-host log.
2. Export cloud and identity audit logs before rotating credentials (CloudTrail, GitHub audit log, Entra/M365, Google Workspace).
3. Snapshot every attached cloud volume from the provider control plane (`aws ec2 create-snapshots`), then share snapshots to a locked-down forensic account.
4. Capture volatile memory if needed ([analyze_memory](../analyze_memory/SKILL.md)) before isolating or stopping the instance.
5. Run off-host triage collection:
   - Linux/macOS: run `./uac -p ir_triage /mnt/offhost` or stream [triage_compromised_host](../triage_compromised_host/SKILL.md)'s read-only script over SSH.
   - Windows/fleet: run a cert-encrypted Velociraptor offline collector binary using KapeFiles targets.
6. Generate SHA-256 hashes for every archive and log each transfer in `custody.tsv`; store originals read-only.

## Decisions
- If the attacker may be watching chat or email → switch to an out-of-band channel before running visible host commands or rotating keys.
- If a live host shows signs of a deadman switch or active wiping → take the provider snapshot first, then cut network egress at the firewall.
- If you are an MSSP or consultant collecting on client Windows hosts → use Velociraptor or purchase a KAPE enterprise license; do not use free KAPE commercially.
- If unsure → grill the maintainer.
