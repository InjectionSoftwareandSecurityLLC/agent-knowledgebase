---
title: Forensic Timeline Analysis
summary: "How to reconstruct the sequence of a compromise in UTC: super-timelines with Plaso and Timesketch versus targeted timelines with Hayabusa, Chainsaw and Eric Zimmerman's tools, handling clock skew, and normalizing mixed logs."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/build_forensic_timeline/SKILL.md
external: []
last_verified: "2026-12-21"
---

# Forensic Timeline Analysis

> **In short:** An incident investigation turns into guesswork without a single UTC timeline. Start with a targeted timeline of high-signal logs (cloud audit trails, auth logs, or Windows event logs via Hayabusa or Chainsaw) to find the window of compromise, then build a Plaso super-timeline in Timesketch only over the hosts and time range that need deep filesystem correlation.

When logs live across cloud consoles, auth providers, Linux syslog, and Windows endpoints, each source uses its own timestamp format and often its own local time zone. Putting them onto one UTC axis reveals cause and effect: which login preceded a new SSH key, which container started seconds before an outbound connection, or which files were modified right after an admin session began.

## Super-timeline vs. targeted timeline

Plaso defines a super-timeline as collecting timestamped events of interest from a system and aggregating them in one place for analysis, while noting that Plaso also supports targeted timelines.[^plaso] The trade-off is speed versus completeness:

| Approach | When to use | Tools | Trade-off |
|---|---|---|---|
| **Targeted timeline** | First-pass triage; finding initial access and lateral movement in hours | Hayabusa, Chainsaw, `EvtxECmd`, `MFTECmd`, `log2timeline.py --parsers`, cloud log exports | Fast and low-noise; misses artifacts outside the chosen logs |
| **Super-timeline** | Deep host reconstruction when targeted logs were cleared or you need every file MACB timestamp | Plaso (`log2timeline.py` + `psort.py`) + Timesketch (or CSV/Timeline Explorer) | Captures filesystem, browser, registry and log history together; slow to generate and noisy without time-window filtering |

In a small-team SaaS incident, start targeted. Only run a full disk super-timeline on a snapshot when you still cannot explain how the attacker moved or what they touched on disk.

## UTC everywhere and clock drift

Every timeline must share one time standard—UTC—and account for clock drift on the source host. RFC 3227 explicitly instructs collectors to record the extent of any clock drift during evidence collection.[^rfc] A Linux server whose NTP daemon failed months ago may be minutes off from CloudTrail, making an attacker's API call look like it happened *after* the SSH session it triggered.

Watch two timestamp traps:

- **Logs without time zone offsets:** Legacy syslog and some application logs record local wall-clock time (`Dec 21 14:02:11`) without a year or offset. Always pass the host's known time zone when parsing (for example, `log2timeline.py -z ...`), because Plaso otherwise defaults to UTC when a source carries no time zone indicator.[^plaso-l2t]
- **NTFS timestomping clues:** Windows NTFS records timestamps in both `$STANDARD_INFORMATION` (easily altered by user-mode tools) and `$FILE_NAME` (updated by the kernel). Comparing both via `MFTECmd` or Plaso helps spot backdated binaries, though normal file moves can also explain differences.

## The tool landscape

The table below reflects GitHub repository and project page checks as of December 2026 (see [The DFIR Toolkit](dfir_toolkit.md) for the broader collector landscape).

| Tool | What it does | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| **Plaso (`log2timeline`)** | Python engine extracting events from disk images, directories, and artifacts into a `.plaso` store[^plaso][^plaso-l2t] | Apache-2.0 | log2timeline project | `20261027` (2026-10-27)[^plaso-repo] |
| **Timesketch** | Collaborative web UI on OpenSearch for searching, tagging, starring, and running analyzers (including Sigma) on timelines[^ts][^ts-overview] | Apache-2.0 | Google open source ("not an official Google product")[^ts] | `20261014` (2026-10-14)[^ts-repo] |
| **Hayabusa** | Fast Rust Sigma-based timeline generator and threat hunter for Windows `.evtx` logs[^hayabusa] | RPL-1.5 (code); DRL 1.1 (rules)[^hayabusa] | Yamato Security | `v4.5.2` (2026-12-08)[^hayabusa-repo] |
| **Chainsaw** | Fast Rust search and Sigma/Tau hunting over `.evtx`, MFT, Shimcache, Amcache, and SRUM[^chainsaw] | GPL-3.0 | WithSecure (`WithSecureOpenSource`) | `v2.18.1` (2026-11-29)[^chainsaw-repo] |
| **Eric Zimmerman's tools** | Dedicated Windows CLI parsers (`EvtxECmd`, `MFTECmd`, `PECmd`, `RECmd`, `SrumECmd`) and `Timeline Explorer` GUI[^ez] | MIT (open-source CLI repos); free signed binaries[^ez][^ez-mft] | Eric Zimmerman (funded by SANS / SANS DFIR)[^ez] | Active: `EvtxECmd` `2026.12.0` (2026-12-14), `MFTECmd` `2026.10.1`[^ez-evtx][^ez-mft] |

