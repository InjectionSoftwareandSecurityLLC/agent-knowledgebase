---
name: analyze_memory
description: >
  Acquire volatile memory from Linux, Windows, or VMs (AVML, WinPmem, LiME,
  hypervisor dumps) and triage RAM dumps with Volatility 3, dwarf2json, or
  MemProcFS to spot fileless payloads, deleted binaries, sockets, and shell
  history. Use when an incident requires inspecting running RAM state.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/memory_forensics.md
external: []
---

# Analyze Memory

**Use this when:** a compromised host may hold fileless malware, unlinked binaries, injected shellcode, C2 sockets, or command history in RAM that disk snapshots will miss.

## Rules
- **Capture RAM before rebooting or powering off**; memory vanishes on shutdown.
- **Stream captures off-host** whenever possible; never write a multi-gigabyte image to the compromised root volume.
- **Encrypt transport**: `avml stream tcp` uses unencrypted TCP—always tunnel it over SSH or stunnel, or use a short-lived signed S3/Blob URL.
- **Never upload memory dumps to public services**; RAM contains plaintext keys, tokens, and customer data.
- **Analyze a copy** of the hashed image on an isolated workstation.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Linux capture | AVML (`avml`) | LiME (LKM), hypervisor dump | AVML is MIT, static Rust binary, no kernel build; fails if `kernel_lockdown` is enabled |
| Windows capture | WinPmem (`winpmem_mini_x64.exe`) | Magnet DumpIt, hypervisor dump | WinPmem is Apache-2.0 standalone binary; check driver signing on target OS |
| Cross-platform analysis | Volatility 3 (`vol`) | MemProcFS (Windows), Volatility 2 (archived) | Volatility 3 uses VSL license; Windows symbols auto-fetch, Linux/macOS need `dwarf2json` ISFs |
| Linux symbol generation | `dwarf2json` | Pre-built community ISFs | Run on a clean machine with matching `vmlinux` DWARF debug symbols and `System.map` |

## Steps
1. Capture and hash the memory image before stopping the host:
   - Linux: stream over an SSH tunnel (`sudo ./avml stream tcp 127.0.0.1:9000`) or to a pre-signed URL (`sudo ./avml acquire --compress --url "$URL" --delete /tmp/ram.lime.compressed`).
   - Windows: run `winpmem_mini_x64.exe physmem.raw` writing to external or network storage.
2. Hash the received dump (`sha256sum`), record it in the custody log, and copy it to an isolated analysis VM. If compressed with AVML, run `avml convert ram.lime.compressed ram.lime`.
3. Resolve kernel symbols:
   - Windows: let Volatility 3 fetch PDB symbols (or provide an offline symbol pack in `volatility3/symbols`).
   - Linux: run `vol -f ram.lime banners`, then generate a matching ISF JSON on a clean matching kernel with `dwarf2json linux --elf /usr/lib/debug/boot/vmlinux-"$KVER" --system-map /boot/System.map-"$KVER" > linux.json` and place it under `volatility3/symbols/linux/`.
4. Run first-pass triage plugins:
   - Linux: `linux.boottime`, `linux.pstree`, `linux.bash`, `linux.sockstat`, `linux.lsof`, `linux.lsmod`, `linux.malfind`.
   - Windows: `windows.info`, `windows.pstree`, `windows.cmdline`, `windows.netscan`, `windows.dlllist`, `windows.malfind` (or mount with `MemProcFS -forensic 1`).
5. Extract suspicious processes, sockets, and IOCs into the UTC incident timeline.

## Decisions
- If `kernel_lockdown` blocks AVML → capture from the hypervisor if self-hosted, or fall back to disk snapshot + live read-only triage.
- If `linux.malfind` or `lsmod` points to a kernel rootkit, or an implant is heavily packed/obfuscated → stop and hand the hashed dump and ISF symbols to a specialist DFIR firm.
- If unsure → grill the maintainer.
