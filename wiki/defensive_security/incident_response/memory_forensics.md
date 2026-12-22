---
title: Memory Forensics
summary: "How to capture and analyze volatile memory during an incident: choosing between AVML, LiME and WinPmem for acquisition, building Linux symbol tables with dwarf2json, triaging with Volatility 3 and MemProcFS, and knowing when to hand off."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/analyze_memory/SKILL.md
  - ../../../skills/defensive_security/incident_response/collect_forensic_evidence/SKILL.md
external: []
last_verified: "2026-12-21"
---

# Memory Forensics

> **In short:** Volatile memory holds running processes, decrypted payloads, network sockets, command history and keys that never touch disk. For a small team on Linux, capture RAM with AVML (a static binary that needs no kernel compilation), build a matching symbol table with `dwarf2json`, and triage the dump with Volatility 3; on Windows, capture with WinPmem and analyze with Volatility 3 or MemProcFS.

Disk snapshots miss everything that lives only in RAM. As noted in [The DFIR Toolkit](dfir_toolkit.md), an Amazon EBS snapshot includes only data already written to the volume and omits memory.[^ebs] If an attacker runs a payload purely in memory, deletes a running binary from disk, or holds credentials in an active process, RAM is the only place those artifacts survive—and they vanish on reboot. This article explains how acquisition and analysis work for Linux and Windows hosts, how the current tools compare, and when a small team should stop and hand off to a specialist.

## Acquisition: getting RAM off the host

RFC 3227 places memory and active process state near the top of the order of volatility, ahead of disk.[^rfc] Every command you run during capture disturbs memory, so keep the footprint small and write the image off the suspect host whenever possible.

### Linux: AVML vs LiME

**AVML** (Acquire Volatile Memory for Linux, MIT, maintained by Microsoft, v0.22.0 as of 2026-12) is the default choice for Linux servers.[^avml][^avml-repo] It is a static Rust binary that runs without on-target compilation or kernel fingerprinting.[^avml] AVML checks `/proc/kcore`, `/dev/crash` and `/dev/mem` in order and stops if it encounters Linux `kernel_lockdown`.[^avml]

Writing a multi-gigabyte memory image to the suspect's own root filesystem risks overwriting deleted files on disk or filling the volume. Use AVML's `stream` subcommand to send bytes directly off-host to an object store via a pre-signed URL or to a listener.[^avml] Because AVML's TCP stream has no TLS, always wrap a TCP capture inside an SSH tunnel or stunnel rather than sending raw RAM over the network.[^avml]

<!-- check: skip: needs avml on target Linux host -->
```bash
# On the analyst workstation: listen locally behind an SSH reverse tunnel
nc -l 9000 > host-ram.lime

# On the suspect Linux host (forwarded port 9000 over SSH -R 9000:127.0.0.1:9000)
sudo ./avml stream tcp 127.0.0.1:9000

# Or stream to a short-lived S3 pre-signed URL with no local file
sudo ./avml acquire --compress --url "$PRESIGNED_URL" --delete /tmp/ram.lime.compressed
```

**LiME** (Linux Memory Extractor, GPL-2.0, v1.12.0 as of 2026-12) is a loadable kernel module (LKM) for Linux and Android.[^lime][^lime-repo] Because it runs in kernel space via `insmod`, it must be compiled against the exact kernel headers of the target—an extra step that fails or risks panicking the host if headers do not match.[^lime] Use LiME only when AVML cannot read `/proc/kcore` or `/dev/mem` (or on embedded/Android kernels) and you have pre-built and tested the module on an identical kernel image.

<!-- check: skip: needs compiled LiME kernel module -->
```bash
sudo insmod ./lime-"$(uname -r)".ko "path=tcp:4444 format=lime localhostonly=1"
```

### Windows and virtual machines

**WinPmem** (Apache-2.0, maintained by Velocidex) is the open-source physical memory driver and imager for Windows.[^winpmem] Its standalone `winpmem_mini_x64.exe` binary embeds both 32-bit and 64-bit signed drivers, loads the matching driver automatically, writes a raw dump, and unloads the driver afterward.[^winpmem] Note that its latest non-pre-release tag (`v4.0.rc1`) dates from 2020, with a pre-release in 2024 and repository activity in December 2026.[^winpmem-repo] Where a signed third-party binary is preferred on modern Windows builds, MemProcFS also supports live capture via Magnet DumpIt.[^memprocfs]

<!-- check: skip: needs WinPmem on Windows host -->
```powershell
.\winpmem_mini_x64.exe C:\temp\physmem.raw
```

