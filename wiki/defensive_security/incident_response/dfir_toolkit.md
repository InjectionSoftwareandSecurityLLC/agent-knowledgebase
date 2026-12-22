---
title: The DFIR Toolkit - Collection, Analysis and Case Tools
summary: "A map of the digital forensics and incident response tools a small team can choose from: evidence collection (Velociraptor, UAC, KAPE), memory, timelines, malware triage, case tracking and cloud and identity logs, with licenses, who maintains each and how current each was in December 2026."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/collect_forensic_evidence/SKILL.md
  - ../../../skills/defensive_security/incident_response/respond_to_security_incident/SKILL.md
  - ../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md
external: []
last_verified: 2026-12-19
---

# The DFIR Toolkit - Collection, Analysis and Case Tools

> **In short:** For a small team the free, maintained defaults are Velociraptor or UAC to collect from hosts, AVML and Volatility 3 for memory, Plaso with Timesketch or Hayabusa for timelines, and DFIR-IRIS to track a case. Cloud and SaaS evidence is mostly logs and snapshots you must secure before the provider's retention runs out. Several once-standard tools are now dormant, archived or commercial, and the table below says which.

Digital forensics and incident response (DFIR) is a field where tool lists age fast: a collector everyone used in 2019 may not have had a release since. This article groups the tools by the job they do, says how to choose among them for a team of one to ten people running Linux servers and a cloud account (with the Windows and Active Directory equivalents where they matter), and records each tool's license, maintainer and maturity as of December 2026. The principles of evidence handling (order of volatility, chain of custody) are in [Digital Forensics Basics](digital_forensics_basics.md) and are not repeated here. The attack side of any of these tools belongs to the [security domain](../../../skills/offensive_security/SKILL.md).

## How to choose

Four questions decide most of it.

