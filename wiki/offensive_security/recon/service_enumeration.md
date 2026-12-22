---
title: Service Enumeration
summary: Banner grabbing and version/service identification once a port is known open, from Nmap's version-detection docs and OWASP's web-server fingerprinting guide, plus the maintainer's Mongo-Scanner.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/enumerate_services/SKILL.md
external: []
last_verified: 2026-12-12
---

# Service Enumeration

> **In short:** An open port only names a number. Service enumeration identifies what's actually listening — the software, its version, sometimes its configuration — by grabbing a banner, sending a probe that service is known to answer, or connecting with the service's own client protocol. That identification is what turns a scan result into something [attack surface mapping](attack_surface_mapping.md) and later exploitation can act on.

## Why a port number isn't enough

Nmap's documentation is blunt about this: port-to-service lookup from a well-known-ports database "is usually accurate—the vast majority of daemons listening on TCP port 25 are, in fact, mail servers. However, you should not bet your security on this! People can and do run services on strange ports."[^vscan] It lists the actual reasons this happens on real networks: a port already in use, a service deliberately hidden on an obscure port, or a service moved to whatever port happens to get through a firewall — the example given is organizations that "simply run telnetd on the Secure Shell (SSH) port" after Telnet was blocked.[^vscan] Confirming what's actually running, not what the port number implies, is the entire point of this step.

## Banner grabbing

The simplest technique sends a request and reads what the service volunteers in reply. OWASP's testing guide, in its web-server fingerprinting section, defines it plainly: "A banner grab is performed by sending an HTTP request to the web server and examining its response header," noting the technique generalizes beyond HTTP and "can be accomplished using a variety of tools, including telnet for HTTP requests, or openssl for requests over SSL."[^wstg-info2] This is the same idea Nmap's version-detection system (below) automates at scale, and the same idea behind the maintainer's own [Mongo-Scanner](https://github.com/3ndG4me/Mongo-Scanner): `3ndG4me`'s tool connects to a target on MongoDB's default port using the service's own client library, calls the server-information method, and prints what the service reports back about itself — a banner grab performed through the protocol's own client rather than raw sockets.[^mongoscanner]

## Nmap's version detection

Nmap's version-detection system (`-sV`) goes further than a single banner: it runs a database of protocol-specific probes against each open port and matches the response. The chapter's own framing: after basic port scanning tells you a port is open, "that is not a lot of information. When doing vulnerability assessments (or even simple network inventories) of your companies or clients, you really want to know which mail and DNS servers and versions are running," because "having an accurate version number helps dramatically in determining which exploits a server is vulnerable to."[^vscan] Under the hood it works the same way OS fingerprinting does — sending a crafted probe and matching the response against a reference database — which Nmap's OS-detection documentation describes directly: "Nmap sends a series of TCP and UDP packets to the remote host and examines practically every bit in the responses," comparing the results against a database of "more than 2,600 known OS fingerprints."[^osdetect] Version detection uses the same match-against-a-known-database approach, just scoped to the service on one port rather than the whole TCP/IP stack.

Nmap's scripting engine (NSE) extends this further once a service is identified: "The Nmap Scripting Engine (NSE) is one of Nmap's most powerful and flexible features. It allows users to write (and share) simple scripts to automate a wide variety of networking tasks."[^nse] A version-detection match is commonly what selects which NSE scripts to run next — a positive HTTP match triggers HTTP-specific scripts, a positive MongoDB match triggers MongoDB-specific ones, and so on.

## Purpose-built enumerators vs. a general scanner

A general tool like Nmap's version detection covers breadth — hundreds of protocols from one database. A purpose-built tool like Mongo-Scanner trades that breadth for depth on one service: by speaking MongoDB's own wire protocol through its client library instead of pattern-matching a raw banner, it gets the full, structured server-information response a generic probe would only approximate. Both approaches answer the same question — *what is this, specifically?* — and a thorough service enumeration pass typically uses a general scanner to survey everything found, then a service-specific tool for anything that deserves closer verification.

## What this feeds

Service and version identification is what lets an engagement check a finding against a specific CVE rather than a guess — the same pairing OWASP's guide makes directly: "Accurately discovering the type of web server that an application runs on can enable security testers to determine if the application is vulnerable to attack. In particular, servers running older versions of software without up-to-date security patches can be susceptible to known version-specific exploits."[^wstg-info2] A confirmed, versioned service is also a precondition for triaging a public exploit against it, which belongs to the exploitation subdomain, not here. The CVE-2020-3452 scanner named in [attack surface mapping](attack_surface_mapping.md) and its [paired skill](../../../skills/offensive_security/recon/enumerate_services/SKILL.md) is this same identify-then-enumerate pattern applied to one specific, known-vulnerable web directory rather than a whole service.

## References

[^vscan]: Gordon "Fyodor" Lyon, *Nmap Network Scanning*, Chapter 7, Service and Application Version Detection, Nmap.org. https://nmap.org/book/vscan.html (accessed 2026-12-12).
[^wstg-info2]: OWASP WSTG Team, *WSTG-INFO-02: Fingerprint Web Server*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/02-Fingerprint_Web_Server/ (accessed 2026-12-12).
[^mongoscanner]: 3ndG4me, *Mongo-Scanner: Simple python script to banner grab a mongodb instance for enum*, GitHub README. https://github.com/3ndG4me/Mongo-Scanner (accessed 2026-12-12).
[^osdetect]: Gordon "Fyodor" Lyon, *Nmap Network Scanning*, OS Detection chapter, Nmap.org. https://nmap.org/book/man-os-detection.html (accessed 2026-12-12).
[^nse]: Gordon "Fyodor" Lyon, *Nmap Network Scanning*, Chapter 9, Nmap Scripting Engine, Nmap.org. https://nmap.org/book/nse.html (accessed 2026-12-12).
