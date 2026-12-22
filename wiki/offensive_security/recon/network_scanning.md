---
title: Network Scanning
summary: Host discovery and port scanning — the active techniques that turn a scoped IP range into a list of live hosts and open ports, from Nmap's own documentation and the maintainer's own scanners.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/scan_network/SKILL.md
external: []
last_verified: 2026-12-12
---

# Network Scanning

> **In short:** Host discovery answers "is anything there?"; port scanning answers "what's listening?" Both are active reconnaissance — ATT&CK's own term for scanning IP blocks and probing for listening services — so both run only against addresses the scope file names, and only after passive recon ([DNS and domain recon](dns_and_domain_recon.md)) has narrowed the range worth touching.

## Host discovery

Before spending time scanning ports, it's worth confirming a host is even up. Nmap's manual explains why this step exists on its own: "Host discovery is sometimes called ping scan, but it goes well beyond the simple ICMP echo request packets associated with the ubiquitous ping tool," because on most networks "only a small percentage of IP addresses are active at any given time."[^nmap-host] Left to its defaults, Nmap doesn't rely on one probe type: "If no host discovery options are given, Nmap sends an ICMP echo request, a TCP SYN packet to port 443, a TCP ACK packet to port 80, and an ICMP timestamp request."[^nmap-host] Any one of those getting a response is enough to call the host up.

This is exactly what ATT&CK describes for scanning IP blocks: "Scans may range from simple pings (ICMP requests and responses) to more nuanced scans that may reveal host software/versions via server banners or other network artifacts."[^t1595-001] Host discovery is the cheap, low-signal end of that range; later probes get more specific and more visible.

## Port scanning techniques

Once a host answers, port scanning finds what's listening on it. The default and most common technique is the TCP SYN scan: "SYN scan is the default and most popular scan option for good reasons. It can be performed quickly, scanning thousands of ports per second on a fast network not hampered by restrictive firewalls. It is also relatively unobtrusive and stealthy since it never completes TCP connections."[^nmap-ports] Nmap's manual calls this half-open scanning: "you send a SYN packet, as if you are going to open a real connection and then wait for a response. A SYN/ACK indicates the port is listening (open), while a RST (reset) is indicative of a non-listener."[^nmap-ports]

A SYN scan needs raw-socket privileges. Where that isn't available, a **TCP connect scan** — completing the full three-way handshake like any ordinary client — gets the same open/closed answer without needing them, at the cost of being fully visible as a real connection in the target's own logs. The maintainer's own scanners work this way: `3ndG4me`'s [Simple-Port-Scanner](https://github.com/3ndG4me/Simple-Port-Scanner) (Python) and its Go rewrite [Gortscanner](https://github.com/3ndG4me/Gortscanner) both open a TCP connection to each target port and report whether it succeeds, taking a host or CIDR range and a port or port range as arguments — Gortscanner's README gives the example `gortscanner 192.168.0.1/24 1-1024`.[^gortscanner] The Go version's README notes it exists mainly for speed and portability: "Significantly faster than the python version," "especially thanks to multithreaded goroutines," and "makes it easy to drop a binary and not deal with python dependencies."[^gortscanner]

This is a deliberately simple connect scanner, not a substitute for Nmap's full technique set — no SYN, FIN/NULL/Xmas, or service detection — and its own README is candid that it's "the most basic stupid portscanner there is to just test for open ports," useful when "firewalls are tough" and a plain TCP connect from inside or outside the perimeter still gets through.[^portscanner]

## Why technique choice matters here

- **Stealth vs. reliability.** A SYN scan's half-open connections are less likely to appear in an application's own connection logs than a full connect scan; a connect scan needs no special privileges and works from any account that can open sockets.
- **Evasion is a separate decision, not a default.** Nmap's firewall/IDS evasion chapter exists because "network obstructions such as firewalls can make mapping a network exceedingly difficult" and organizations deploy them specifically to stifle this kind of reconnaissance.[^nmap-fw] Evasion techniques change the engagement's detectability and are chosen deliberately against the rules of engagement, not applied by default.
- **Pacing.** Scanning "thousands of ports per second" is a feature against a lab target and a liability against a production one; rate and timing are tuned to what the scope file and rules of engagement allow.

## What this feeds

An open-port list is what [service enumeration](service_enumeration.md) identifies by name and version, and what [attack surface mapping](attack_surface_mapping.md) turns into the technology layer of the target picture.

## References

[^nmap-host]: Gordon "Fyodor" Lyon, *Nmap Network Scanning*, Host Discovery chapter, Nmap.org. https://nmap.org/book/man-host-discovery.html (accessed 2026-12-12).
[^t1595-001]: MITRE ATT&CK, *Active Scanning: Scanning IP Blocks, Sub-technique T1595.001*, Enterprise Matrix. https://attack.mitre.org/techniques/T1595/001/ (accessed 2026-12-12).
[^nmap-ports]: Gordon "Fyodor" Lyon, *Nmap Network Scanning*, Port Scanning Techniques chapter, Nmap.org. https://nmap.org/book/man-port-scanning-techniques.html (accessed 2026-12-12).
[^gortscanner]: 3ndG4me, *Gortscanner: Simple port scanner rewritten in go*, GitHub README. https://github.com/3ndG4me/Gortscanner (accessed 2026-12-12).
[^portscanner]: 3ndG4me, *Simple-Port-Scanner: A Simple Port Scanner in python3*, GitHub README. https://github.com/3ndG4me/Simple-Port-Scanner (accessed 2026-12-12).
[^nmap-fw]: Gordon "Fyodor" Lyon, *Nmap Network Scanning*, Firewall/IDS Evasion and Spoofing chapter, Nmap.org. https://nmap.org/book/man-bypass-firewalls-ids.html (accessed 2026-12-12).