1. **Is the machine still running, and can you reach it?** A running host can give you memory and live state; a snapshot or disk image gives you only what was on disk. Collect from the running host first, in the order set by RFC 3227: "proceed from the volatile to the less volatile."[^rfc]
2. **How many hosts?** For one or two servers, a single script or binary run over SSH is enough. For ten or more, or a mixed Windows and Linux estate, an agent you can push a collection to (Velociraptor) saves hours.
3. **Can the evidence leave your control?** Free web sandboxes and lookup sites publish or share what you upload. Self-hosted tools keep data with you but cost setup time. See [where data goes](#where-your-data-goes).
4. **Who will still be maintaining it next year?** Prefer projects with a release in the last year, a foundation or company behind them, and documentation. Treat one-person projects as optional extras.

## The tools by job

The "maturity" column is the latest release (or, where the project makes none, the last push) read from the project's own GitHub page on 2026-12-19. "Maintainer" is the owner of the repository that holds the code. A recent date means the tool is alive; it does not mean it is the right choice for you.

| Job | Tool | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|---|
| Collect, many hosts | Velociraptor | Agent and server platform that runs queries and gathers artifacts, with a standalone offline collector[^vr-docs] | AGPL-3.0[^vr-license] | Velocidex (GitHub org) | v0.77.5, 2026-12-17[^vr-repo] |
| Collect, Unix-like | UAC (Unix-like Artifacts Collector) | A shell-only collector that respects the order of volatility, for Linux, macOS, ESXi, BSD and others[^uac-readme] | Apache-2.0 | Thiago Lahr (tclahr) | v3.5.0, 2026-12-07[^uac-repo] |
| Collect, Windows | KAPE | Kroll's triage collector and parser driven by "targets" and "modules"; Windows only, closed source[^kape] | Free to download; commercial use needs a paid enterprise license[^kape] | Kroll | Kroll's page lists a Q4 2024 update as the newest[^kape] |
| Collect, Windows | KapeFiles | The community target definitions KAPE uses, also reused by Velociraptor[^vr-bulk] | MIT | Eric Zimmerman and contributors | Updated 2026-12-19 (no releases)[^kapefiles] |
| Collect, Windows | CyLR | A small collector that gathers key artifacts into an archive | GPL-3.0 | Individual | Dormant: last release 2.2.0 on 2021-02-03[^cylr] |
| Memory, Linux | AVML | Static Rust binary that writes a memory image without building anything on the target[^avml] | MIT | Microsoft | v0.22.0, 2026-11-30[^avml-repo] |
| Memory, Linux | LiME | Kernel module for memory capture, built per kernel[^lime] | GPL-2.0 | jtsylve (the old 504ensicsLabs address redirects to it) | v1.12.0, 2026-03-31[^lime-repo] |
| Memory, Windows | WinPmem | Open-source physical memory driver and imager[^winpmem] | Apache-2.0 | Velocidex | Last non-pre-release v4.0.rc1, 2020-10-12; a pre-release 2024-11-23; repository pushed 2026-12-13[^winpmem-repo] |
| Memory analysis | Volatility 3 | Python framework that extracts artifacts from memory images[^vol3] | Volatility Software License (custom)[^vol3] | Volatility Foundation | v2.28.2, 2026-09-17[^vol3-repo] |
| Memory analysis | Volatility 2 | The original framework | GPL-2.0 | Volatility Foundation | Archived; last release 2.6.1, 2024-04-09[^vol2] |
| Memory analysis | MemProcFS | Presents a memory image as a file system and an API[^memprocfs] | AGPL-3.0 | Ulf Frisk (ufrisk) | v5.19, 2026-10-05[^memprocfs-repo] |
| Super-timeline | Plaso (log2timeline) | Engine that parses many artifact types into one event store[^plaso] | Apache-2.0 | log2timeline project | 20261027[^plaso-repo] |
| Timeline review | Timesketch | Collaborative timeline analysis on OpenSearch[^ts] | Apache-2.0 | Google code, "not an official Google product"[^ts] | 20261014[^ts-repo] |
| Windows event logs | Hayabusa | Sigma-based timeline and hunting tool for Windows event logs[^hayabusa] | Reciprocal Public License 1.5[^hayabusa] | Yamato Security | v4.5.2, 2026-12-08[^hayabusa-repo] |
| Windows event logs | Chainsaw | Fast search and Sigma hunting over event logs and the MFT[^chainsaw] | GPL-3.0 | WithSecure (repository now under WithSecureOpenSource) | v2.18.1, 2026-11-29[^chainsaw-repo] |
| Windows artifacts | Eric Zimmerman's tools | Parsers for the MFT, event logs, registry and more[^ez] | MIT for the repositories checked[^ez-repo] | Eric Zimmerman | EvtxECmd 2026.12.0 and MFTECmd 2026.10.1 listed[^ez] |
| File triage | capa | Reports what an executable can do, from a rule set[^capa] | Apache-2.0 | Mandiant | v10.0.0, 2026-10-16[^capa-repo] |
| File triage | FLOSS | Extracts and deobfuscates strings from binaries[^floss] | Apache-2.0 | Mandiant | v3.2.0, 2026-10-16[^floss-repo] |
| File triage | Detect It Easy | Identifies file types, packers and compilers[^die] | MIT | horsicq | v4.0.0, 2026-11-05[^die-repo] |
| File triage | YARA-X | Rust rewrite of YARA's pattern matching[^yarax] | BSD-3-Clause | VirusTotal | v1.25.0, 2026-11-26[^yarax-repo] |
| File triage | YARA | The original rule engine, now in maintenance mode[^yara] | BSD-3-Clause | VirusTotal | Bug fixes only[^yarax-blog] |
| Sandbox, self-hosted | CAPEv2 | Malware sandbox derived from Cuckoo, with payload and config extraction[^cape] | GPL-3.0 (license file) | Kevin O'Reilly and contributors | Pushed 2026-12-18; no releases[^cape-repo] |
| Case tracking | DFIR-IRIS | Web platform for responders to share investigation details[^iris] | LGPL-3.0 | dfir-iris project | v2.4.29 stable, 2026-08-10; v3 is in beta[^iris] |
| Case tracking | TheHive | Case management, now sold commercially; the open-source repository is archived[^thehive-repo] | AGPL-3.0 in the archived repository | StrangeBee | Free Community Edition limited to non-commercial use[^thehive-ce] |
| Microsoft 365 and Entra | Microsoft-Extractor-Suite | PowerShell collector for the unified audit log, sign-in logs, mailbox rules and more[^mes] | GPL-2.0 | Invictus Incident Response | V4.1.0, 2026-05-06[^mes-repo] |
| Microsoft 365 | Hawk | PowerShell tool for gathering data on Microsoft 365 intrusions[^hawk] | MIT | T0pCyber community | Pushed 2026-06-10; no releases[^hawk] |
| Google Workspace | GAM | Command-line tool that manages and reports on Google Workspace | Apache-2.0 | GAM team | v7.57.01, 2026-12-19[^gam-repo] |

A few of these deserve more than a row.

### Collecting from hosts

**Velociraptor** describes itself as "a unique, enterprise grade, open-source platform for endpoint monitoring, digital forensic and cyber response."[^vr-docs] Normally an agent runs on each endpoint, but for a host where you cannot install one, it builds an *offline collector*: a single binary "pre-configured to automatically collect a selected set of artifacts" whose output goes to a container file instead of the server.[^vr-offline] Because that file may hold sensitive data, "offline collectors can encrypt or password-protect this file so that it's secure while in transit."[^vr-offline] The documentation recommends the certificate-based scheme over a fixed password, since a fixed password sits inside the collector binary where anyone holding it can read it.[^vr-offline] Its Triage Artifacts project turns the KapeFiles targets into a Windows artifact and keeps a Linux one built on UAC.[^vr-bulk] The project's own support policy says it is "an open source project maintained and run by the community."[^vr-support]

**UAC** is the lightest option for a Linux server. It "runs on any Unix-like system, regardless of the processor architecture," needs "no installation", and "adheres to the order of volatility", with profiles you can edit in YAML.[^uac-readme] One command collects the incident-response triage set (`./uac -p ir_triage /tmp`), and it can acquire Linux memory too by calling other tools.[^uac-readme]

**KAPE** is a Windows tool and is the one with a licensing condition. Kroll says it "is free for download" and adds: "If you're using KAPE commercially, we now have an enterprise license that will enable you to use KAPE on any engagements."[^kape] A consultancy or managed provider using it for clients therefore needs the paid license; an internal team investigating its own estate should read Kroll's terms or choose Velociraptor, which is open source. Its targets are plain YAML, so they remain useful beyond KAPE.[^kape]

**CyLR** is worth knowing only so that you do not rely on it by accident: its last release was in 2021 and its last commit predates 2022, so treat it as unmaintained and use Velociraptor's offline collector or KAPE.[^cylr]

### Memory and timelines

Memory acquisition and analysis are covered in [Memory Forensics](memory_forensics.md); timelines in [Timeline Analysis](timeline_analysis.md); phishing and file triage in [Phishing Analysis](phishing_analysis.md) and [Malware Triage for Defenders](malware_triage_for_defenders.md).

### Case tracking

A case tool holds the evidence list, the timeline of what the team did, and who owns each task. For a team of one to five, a shared document is a legitimate start. When you want a tool, **DFIR-IRIS** is the free self-hosted choice: it is LGPL-3.0, has a stable 2.4 line and warns that its v3 beta is "not recommended for production use."[^iris] **TheHive** was the usual answer until its owner moved it to a commercial model: the old 3.x and 4.x repositories are archived, "TheHive is now distributed as a commercial version", and the free Community Edition "is reserved for non-commercial use such as learning, academic research and personal home labs", limited to two users and one organization.[^thehive-ce][^thehive-repo] A company running its own incident response therefore needs a paid TheHive license or another tool.

## Cloud and SaaS evidence

In a cloud account most evidence is logs and snapshots, and both have clocks on them.

- **Disk.** An Amazon EBS snapshot is point-in-time and asynchronous, and it "includes only the data that was written to the volume at the time the snapshot was requested. It does not include data that has been cached by applications or the operating system."[^ebs] So a snapshot of a running instance holds no memory. AWS recommends stopping an instance before snapshotting its root volume for consistency, which is the opposite of what memory forensics needs; the trade-off is yours to make and to log.[^ebs] `aws ec2 create-snapshots` makes crash-consistent snapshots of every volume attached to an instance in one call.[^create-snapshots]
- **AWS API activity.** CloudTrail's event history is "a viewable, searchable, downloadable, and immutable record of the past 90 days of management events."[^trail-history] It shows management events only and is separate from any trail you configure.[^trail-history] For anything longer you need a trail that writes to storage you control. With log file integrity validation CloudTrail signs hourly digest files, which makes it "computationally infeasible to modify, delete or forge CloudTrail log files without detection."[^trail-validate]
- **Microsoft 365.** Audit (Standard) retains records for 180 days, which "means you can search for activities that occurred within the past six months."[^purview] Entra sign-in and audit logs are kept separately: 7 days on the free tier and 30 days on P1 and P2.[^entra] Export early; Microsoft-Extractor-Suite and Hawk gather the common sources.
- **Google Workspace.** The Admin console's Reports API serves activity reports for Admin, Login, OAuth Token and Drive events.[^gws-reports] GAM can pull them from the command line. A retention figure for these reports was not verified for this article; check Google's documentation for your edition and export promptly.

Treat a forensic copy as sensitive. Share a snapshot into a dedicated, locked-down forensic account rather than analysing it in the production one (this is common practice, not a quotation from the sources above).

## Where your data goes

| Tool or service | Where evidence goes | Why it matters |
|---|---|---|
| Velociraptor server | Your server, or the cloud storage you configure for offline collectors | Self-hosted; the collector can upload to a destination you set[^vr-offline] |
| AVML | Local file, or an upload to Azure Blob, an HTTP PUT URL, or a TCP listener; the TCP stream has "No TLS"[^avml] | Pair a TCP stream with an SSH tunnel; use short-lived signed URLs |
| CyberChef | Nowhere: input "is ever sent to the CyberChef web server" is false; the page says no input is ever sent[^cyberchef] | Safe for sensitive strings; run a local copy to be certain |
| Free sandboxes and lookup sites | Their servers, and sometimes the public | Tria.ge says its free sandbox's "submissions are publicly visible and cannot be deleted"[^triage-faq] |
| Timesketch, Plaso, DFIR-IRIS | Your servers | Evidence stays with you |

The detailed rules for uploading files and URLs are in [Phishing Analysis](phishing_analysis.md) and [Malware Triage for Defenders](malware_triage_for_defenders.md).

## Not tipping off an attacker

RFC 3227 warns that "simply disconnecting or filtering from the network may trigger 'deadman switches' that detect when they're off the net and wipe evidence."[^rfc] The same reasoning (an interpretation, not a quotation) argues for collecting from outside the host first: a provider snapshot or a cloud log export touches nothing on the machine, whereas installing an agent, creating an account or resetting a password is visible to an attacker who is watching. Do the quiet collection, move your coordination to a channel the attacker cannot read, and only then act on the host.

## Verifying what you collected

A manifest of hashes lets you prove, later, that nothing changed. The script below builds one, verifies it, and shows what a change and an extra file look like. For the creation side on a live host see the manifest helper in [Digital Forensics Basics](digital_forensics_basics.md#chain-of-custody-and-notes).

<!-- check: run -->
```python
import hashlib
import json
import tempfile
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(folder):
    return {p.name: sha256(p) for p in sorted(Path(folder).iterdir()) if p.name != "manifest.json"}


def verify(folder):
    manifest = json.loads((Path(folder) / "manifest.json").read_text())
    problems = []
    for name, expected in manifest.items():
        p = Path(folder) / name
        if not p.exists():
            problems.append(f"missing: {name}")
        elif sha256(p) != expected:
            problems.append(f"changed: {name}")
    extra = {p.name for p in Path(folder).iterdir()} - set(manifest) - {"manifest.json"}
    problems += [f"not in manifest: {n}" for n in sorted(extra)]
    return problems


with tempfile.TemporaryDirectory() as d:
    (Path(d) / "ps.txt").write_text("process list\n")
    (Path(d) / "ss.txt").write_text("sockets\n")
    (Path(d) / "manifest.json").write_text(json.dumps(build(d), indent=1))
    print("fresh:", verify(d) or "ok")
    (Path(d) / "ps.txt").write_text("process list, edited\n")
    (Path(d) / "extra.txt").write_text("new file\n")
    print("after changes:", verify(d))
```

Output:

<!-- check: output -->
```
fresh: ok
after changes: ['changed: ps.txt', 'not in manifest: extra.txt']
```

## Further reading

- [Digital Forensics Basics for a Compromised Server](digital_forensics_basics.md): the order of volatility, custody and a Linux live-response routine.
- [The Security Incident Response Lifecycle](incident_response_lifecycle.md): where collection fits in the response.
- [Memory Forensics](memory_forensics.md) and [Timeline Analysis](timeline_analysis.md): the two analysis stages after collection.

## References

[^rfc]: D. Brezinski and T. Killalea, *Guidelines for Evidence Collection and Archiving*, RFC 3227, February 2002. https://www.rfc-editor.org/rfc/rfc3227 (accessed 2026-12-19).
[^vr-docs]: Velociraptor documentation, *Velociraptor Overview*. https://docs.velociraptor.app/docs/overview/ (accessed 2026-12-19).
[^vr-offline]: Velociraptor documentation, *Offline Collections*. https://docs.velociraptor.app/docs/deployment/offline_collections/ (accessed 2026-12-19).
[^vr-bulk]: Velociraptor documentation, *Bulk File Acquisition*. https://docs.velociraptor.app/docs/file_collection/bulk/ (accessed 2026-12-19).
[^vr-support]: Velociraptor documentation, *The Velociraptor Support Policy*. https://docs.velociraptor.app/docs/overview/support/ (accessed 2026-12-19).
[^vr-license]: Velocidex, Velociraptor `LICENSE` file (GNU Affero General Public License, version 3). https://raw.githubusercontent.com/Velocidex/velociraptor/master/LICENSE (accessed 2026-12-19).
[^vr-repo]: Velocidex/velociraptor, GitHub repository and releases. https://github.com/Velocidex/velociraptor/releases (accessed 2026-12-19).
[^uac-readme]: tclahr, *Unix-like Artifacts Collector (UAC)*, README. https://raw.githubusercontent.com/tclahr/uac/main/README.md (accessed 2026-12-19).
[^uac-repo]: tclahr/uac, GitHub releases. https://github.com/tclahr/uac/releases (accessed 2026-12-19).
[^kape]: Kroll, *Introducing KAPE - Kroll Artifact Parser and Extractor*, 14 February 2019 (page updated since). https://www.kroll.com/en/insights/publications/cyber/kroll-artifact-parser-extractor-kape (accessed 2026-12-19).
[^kapefiles]: EricZimmerman/KapeFiles, GitHub repository. https://github.com/EricZimmerman/KapeFiles (accessed 2026-12-19).
[^cylr]: orlikoski/CyLR, GitHub releases. https://github.com/orlikoski/CyLR/releases (accessed 2026-12-19).
[^avml]: Microsoft, *AVML (Acquire Volatile Memory for Linux)*, README. https://raw.githubusercontent.com/microsoft/avml/main/README.md (accessed 2026-12-19).
[^avml-repo]: microsoft/avml, GitHub releases. https://github.com/microsoft/avml/releases (accessed 2026-12-19).
[^lime]: LiME, README. https://raw.githubusercontent.com/jtsylve/LiME/master/README.md (accessed 2026-12-19).
[^lime-repo]: jtsylve/LiME, GitHub releases. https://github.com/jtsylve/LiME/releases (accessed 2026-12-19).
[^winpmem]: Velocidex, *WinPmem*, README. https://raw.githubusercontent.com/Velocidex/WinPmem/master/README.md (accessed 2026-12-19).
[^winpmem-repo]: Velocidex/WinPmem, GitHub releases. https://github.com/Velocidex/WinPmem/releases (accessed 2026-12-19).
[^vol3]: Volatility Foundation, *Volatility 3*, README. https://raw.githubusercontent.com/volatilityfoundation/volatility3/develop/README.md (accessed 2026-12-19).
[^vol3-repo]: volatilityfoundation/volatility3, GitHub releases. https://github.com/volatilityfoundation/volatility3/releases (accessed 2026-12-19).
[^vol2]: volatilityfoundation/volatility, archived repository README. https://raw.githubusercontent.com/volatilityfoundation/volatility/master/README.txt (accessed 2026-12-19).
[^memprocfs]: Ulf Frisk, *MemProcFS*, README. https://raw.githubusercontent.com/ufrisk/MemProcFS/master/README.md (accessed 2026-12-19).
[^memprocfs-repo]: ufrisk/MemProcFS, GitHub releases. https://github.com/ufrisk/MemProcFS/releases (accessed 2026-12-19).
[^plaso]: log2timeline, *Plaso*, README. https://raw.githubusercontent.com/log2timeline/plaso/main/README.md (accessed 2026-12-19).
[^plaso-repo]: log2timeline/plaso, GitHub releases. https://github.com/log2timeline/plaso/releases (accessed 2026-12-19).
[^ts]: Google, *Timesketch*, README. https://raw.githubusercontent.com/google/timesketch/master/README.md (accessed 2026-12-19).
[^ts-repo]: google/timesketch, GitHub releases. https://github.com/google/timesketch/releases (accessed 2026-12-19).
[^hayabusa]: Yamato Security, *Hayabusa*, README. https://raw.githubusercontent.com/Yamato-Security/hayabusa/main/README.md (accessed 2026-12-19).
[^hayabusa-repo]: Yamato-Security/hayabusa, GitHub releases. https://github.com/Yamato-Security/hayabusa/releases (accessed 2026-12-19).
[^chainsaw]: WithSecure, *Chainsaw*, README. https://raw.githubusercontent.com/WithSecureOpenSource/chainsaw/master/README.md (accessed 2026-12-19).
[^chainsaw-repo]: WithSecureOpenSource/chainsaw, GitHub releases. https://github.com/WithSecureOpenSource/chainsaw/releases (accessed 2026-12-19).
[^ez]: Eric Zimmerman, *Eric Zimmerman's Tools*. https://ericzimmerman.github.io/ (accessed 2026-12-19).
[^ez-repo]: EricZimmerman/MFTECmd, GitHub repository (MIT license), and sibling repositories Registry and PECmd. https://github.com/EricZimmerman/MFTECmd (accessed 2026-12-19).
[^capa]: Mandiant, *capa*, README. https://raw.githubusercontent.com/mandiant/capa/master/README.md (accessed 2026-12-19).
[^capa-repo]: mandiant/capa, GitHub releases. https://github.com/mandiant/capa/releases (accessed 2026-12-19).
[^floss]: Mandiant, *FLARE Obfuscated String Solver*, README. https://raw.githubusercontent.com/mandiant/flare-floss/master/README.md (accessed 2026-12-19).
[^floss-repo]: mandiant/flare-floss, GitHub releases. https://github.com/mandiant/flare-floss/releases (accessed 2026-12-19).
[^die]: horsicq, *Detect It Easy*, README. https://raw.githubusercontent.com/horsicq/Detect-It-Easy/master/README.md (accessed 2026-12-19).
[^die-repo]: horsicq/DIE-engine, GitHub releases. https://github.com/horsicq/DIE-engine/releases (accessed 2026-12-19).
[^yarax]: VirusTotal, *YARA-X*, README. https://raw.githubusercontent.com/VirusTotal/yara-x/main/README.md (accessed 2026-12-19).
[^yarax-repo]: VirusTotal/yara-x, GitHub releases. https://github.com/VirusTotal/yara-x/releases (accessed 2026-12-19).
[^yara]: VirusTotal, *YARA*, README. https://raw.githubusercontent.com/VirusTotal/yara/master/README.md (accessed 2026-12-19).
[^yarax-blog]: Victor M. Alvarez, *YARA-X is stable!*, 4 June 2025. https://virustotal.github.io/yara-x/blog/yara-x-is-stable/ (accessed 2026-12-19).
[^cape]: CAPE Sandbox documentation, *What is CAPE?* https://capev2.readthedocs.io/en/latest/introduction/what.html (accessed 2026-12-19).
[^cape-repo]: kevoreilly/CAPEv2, GitHub repository. https://github.com/kevoreilly/CAPEv2 (accessed 2026-12-19).
[^iris]: dfir-iris, *IRIS (iris-web)*, README. https://raw.githubusercontent.com/dfir-iris/iris-web/master/README.md (accessed 2026-12-19).
[^thehive-repo]: TheHive-Project/TheHive, archived repository README. https://github.com/TheHive-Project/TheHive (accessed 2026-12-19).
[^thehive-ce]: StrangeBee, *TheHive Community Edition*. https://strangebee.com/blog/thehive-community-edition/ (accessed 2026-12-19).
[^mes]: Invictus Incident Response, *Microsoft-Extractor-Suite*, README. https://raw.githubusercontent.com/invictus-ir/Microsoft-Extractor-Suite/main/README.md (accessed 2026-12-19).
[^mes-repo]: invictus-ir/Microsoft-Extractor-Suite, GitHub releases. https://github.com/invictus-ir/Microsoft-Extractor-Suite/releases (accessed 2026-12-19).
[^hawk]: T0pCyber/hawk, GitHub repository. https://github.com/T0pCyber/hawk (accessed 2026-12-19).
[^gam-repo]: GAM-team/GAM, GitHub repository and releases. https://github.com/GAM-team/GAM (accessed 2026-12-19).
[^ebs]: AWS, *Create Amazon EBS snapshots*, Amazon EBS User Guide. https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ebs-creating-snapshot.html (accessed 2026-12-19).
[^create-snapshots]: AWS, *create-snapshots*, AWS CLI Command Reference. https://docs.aws.amazon.com/cli/latest/reference/ec2/create-snapshots.html (accessed 2026-12-19).
[^trail-history]: AWS, *Working with CloudTrail event history*. https://docs.aws.amazon.com/awscloudtrail/latest/userguide/view-cloudtrail-events.html (accessed 2026-12-19).
[^trail-validate]: AWS, *Validating CloudTrail log file integrity*. https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-validation-intro.html (accessed 2026-12-19).
[^purview]: Microsoft, *Learn about auditing solutions in Microsoft Purview*. https://learn.microsoft.com/en-us/purview/audit-solutions-overview (accessed 2026-12-19).
[^entra]: Microsoft, *Microsoft Entra data retention*. https://learn.microsoft.com/en-us/entra/identity/monitoring-health/reference-reports-data-retention (accessed 2026-12-19).
[^gws-reports]: Google, *Reports API Overview*, Admin console. https://developers.google.com/workspace/admin/reports/v1/get-start/getting-started (accessed 2026-12-19).
[^cyberchef]: GCHQ, *CyberChef*, README. https://raw.githubusercontent.com/gchq/CyberChef/master/README.md (accessed 2026-12-19).
[^triage-faq]: Recorded Future, *FAQ*, Triage documentation. https://tria.ge/docs/faq/ (accessed 2026-12-19).