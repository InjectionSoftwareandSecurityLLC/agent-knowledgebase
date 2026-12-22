---
name: triage_suspicious_file
description: >
  Safely triage a suspicious binary, script, or payload for defensive scoping:
  isolate and hash, check SHA-256 reputation before uploading, run static tools
  (Detect It Easy, FLOSS, capa, YARA-X, CyberChef), use self-hosted CAPEv2 or
  confidentiality-aware sandboxes, and decide when to escalate. Use when a
  suspicious file is found on a host or in an email.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/malware_triage_for_defenders.md
external:
  - path: ../../../offensive_security/SKILL.md
    by: author
    summary: Deep reverse engineering and offensive binary analysis beyond defensive triage.
---

# Triage Suspicious File

**Use this when:** an alert, live-response script, or phishing investigation yields a suspicious executable, script, or attachment and you need to determine maliciousness and IOCs without full reverse engineering.

## Rules
- **Handle only inside an isolated VM or disposable container** with no shared host folders, clipboard, or production credentials.
- **Defang on disk**: strip execute bits (`chmod -x`), rename with `.bin`/`.quar`, and zip with password `infected` for transfer.
- **Check the SHA-256 hash before uploading anywhere**; never upload proprietary code, internal configs, customer data, or secrets to VirusTotal, Tria.ge, ANY.RUN, or Hybrid Analysis (free tiers make submissions public or share samples with subscribers).
- **Treat a clean static/AV check as inconclusive**; packers and novel tools bypass signatures.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Format & packer check | Detect It Easy (`diec`) | `file`, PE/ELF headers | MIT; `--heuristicscan --verbose` surfaces anomalies and packing |
| String extraction | FLOSS (`floss`) | `strings`, CyberChef | Apache-2.0; recovers static, stack, tight, and decoded strings |
| Capability mapping | `capa` | Manual import inspection | Apache-2.0; maps PE/ELF/.NET/shellcode behaviors to MITRE ATT&CK |
| Rule scanning | YARA-X (`yr`) | Legacy YARA (maintenance mode) | BSD-3-Clause; write rules from unique strings to sweep other hosts |
| Dynamic sandbox (private) | CAPEv2 (self-hosted) | Recorded Future Enterprise / ANY.RUN Hunter (paid) | GPL-3.0; keeps confidential samples off public clouds |
| Dynamic sandbox (public IOCs only) | Tria.ge / ANY.RUN Community | Hybrid Analysis | Free tiers publish submissions permanently; use only for generic external lures |

## Steps
1. Isolate the file in your analysis VM, remove execute permissions, and compute its SHA-256 hash.
2. Query the SHA-256 hash on VirusTotal (`/files/{id}`) without uploading the binary.
3. Run static triage:
   - `diec --heuristicscan --verbose sample.bin` to check file type, compiler, entropy, and packing.
   - `floss sample.bin` (and CyberChef locally for Base64/XOR scripts) to pull URLs, IPs, domains, paths, and mutexes.
   - `capa sample.bin` to list high-level capabilities (persistence, C2, credential access).
4. Write a local YARA-X rule targeting distinctive strings or byte patterns and sweep other hosts or containers (`yr scan rule.yar /target/path`).
5. If static triage is inconclusive and dynamic behavior is needed:
   - If the sample may hold internal/sensitive artifacts → run it in self-hosted **CAPEv2** or hand off.
   - If the sample is a generic external payload with no internal data → optionally submit to Tria.ge or ANY.RUN knowing it becomes public.
6. Record all extracted IOCs in the incident timeline; if the file executed on a production host, run [collect_forensic_evidence](../collect_forensic_evidence/SKILL.md) and rotate reachable secrets.

## Decisions
- If DIE shows commercial packing/virtualization (VMProtect/Themida) or `capa` yields nothing actionable → stop defender triage and escalate to a malware analyst or [security](../../../offensive_security/SKILL.md) reverse-engineering workflow.
- If the file is a kernel driver or firmware implant → escalate immediately to a specialist DFIR firm.
- If unsure → grill the maintainer.