**Virtual machines.** If you control the hypervisor (Proxmox, VMware, QEMU/KVM), suspending or snapshotting VM memory from outside the guest avoids running any acquisition tool inside the compromised OS. On a public cloud VM without hypervisor memory export, you must acquire from inside the guest via AVML or WinPmem before isolating or stopping the instance.

## Analysis tools and symbol tables

Once the memory image is hashed and copied to an isolated analysis workstation, choose your analysis framework:

| Tool | License | Status as of 2026-12 | Strengths and limits |
|---|---|---|---|
| **Volatility 3** | Volatility Software License (VSL) | Active (`v2.28.2`, 2026-09-17)[^vol3-repo] | Industry standard, Python 3.8+, cross-platform plugins; requires matching symbol tables for Linux/macOS[^vol3] |
| **MemProcFS** | AGPL-3.0 | Active (`v5.19`, 2026-10-05)[^memprocfs-repo] | Mounts Windows memory as a virtual filesystem (requires Dokany on Windows, FUSE on Linux); fast triage and built-in FindEvil heuristics[^memprocfs] |
| **Volatility 2** | GPL-2.0 | **Archived** (`2.6.1`, 2024-04-09)[^vol2] | Python 2, unmaintained; use only for legacy dumps unsupported by Volatility 3[^vol2] |

### The symbol table hurdle on Linux

Volatility 3 interprets raw memory bytes using Intermediate Symbol Files (ISF) in JSON format, which map kernel structures and symbol offsets.[^vol3-basics]

- **Windows:** Volatility 3 automatically queries Microsoft's symbol servers for matching PDB files, converts them, and caches them locally.[^vol3] On an air-gapped analysis box, pre-populate the symbol pack in `volatility3/symbols`.[^vol3]
- **Linux and macOS:** Because distributions compile many kernel variants, a single pre-built symbol pack cannot cover every kernel.[^vol3] Run `banners` on the dump first to read the exact kernel banner string, install the matching debug kernel (`vmlinux` with DWARF info) and `System.map` on a matching clean VM, and generate the ISF JSON with **dwarf2json** (maintained by Volatility Foundation, `v0.9.0`, 2024-10-09; requires at least 8 GB RAM for large DWARF files).[^vol3-linux][^dwarf2json][^dwarf2json-repo] Place the resulting `.json` (or `.json.xz`) inside `volatility3/symbols/linux/`.[^vol3-linux]

<!-- check: skip: needs dwarf2json and kernel debug symbols -->
```bash
# 1. Identify the kernel version from the memory dump
vol -f host-ram.lime banners

# 2. On a clean machine with the matching debug kernel package installed:
./dwarf2json linux --elf /usr/lib/debug/boot/vmlinux-"$KVER" \
  --system-map /boot/System.map-"$KVER" > linux-kernel.json
```

If you used AVML with `--compress`, decompress the image back to standard LiME format on your workstation before feeding it to Volatility 3: `avml convert host-ram.lime.compressed host-ram.lime`.[^avml]

## What to look for in a triage pass

Start with process trees, command lines, network state, and executable memory anomalies rather than dumping every module.

### Linux triage plugins (Volatility 3)

- `linux.boottime`: establishes the system boot time in UTC to anchor your timeline.[^vol3-linux]
- `linux.pslist` and `linux.pstree`: lists active processes and parent-child hierarchies, exposing unexpected children under system daemons or web servers.[^vol3-linux]
- `linux.bash`: recovers commands executed in bash shells from memory, even if `HISTFILE` was unset or cleared on disk.[^vol3-linux]
- `linux.sockstat` and `linux.ip.Addr`: inspects active network sockets, listening ports, and interface addresses (including promiscuous interfaces or unexpected namespaces).[^vol3-linux]
- `linux.lsof` and `linux.lsmod`: lists open file descriptors per process and loaded kernel modules.
- `linux.malfind`: scans process memory for anonymous, unbacked `rwx` (read-write-execute) mappings that may indicate injected shellcode or fileless payloads.[^vol3-linux]

<!-- check: skip: needs volatility3 and memory dump -->
```bash
vol -f host-ram.lime linux.boottime
vol -f host-ram.lime linux.pstree
vol -f host-ram.lime linux.bash
vol -f host-ram.lime linux.sockstat
vol -f host-ram.lime linux.malfind
```

### Windows triage (Volatility 3 and MemProcFS)

On Windows images, check `windows.info` to confirm OS build and symbol resolution, then run `windows.pslist`, `windows.pstree`, `windows.cmdline`, `windows.dlllist`, `windows.netscan`, and `windows.malfind`.[^vol3][^vol3-win] Look for system binaries (`svchost.exe`, `lsass.exe`) with unusual parents or command lines, unexpected outbound TCP connections, and unbacked executable memory regions.

