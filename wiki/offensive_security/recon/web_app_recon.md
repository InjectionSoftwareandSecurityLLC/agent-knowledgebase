---
title: Web App Recon
summary: Mapping a web application before testing it — metafiles, virtual hosts and non-standard ports, page content leakage — from OWASP's Web Security Testing Guide, plus an example of enumerating files behind a known, authenticated-bypass vulnerability.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/enumerate_services/SKILL.md
  - ../../../skills/offensive_security/recon/map_attack_surface/SKILL.md
external: []
last_verified: 2026-12-12
---

# Web App Recon

> **In short:** A web server can host far more than the one site a URL points at. Before testing anything, map what's actually there — the applications behind one IP, what the server's own metafiles and page content give away, and whether a known, unpatched vulnerability exposes files a normal visitor would never see.

OWASP's Web Security Testing Guide places this entirely in its Information Gathering chapter, before any active testing of a finding — the point is to know the full target before probing it.

## Metafiles: robots.txt and sitemaps

Two files meant for search-engine crawlers are also a map of what a site considers worth hiding or indexing. `robots.txt`'s purpose, per OWASP's guide: "Their accepted behavior is specified by the Robots Exclusion Protocol of the robots.txt file in the web root directory."[^wstg-info3] A `Disallow:` entry is written to keep a path *out* of search results — which is exactly why testers read it: a path an owner didn't want indexed is a path worth looking at. A sitemap serves the opposite purpose but gives the same kind of map: "A sitemap is a file where a developer or organization can provide information about the pages, videos, and other files offered by the site or application, and the relationship between them." The guide adds that "Testers can use sitemap.xml files to learn more about the site or application to explore it more completely."[^wstg-info3]

## Enumerating applications on one webserver

A single IP address or server frequently hosts more than the application a client thinks of as "the website." OWASP's guide names the two places more applications hide:

- **Non-standard ports.** "While web applications usually live on port 80 (http) and 443 (https), there is nothing magic about these port numbers. In fact, web applications may be associated with arbitrary TCP ports."[^wstg-info4] This is why [network scanning](network_scanning.md) and [service enumeration](service_enumeration.md) check every open port for an HTTP(S) response, not just 80 and 443.
- **Virtual hosts.** "DNS allows a single IP address to be associated with one or more symbolic names. For example, the IP address 192.168.1.100 might be associated to DNS names www.example.com, helpdesk.example.com, webmail.example.com."[^wstg-info4] The same server can answer completely differently depending on which hostname the request asks for — so enumerating virtual hosts (from [DNS and domain recon](dns_and_domain_recon.md)'s subdomain lists, or from certificate transparency logs) against one IP routinely finds applications a port scan alone never would.

## Reviewing page content

Once an application is found, its own delivered content — not just its behavior — is a source in itself. OWASP's guide: "It is very common, and even recommended, for programmers to include detailed comments and metadata on their source code. However, comments and metadata included into the HTML code might reveal internal information that should not be available to potential attackers."[^wstg-info5] The guide extends this to modern front ends directly: "many programmers also hardcod[e] sensitive information in JavaScript" the same way they once did in HTML comments.[^wstg-info5] This review is passive once the content is already loaded — reading what the server already sent, not probing for more — but confirming it against a live site is still interacting with the target, so the normal scope rules apply.

## A worked example: enumerating files behind a known vulnerability

Sometimes the target itself names what to look for. CVE-2020-3452 is a path-traversal vulnerability in Cisco ASA/FTD's web interface that lets an unauthenticated request read any file under a fixed, known set of web-root paths. `3ndG4me`'s [CVE-2020-3452-Exploit](https://github.com/3ndG4me/CVE-2020-3452-Exploit) scanner automates exactly this kind of targeted file enumeration: its README describes it as "Just basic exploit abusing CVE-2020-3452 to enumerate the standard files accessible in the Web Directory of CISCO ASA/FTD applicances," working from "a file list constructed from sample output from CVE-2018-0296 in the Metasploit Framework."[^cve-3452] Rather than guessing paths, it requests each known filename through the vulnerable translation-table endpoint and saves whatever comes back into a local directory, so the result of the scan is a specific list of files a specific appliance actually exposed.[^cve-3452]

This is service enumeration's method applied one level deeper: where [service enumeration](service_enumeration.md) identifies *that* a vulnerable version is running, this kind of scanner enumerates exactly *what it exposes*, using a vulnerability instead of a protocol handshake to get the answer. That distinction matters for scope: running it is still reconnaissance in the sense that it only reads files, but it exploits a specific CVE to do so, so it only runs where the scope file and rules of engagement explicitly cover that kind of active probing against that appliance — see [work within scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md).

## What this feeds

The virtual hosts, non-standard-port applications, and exposed files this phase turns up are what [attack surface mapping](attack_surface_mapping.md) assembles into the web-facing part of the target picture, and what a leaked comment or hardcoded value, found per OWASP's guide above, can turn directly into a finding worth reporting on its own.

## References

[^wstg-info3]: OWASP WSTG Team, *WSTG-INFO-03: Review Webserver Metafiles for Information Leakage*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/03-Review_Webserver_Metafiles_for_Information_Leakage/ (accessed 2026-12-12).
[^wstg-info4]: OWASP WSTG Team, *WSTG-INFO-04: Enumerate Applications on Webserver*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/04-Enumerate_Applications_on_Webserver/ (accessed 2026-12-12).
[^wstg-info5]: OWASP WSTG Team, *WSTG-INFO-05: Review Webpage Content for Information Leakage*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/05-Review_Webpage_Content_for_Information_Leakage/ (accessed 2026-12-12).
[^cve-3452]: 3ndG4me, *CVE-2020-3452-Exploit: scanner abusing CVE-2020-3452 to enumerate standard files accessible in the Web Directory of Cisco ASA/FTD appliances*, GitHub README. https://github.com/3ndG4me/CVE-2020-3452-Exploit (accessed 2026-12-12).