### Plaso and Timesketch

Plaso splits timeline creation into two steps: `log2timeline.py` extracts events from a disk image, mount point, or artifact archive into a Plaso storage file, and `psort.py` deduplicates, filters, and exports those events (in UTC by default) to CSV, JSON lines, or directly into Timesketch via `opensearch_ts`.[^plaso-l2t][^plaso-psort]

<!-- check: skip: needs plaso installed or Docker image -->
```bash
# Targeted Linux parser run on a mounted read-only snapshot or UAC directory
log2timeline.py -z UTC --parsers 'linux,text/syslog' --storage-file host.plaso /mnt/evidence/

# Filter to the incident window and export JSONL in UTC
psort.py -o json_line -w timeline.jsonl host.plaso \
  "date >= '2026-12-18 00:00:00' AND date <= '2026-12-20 23:59:59'"
```

Note Plaso's quoting rule: when excluding a parser with `!` (such as `'linux,!text/bash_history'`), use single quotes so bash or zsh does not expand `!`.[^plaso-l2t] For teams of two or more reviewing a multi-host incident, **Timesketch** lets analysts import Plaso files, Hayabusa CSVs, or custom JSONL, share a sketch, annotate key rows, and run Sigma or tagger analyzers without emailing giant spreadsheets.[^ts][^ts-overview]

### Hayabusa, Chainsaw, and Eric Zimmerman's tools (Windows)

For Windows hosts and Active Directory servers, running Plaso over a whole disk just to inspect event logs is unnecessarily slow. Purpose-built Rust and .NET tools finish in seconds:

- **Hayabusa** scans `.evtx` folders (or E01 images directly) against built-in Sigma and Hayabusa rules and outputs CSV or JSONL timelines.[^hayabusa][^hayabusa-cmd] Passing `-p timesketch -U` formats timestamps in RFC 3339 UTC ready for Timesketch import.[^hayabusa-cmd]
- **Chainsaw** excels at rapid ad-hoc searching (`chainsaw search`), Sigma/Tau rule hunting (`chainsaw hunt`), and extracting execution timelines from Shimcache and Amcache (`chainsaw analyse shimcache`).[^chainsaw]
- **Eric Zimmerman's tools** (`EvtxECmd` with `--rr` to recover cleared-chunk or slack EVTX records, `MFTECmd` for NTFS `$MFT`/`$J`, `PECmd` for Prefetch) emit clean, normalized CSVs that load directly into **Timeline Explorer** for interactive filtering and grouping.[^ez][^ez-evtx] Note that the CLI tools require .NET 4.7.2 or .NET 10, GUI tools require .NET 10 Desktop runtime, and Windows archives should be extracted with 7-Zip or WinRAR rather than Windows Explorer to avoid blocked DLLs.[^ez]

<!-- check: skip: needs hayabusa and chainsaw binaries -->
```bash
# Hayabusa: generate a UTC Timesketch-ready timeline from collected EVTX files
hayabusa dfir-timeline -d ./evtx_logs --rfc-3339 -p timesketch -U -w -o hayabusa-ts.csv

# Chainsaw: hunt with Sigma rules and output JSON
chainsaw hunt ./evtx_logs -s ./sigma/ --mapping mappings/sigma-event-logs-all.yml --json -o chainsaw.json
```

## Normalizing mixed sources in Python

When combining cloud exports, container logs, and host records without Timesketch, normalize every timestamp to ISO-8601 UTC and apply any measured host clock offset before sorting.