When using **MemProcFS** on Windows dumps, mounting the image with `-forensic 1` exposes parsed process directories, command lines, registry hives, event logs, and a FindEvil report as ordinary files you can browse or grep.[^memprocfs]

## When to stop and hand off

Memory triage for a small team aims to confirm compromise, locate the initial process or C2 address, and decide what must be rebuilt and rotated. Hand off the raw, hashed memory dump (and its kernel debug symbols) to a specialist DFIR firm when:

- Evidence points to a **kernel-mode rootkit** (hidden modules, hooked syscalls, mismatched process lists) that requires deep kernel structure analysis.
- `malfind` reveals **packed or obfuscated in-memory implants** whose C2 protocol or configuration you need extracted for scoping.
- Legal counsel or cyber insurance requires **expert witness testimony** or strict courtroom chain-of-custody validation.

Never analyze the only copy of a dump directly, and do not upload full memory dumps (which contain plaintext secrets, customer PII, and session tokens) to third-party web services.

## Further reading

- [Digital Forensics Basics for a Compromised Server](digital_forensics_basics.md): order of volatility, disk snapshots, and chain-of-custody hashing.
- [The DFIR Toolkit](dfir_toolkit.md): licensing and maturity of collection and analysis tools.
- [Timeline Analysis](timeline_analysis.md): correlating process and network findings with disk and event-log timelines.

## References

[^ebs]: AWS, *Create Amazon EBS snapshots*, Amazon EBS User Guide. https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ebs-creating-snapshot.html (accessed 2026-12-21).
[^rfc]: D. Brezinski and T. Killalea, *Guidelines for Evidence Collection and Archiving*, RFC 3227, February 2002. https://www.rfc-editor.org/rfc/rfc3227 (accessed 2026-12-21).
[^avml]: Microsoft, *AVML (Acquire Volatile Memory for Linux)*, README. https://raw.githubusercontent.com/microsoft/avml/main/README.md (accessed 2026-12-21).
[^avml-repo]: microsoft/avml, GitHub releases. https://github.com/microsoft/avml/releases (accessed 2026-12-21).
[^lime]: jtsylve, *LiME ~ Linux Memory Extractor*, README. https://raw.githubusercontent.com/jtsylve/LiME/master/README.md (accessed 2026-12-21).
[^lime-repo]: jtsylve/LiME, GitHub releases. https://github.com/jtsylve/LiME/releases (accessed 2026-12-21).
[^winpmem]: Velocidex, *WinPmem*, README. https://raw.githubusercontent.com/Velocidex/WinPmem/master/README.md (accessed 2026-12-21).
[^winpmem-repo]: Velocidex/WinPmem, GitHub releases. https://github.com/Velocidex/WinPmem/releases (accessed 2026-12-21).
[^memprocfs]: Ulf Frisk, *MemProcFS*, README. https://raw.githubusercontent.com/ufrisk/MemProcFS/master/README.md (accessed 2026-12-21).
[^memprocfs-repo]: ufrisk/MemProcFS, GitHub releases. https://github.com/ufrisk/MemProcFS/releases (accessed 2026-12-21).
[^vol3]: Volatility Foundation, *Volatility 3*, README. https://raw.githubusercontent.com/volatilityfoundation/volatility3/develop/README.md (accessed 2026-12-21).
[^vol3-repo]: volatilityfoundation/volatility3, GitHub releases. https://github.com/volatilityfoundation/volatility3/releases (accessed 2026-12-21).
[^vol3-basics]: Volatility Foundation, *Volatility 3 Basics*, Volatility 3 documentation. https://volatility3.readthedocs.io/en/latest/basics.html (accessed 2026-12-21).
[^vol3-linux]: Volatility Foundation, *Linux Tutorial*, Volatility 3 documentation. https://volatility3.readthedocs.io/en/latest/getting-started-linux-tutorial.html (accessed 2026-12-21).
[^vol3-win]: Volatility Foundation, *Windows Tutorial*, Volatility 3 documentation. https://volatility3.readthedocs.io/en/latest/getting-started-windows-tutorial.html (accessed 2026-12-21).
[^vol2]: volatilityfoundation/volatility, archived repository README. https://raw.githubusercontent.com/volatilityfoundation/volatility/master/README.txt (accessed 2026-12-21).
[^dwarf2json]: Volatility Foundation, *dwarf2json*, README. https://raw.githubusercontent.com/volatilityfoundation/dwarf2json/master/README.md (accessed 2026-12-21).
[^dwarf2json-repo]: volatilityfoundation/dwarf2json, GitHub releases. https://github.com/volatilityfoundation/dwarf2json/releases (accessed 2026-12-21).
