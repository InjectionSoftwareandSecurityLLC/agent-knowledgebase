---
name: triage_compromised_host
description: >
  Triage a possibly compromised Linux VPS or container host without
  destroying evidence: provider snapshot, read-only live response streamed off
  the host, hashing and chain of custody, and what to check for persistence.
  Use when a server shows signs of compromise.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/digital_forensics_basics.md
  - ../../../../wiki/defensive_security/incident_response/incident_response_lifecycle.md
  - ../../../../wiki/defensive_security/incident_response/dfir_toolkit.md
external: []
---

# Triage a Compromised Host

**Use this when:** a Linux server or container host may be attacker-controlled (unknown processes, strange logins, outbound traffic, tampered files). Scope: VPS and Docker hosts; not Windows or macOS.
## Rules
- **Never shut down first.** Memory and processes are lost, and attackers may have wired destruction into shutdown.
- **Volatile first** (RFC 3227): connections, processes, memory, temp filesystems, then disk, then remote logs.
- **Snapshot the disk from the provider before logging in.**
- **Read-only, off-host**: run the collection over SSH and write the output on your workstation, never to the suspect's disk. Do not run `tar` or anything that touches every file.
- **Do not trust the host's tools.** Treat live output as leads; the disk image analysed on a clean machine is the evidence.
- **Hash every artefact on arrival** and add a custody line (what, when, who, where stored).
- **Analyse a copy**, never the evidence copy.
- **Respect privacy**: collect only what the incident needs; keep the evidence folder encrypted and access-limited.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Read-only live triage | SSH `collect.sh` stream (1–2 hosts) | UAC (`uac -p ir_triage`), Velociraptor offline collector | UAC (Apache-2.0) needs no install and follows RFC 3227 order; Velociraptor (AGPL-3.0) scales to fleets and Windows |
| Memory capture | AVML (`avml stream`) | LiME (LKM fallback) | See [analyze_memory](../analyze_memory/SKILL.md); stream off-host over SSH tunnel or signed URL |
| Disk preservation | Provider control-plane snapshot (`aws ec2 create-snapshots`) | `dd` / `ewfacquire` on unmounted volume | Snapshot before SSHing in; share into a locked-down forensic account |
| Integrity & custody | `shasum -a 256` + `custody.tsv` | [collect_forensic_evidence](../collect_forensic_evidence/SKILL.md) | Hash immediately on arrival; never analyze the only copy |

## Steps
1. Log the time and your own login; note clock drift (`date -u` against a trusted source).
2. Provider snapshot of every attached volume. Restrict the host with the provider firewall instead of powering off.
3. From a clean workstation, stream the collection script from the wiki article: `ssh root@HOST 'bash -s' < collect.sh > evidence/HOST-$(date -u +%Y%m%dT%H%M%SZ).txt`.
4. Hash the output; record it in the custody log.
5. Review for: unknown listeners and outbound connections; processes with deleted binaries; non-root uid 0; unknown `authorized_keys`; new cron entries, systemd units and timers; entries in `/etc/ld.so.preload`; modified package files; recent changes in system directories; logins from unfamiliar addresses.
6. Containers: before stopping, save `docker inspect`, `docker logs --timestamps`, `docker diff` and `docker export` for each suspect container; examine the host first because containers share its kernel.
7. Note every secret, key and token the host could read; rotate them all after containment.
8. Decide: rebuild from code and clean images, restore data from a backup older than the compromise.

## Decisions
- If a rootkit or kernel module is suspected → do not trust live output at all; use the disk snapshot on a clean host.
- If memory evidence matters (unknown malware in RAM) → use a memory acquisition tool you have tested beforehand, or call a forensics firm.
- If the host must stay up for customers → stand up the replacement first, then isolate the suspect.
- If the host handled customer data → start the [notify_breach](../notify_breach/SKILL.md) clock log.
- If unsure → grill the maintainer.
