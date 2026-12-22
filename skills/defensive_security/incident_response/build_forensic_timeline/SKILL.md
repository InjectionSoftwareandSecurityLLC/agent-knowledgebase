---
name: build_forensic_timeline
description: >
  Combine host, event-log, and cloud audit records into a single UTC forensic
  timeline using targeted triage (Hayabusa, Chainsaw, EvtxECmd, MFTECmd) or
  Plaso super-timelines in Timesketch, adjusting for host clock skew. Use when
  reconstructing the sequence of an intrusion.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/timeline_analysis.md
external: []
---

# Build Forensic Timeline

**Use this when:** you have collected host artifacts, event logs, and cloud audit exports and need one chronological UTC view of how the compromise unfolded.

## Rules
- **Normalize every timestamp to UTC** before merging; never sort mixed local and UTC timestamps.
- **Record and apply host clock drift** measured during [collect_forensic_evidence](../collect_forensic_evidence/SKILL.md).
- **Start targeted, escalate to super-timeline only if needed**: triage event logs and auth/cloud logs first before running `log2timeline.py` across an entire disk.
- **Single-quote Plaso exclusions** (`--parsers 'linux,!text/bash_history'`) so your shell does not expand `!`.
- **Keep timeline stores off public systems**; Timesketch and Plaso run on your own infrastructure.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Windows EVTX timeline | Hayabusa (`hayabusa dfir-timeline`) | Chainsaw (`hunt`/`search`), `EvtxECmd` | Hayabusa (RPL-1.5) outputs Timesketch-ready UTC CSV (`-p timesketch -U`); `EvtxECmd --rr` recovers cleared/slack records |
| Windows NTFS & exec artifacts | Eric Zimmerman CLI (`MFTECmd`, `PECmd`, `RECmd`) | Chainsaw (`analyse shimcache`), Plaso | EZ tools are MIT/free, need .NET 4.7.2 or .NET 10; view CSVs in Timeline Explorer |
| Full host super-timeline | Plaso (`log2timeline.py` + `psort.py`) | Targeted `log2timeline.py --parsers` | Apache-2.0; run via official Docker image or local install on snapshots/UAC output |
| Collaborative review UI | Timesketch | Timeline Explorer (Windows desktop), `jq` / spreadsheets | Apache-2.0, self-hosted on OpenSearch; supports Sigma analyzer, tags, and multi-analyst sketches |

## Steps
1. Inventory all time sources (cloud audit logs, IdP logs, Linux auth/syslog, Windows EVTX, container logs) and note each host's timezone and measured clock offset from UTC.
2. Run fast targeted triage first:
   - Windows EVTX: `hayabusa dfir-timeline -d ./evtx --rfc-3339 -p timesketch -U -w -o hayabusa-ts.csv` or `chainsaw hunt ./evtx -s ./sigma/ --mapping mappings/sigma-event-logs-all.yml --json -o chainsaw.json`.
   - Windows MFT/Prefetch (if needed): run `MFTECmd.exe` / `PECmd.exe` and open outputs in Timeline Explorer.
   - Linux/cloud: extract auth, web, container, and CloudTrail/GitHub JSON events into normalized UTC records.
3. Establish the initial pivot window (earliest suspicious auth, binary write, or API call) and list gaps where targeted logs are missing or cleared.
4. If filesystem or multi-artifact correlation is still missing, run Plaso over a read-only copy of the disk snapshot or UAC archive, specifying timezone if logs lack offsets:
   `log2timeline.py -z UTC --parsers 'linux,text/syslog' --storage-file host.plaso /mnt/evidence/`
5. Filter and export with `psort.py` (`-o json_line` or `opensearch_ts` into Timesketch) restricted to the incident window.
6. Annotate key events (initial access, persistence, privilege escalation, lateral movement, exfiltration) and link each entry back to its raw artifact hash.

## Decisions
- If a single host or small CSV set is enough → inspect with `jq`, Python, or Timeline Explorer instead of standing up Timesketch.
- If event logs were cleared on Windows → run `EvtxECmd --rr` or `hayabusa dfir-timeline -x` to carve slack/cleared-chunk records, and fall back to `$MFT`/`$J` with `MFTECmd` or a Plaso super-timeline.
- If unsure → grill the maintainer.