<!-- check: run -->
```python
from datetime import datetime, timedelta, timezone

RAW_EVENTS = [
    ("cloudtrail", "2026-12-19T14:05:12Z", 0, "AssumeRole by deploy-bot"),
    ("vps-auth", "2026-12-19T09:04:40-05:00", 30, "Accepted publickey for root"),
    ("app-log", "2026-12-19T14:05:15.200+00:00", 0, "Exported tenant table"),
]

normalized = []
for source, ts_str, drift_sec, msg in RAW_EVENTS:
    # drift_sec = (true_utc - host_clock) in seconds; add to align host clock to UTC
    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)
    dt_corrected = dt + timedelta(seconds=drift_sec)
    normalized.append((dt_corrected, source, msg))

for dt, source, msg in sorted(normalized):
    print(f"{dt.strftime('%Y-%m-%dT%H:%M:%SZ')}  [{source}]  {msg}")
```

Output:

<!-- check: output -->
```
2026-12-19T14:05:10Z  [vps-auth]  Accepted publickey for root
2026-12-19T14:05:12Z  [cloudtrail]  AssumeRole by deploy-bot
2026-12-19T14:05:15Z  [app-log]  Exported tenant table
```

Notice how a 30-second host clock lag plus a `-05:00` local offset would have scrambled the order without normalization.

## Further reading

- [The DFIR Toolkit](dfir_toolkit.md): choosing collectors before timeline generation.
- [Memory Forensics](memory_forensics.md): anchoring timelines with `linux.boottime` and active process creation times.
- [Digital Forensics Basics for a Compromised Server](digital_forensics_basics.md): recording clock drift during live response.

## References

[^plaso]: log2timeline, *Plaso*, README. https://raw.githubusercontent.com/log2timeline/plaso/main/README.md (accessed 2026-12-21).
[^plaso-l2t]: log2timeline, *Using log2timeline.py*, Plaso documentation. https://plaso.readthedocs.io/en/latest/sources/user/Using-log2timeline.html (accessed 2026-12-21).
[^plaso-psort]: log2timeline, *Using psort.py*, Plaso documentation. https://plaso.readthedocs.io/en/latest/sources/user/Using-psort.html (accessed 2026-12-21).
[^plaso-repo]: log2timeline/plaso, GitHub releases. https://github.com/log2timeline/plaso/releases (accessed 2026-12-21).
[^rfc]: D. Brezinski and T. Killalea, *Guidelines for Evidence Collection and Archiving*, RFC 3227, February 2002. https://www.rfc-editor.org/rfc/rfc3227 (accessed 2026-12-21).
[^ts]: Google, *Timesketch*, README. https://raw.githubusercontent.com/google/timesketch/master/README.md (accessed 2026-12-21).
[^ts-overview]: Timesketch documentation, *Sketch overview*. https://timesketch.org/guides/user/sketch-overview/ (accessed 2026-12-21).
[^ts-repo]: google/timesketch, GitHub releases. https://github.com/google/timesketch/releases (accessed 2026-12-21).
[^hayabusa]: Yamato Security, *Hayabusa*, README. https://raw.githubusercontent.com/Yamato-Security/hayabusa/main/README.md (accessed 2026-12-21).
[^hayabusa-cmd]: Yamato Security, *DFIR Timeline Commands*, Hayabusa documentation. https://yamato-security.github.io/hayabusa/commands/dfir-timeline/ (accessed 2026-12-21).
[^hayabusa-repo]: Yamato-Security/hayabusa, GitHub releases. https://github.com/Yamato-Security/hayabusa/releases (accessed 2026-12-21).
[^chainsaw]: WithSecure, *Chainsaw*, README. https://raw.githubusercontent.com/WithSecureOpenSource/chainsaw/master/README.md (accessed 2026-12-21).
[^chainsaw-repo]: WithSecureOpenSource/chainsaw, GitHub releases. https://github.com/WithSecureOpenSource/chainsaw/releases (accessed 2026-12-21).
[^ez]: Eric Zimmerman, *Eric Zimmerman's Tools*. https://ericzimmerman.github.io/ (accessed 2026-12-21).
[^ez-evtx]: EricZimmerman/evtx, *EvtxECmd* README and releases. https://raw.githubusercontent.com/EricZimmerman/evtx/master/README.md (accessed 2026-12-21).
[^ez-mft]: EricZimmerman/MFTECmd, GitHub repository and releases. https://github.com/EricZimmerman/MFTECmd (accessed 2026-12-21).
