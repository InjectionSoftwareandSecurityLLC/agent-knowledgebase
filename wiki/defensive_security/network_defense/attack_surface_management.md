---
title: Attack Surface Management
summary: "How to find what you expose to the internet before someone else does: an asset inventory, an external port scan of your own addresses, what Shodan and certificate transparency logs already show, cloud security groups, dangling DNS, and the Docker-publishes-past-the-firewall trap."
sensitivity: public
skills:
  - ../../../skills/defensive_security/network_defense/audit_exposure/SKILL.md
  - ../../../skills/defensive_security/network_defense/segment_network/SKILL.md
external:
  - path: ../../offensive_security/recon/attack_surface_mapping.md
    by: author
    summary: >
      The attacker's view of the same job: how an assessor enumerates a target's
      exposed assets. Useful to read once to know what an outsider can see.
last_verified: 2026-12-19
---

# Attack Surface Management

> **In short:** You cannot defend what you have not listed. Keep an inventory of your hosts, addresses, domains and cloud accounts, scan your own public IPs from outside on a schedule, compare the result with what you meant to expose, and check what internet-wide scanners and certificate logs already say about you. Containers that publish ports bypass `ufw`, so check from outside, never trust the host firewall rules alone.

Most breaches of small systems start at something the owner forgot: a test database on a public port, a staging subdomain, an admin panel left on after a demo. Attack surface management (ASM) is the routine of finding those before an attacker does. This page covers your own assets only. Scanning anyone else's systems is outside it; the attacker's view lives in the [security recon articles](../../offensive_security/recon/attack_surface_mapping.md).

## What the attack surface is

OWASP defines it as the places where an attacker could get into a system and where they could get data out: "the sum of all paths for data/commands into and out of the application", plus the code that protects those paths and the valuable data involved.[^owasp-asa] For infrastructure that translates into things you can list: open ports, domains and subdomains, public cloud resources, admin panels, and exposed backups. OWASP also notes that old backup copies, unused features and extra deployed versions all enlarge the surface, and that backups are an important but often ignored part of it.[^owasp-asa]

## Step 1: an inventory

CIS Control 1 states the aim as actively managing all assets, including servers, network devices and cloud environments, "to accurately know the totality of assets that need to be monitored and protected", which also supports finding unauthorized and unmanaged assets.[^cis1] For one person or a small team a spreadsheet or a YAML file in the repository is enough, as long as it has these columns:

| Column | Why |
|---|---|
| Asset (host, IP, domain, bucket) | The thing itself |
| Owner and purpose | Who deletes it when the project ends |
| Expected public ports | The allow list the scan is compared against |
| Where the firewall is | Host firewall, cloud security group, router |
| Last reviewed | Stale rows are the forgotten assets |

Include the places people forget: the home router's forwarded ports, the second cloud account, a free-tier VPS from last year, and every DNS zone you control.

## Step 2: scan your own addresses from outside

A scan from inside the network shows what the host *believes* it exposes. The question that matters is what the internet can reach, so run the scan from a machine outside your network, such as a cheap VPS you control.

**Only scan what you own.** The Nmap documentation advises always securing written authorization from the target network's representatives, and notes that port scanning without authorization is sometimes against the provider's acceptable use policy.[^nmap-legal] Scanning your own addresses is routine, but check your cloud or hosting provider's rules on scanning your own instances first.

Nmap's defaults leave gaps. It scans "the most common 1,000 ports for each protocol" unless told otherwise, and `-p-` scans ports 1 through 65535.[^nmap-ports] UDP needs its own scan type (`-sU`), and an unanswered UDP port is reported as `open|filtered` because it could be open or blocked by a packet filter.[^nmap-tech] A TCP SYN scan (`-sS`) distinguishes open, closed and filtered states; `filtered` means no reply or an ICMP error.[^nmap-tech]

<!-- check: skip: needs nmap and an address you own -->
```bash
# Run from a host outside your network, against addresses YOU own.
nmap -sS -p- --open -oX tcp.xml 203.0.113.10
nmap -sU --top-ports 50 --open -oX udp.xml 203.0.113.10
```

The `-oX` option writes XML, which the Nmap manual calls "far more powerful" than the deprecated grepable format and parseable by "dozens of excellent parsers".[^nmap-out] The script below compares an Nmap XML result with an allow list and reports anything unexpected. The embedded sample stands in for a real `tcp.xml`.

<!-- check: run -->
```python
import xml.etree.ElementTree as ET

ALLOWED = {"203.0.113.10": {22, 80, 443}}

SAMPLE = """<nmaprun>
  <host><address addr="203.0.113.10" addrtype="ipv4"/>
    <ports>
      <port protocol="tcp" portid="22"><state state="open"/></port>
      <port protocol="tcp" portid="443"><state state="open"/></port>
      <port protocol="tcp" portid="5432"><state state="open"/></port>
    </ports>
  </host>
</nmaprun>"""

def unexpected(xml_text, allowed):
    found = []
    for host in ET.fromstring(xml_text).iter("host"):
        addr = host.find("address").get("addr")
        for port in host.iter("port"):
            if port.find("state").get("state") != "open":
                continue
            number = int(port.get("portid"))
            if number not in allowed.get(addr, set()):
                found.append((addr, port.get("protocol"), number))
    return found

for addr, proto, number in unexpected(SAMPLE, ALLOWED):
    print(f"UNEXPECTED {addr} {proto}/{number}")
```

<!-- check: output -->
```
UNEXPECTED 203.0.113.10 tcp/5432
```

To see the same thing from the host's side, list listening sockets with `ss`: `-l` shows listening sockets (omitted by default), `-t` and `-u` select TCP and UDP, `-n` skips name resolution and `-p` shows the owning processes.[^ss] Anything bound to `0.0.0.0` or `[::]` is a candidate for exposure; anything on `127.0.0.1` is not reachable from outside the host.

<!-- check: skip: needs a Linux host -->
```bash
sudo ss -ltunp
```

## Step 3: see what the internet already sees

Search engines for devices keep their own record of your addresses. Shodan describes itself as a search engine that "gathers information about all devices directly connected to the Internet", mostly from service banners, the metadata a service announces to a client.[^shodan] Its Monitor product is described as a way to "keep track of the devices that you have exposed to the Internet" and to be notified "when something unexpected shows up".[^shodan-monitor] Censys is a comparable internet-scanning service with its own documentation.[^censys] Look up each of your public IPs in both. A hit you did not expect is a finding; a banner that names a software version is a reason to patch or hide it.

## Step 4: forgotten subdomains and certificates

Every publicly trusted TLS certificate is meant to be logged. Certificate Transparency (RFC 9162) describes publicly logging the existence of TLS server certificates, as append-only logs that let interested parties, "particularly those named in certificates", detect misissuance.[^rfc9162] The same logs reveal every hostname you ever got a certificate for. Searching your domain on a CT search site such as crt.sh (an identity search over domain names, organization names and certificate fingerprints[^crtsh]) lists staging, test and abandoned names, each of which should be in the inventory, taken down, or deliberately kept.

Pair that with a DNS audit. A DNS record that points to a resource you deleted is a dangling entry, and Microsoft's documentation describes the resulting subdomain takeover: if the CNAME is not removed when the resource is deprovisioned, another party can claim the target and receive traffic meant for your domain.[^azure-takeover] The pattern is not specific to Azure; any CNAME to a third-party service you stopped using is a candidate. Record types and TTL behaviour are covered in [dns](../../engineering/infrastructure/dns.md).

## Step 5: cloud security groups

List every inbound rule that is open to the world. In AWS a security group starts with no inbound rules, so a `0.0.0.0/0` source was added by someone.[^aws-rules] The CLI can filter by the permission's CIDR and port.[^aws-cli]

<!-- check: skip: needs the AWS CLI and credentials -->
```bash
aws ec2 describe-security-groups \
  --filters Name=ip-permission.cidr,Values='0.0.0.0/0' \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output text
```

Everything that comes back needs a reason: 80 and 443 on a load balancer is normal; 22, 5432 or 11434 is not. Repeat per region and per account. Account-level checks (public buckets, unused regions) are in [cloud_account_baseline](../hardening/cloud_account_baseline.md).

## The Docker and ufw trap

On Ubuntu, `ufw` is the usual firewall front end, and a rule like `ufw deny 5432` looks like protection. Docker's own documentation says the two are incompatible: when you publish a container port, "traffic to and from that container gets diverted before it goes through the ufw firewall settings", because Docker routes it in the `nat` table before the `INPUT` and `OUTPUT` chains that ufw uses, "effectively ignoring your firewall configuration."[^docker-fw]

The default publish address makes it worse. Without an address, Docker publishes to all host addresses (`0.0.0.0` and `[::]`), "potentially making them available to the outside world", and including `127.0.0.1` in the flag makes the port reachable only from the Docker host.[^docker-ports] Docker also states that by default "all external source IPs are allowed to connect to ports that have been published to the Docker host's addresses."[^docker-ipt]

Your options, in order of preference:

1. **Do not publish what only another container needs.** Put the app and database on one Docker network and publish only the reverse proxy's 80 and 443.
2. **Publish to loopback** when the host itself (a proxy, a tunnel, an SSH forward) is the only client:

```yaml
services:
  db:
    image: postgres:17
    ports:
      - "127.0.0.1:5432:5432"
```

3. **Filter in the `DOCKER-USER` chain**, which Docker provides for user rules processed before its own. For example, Docker's documentation shows dropping everything not from one address with `iptables -I DOCKER-USER -i ext_if ! -s 192.0.2.2 -j DROP`.[^docker-ipt]

Whichever you choose, verify with the external scan in Step 2. A port that `docker ps` shows as `0.0.0.0:5432->5432/tcp` is exposed, whatever `ufw status` says.

## Making it routine

An audit that runs once is a snapshot. For a small team, a weekly scheduled job is enough: run the external scan, diff against the allow list, and send any difference to wherever you read alerts. Re-run it after every infrastructure change and whenever you add a service. Feed new findings into [security_logging_and_monitoring](../detection_and_monitoring/security_logging_and_monitoring.md) and fix exposed services using the layout in [network_segmentation](network_segmentation.md).

OWASP's guidance gives the right question for changes between scans: what has changed, and what holes could you have opened?[^owasp-asa]

## Common traps

- **Scanning only the default 1,000 TCP ports.** A database on 15432 or a model server on 11434 is easily outside the top ports; scan all 65,535.
- **Scanning from inside.** A scan from the same LAN or host sees the world as the firewall's trusted side does.
- **IPv6 forgotten.** A rule that blocks IPv4 may leave the `[::]` listener open; include IPv6 addresses in the inventory and the scan.
- **Trusting `ufw status`** on a host that runs Docker.
- **Fixing the finding, not the cause.** If a port was open because a compose file publishes it, close it there, or the next deploy reopens it.
- **Treating a clean scan as proof.** It shows reachable ports today, not weak authentication on the ones you intentionally expose.

## Further reading

- OWASP Attack Surface Analysis Cheat Sheet for the application-level version of the same idea.
- The Nmap reference guide chapters on port scanning techniques and output formats.
- [network_segmentation](network_segmentation.md) for what to do with each finding.

## References

[^owasp-asa]: OWASP Cheat Sheet Series Team, *Attack Surface Analysis Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Attack_Surface_Analysis_Cheat_Sheet.html (accessed 2026-12-19).
[^cis1]: Center for Internet Security, *CIS Critical Security Control 1: Inventory and Control of Enterprise Assets*, Overview. https://www.cisecurity.org/controls/inventory-and-control-of-enterprise-assets (accessed 2026-12-19).
[^nmap-legal]: Nmap Project, *Nmap Network Scanning*, "Legal Issues", Nmap.org. https://nmap.org/book/legal-issues.html (accessed 2026-12-19).
[^nmap-ports]: Nmap Project, *Nmap Network Scanning*, "Port Specification and Scan Order", Nmap.org. https://nmap.org/book/man-port-specification.html (accessed 2026-12-19).
[^nmap-tech]: Nmap Project, *Nmap Network Scanning*, "Port Scanning Techniques", Nmap.org. https://nmap.org/book/man-port-scanning-techniques.html (accessed 2026-12-19).
[^nmap-out]: Nmap Project, *Nmap Network Scanning*, "Output", Nmap.org. https://nmap.org/book/man-output.html (accessed 2026-12-19).
[^ss]: *ss(8)*, Linux manual page, man7.org. https://man7.org/linux/man-pages/man8/ss.8.html (accessed 2026-12-19).
[^shodan]: Shodan, *What is Shodan?*, Shodan Help Center. https://help.shodan.io/the-basics/what-is-shodan (accessed 2026-12-19).
[^shodan-monitor]: Shodan, *Shodan Monitor*. https://monitor.shodan.io/ (accessed 2026-12-19).
[^censys]: Censys, *Internet Scanning*, Censys documentation. https://docs.censys.com/docs (accessed 2026-12-19).
[^rfc9162]: B. Laurie, E. Messeri and R. Stradling, *Certificate Transparency Version 2.0*, RFC 9162, IETF, December 2021. https://www.rfc-editor.org/rfc/rfc9162.html (accessed 2026-12-19).
[^crtsh]: Sectigo, *crt.sh Certificate Search*. https://crt.sh/ (accessed 2026-12-19).
[^azure-takeover]: Microsoft, *Prevent dangling DNS entries and avoid subdomain takeover*, Microsoft Learn. https://learn.microsoft.com/en-us/azure/security/fundamentals/subdomain-takeover (accessed 2026-12-19).
[^aws-rules]: Amazon Web Services, *Security group rules*, Amazon EC2 User Guide. https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules.html (accessed 2026-12-19).
[^aws-cli]: Amazon Web Services, *describe-security-groups*, AWS CLI Command Reference. https://docs.aws.amazon.com/cli/latest/reference/ec2/describe-security-groups.html (accessed 2026-12-19).
[^docker-fw]: Docker Inc., *Packet filtering and firewalls*, Docker documentation (source file in the docker/docs repository, because docs.docker.com failed to load from the authoring machine). https://raw.githubusercontent.com/docker/docs/main/content/manuals/engine/network/packet-filtering-firewalls.md (accessed 2026-12-19).
[^docker-ports]: Docker Inc., *Port publishing and mapping*, Docker documentation (source file in the docker/docs repository). https://raw.githubusercontent.com/docker/docs/main/content/manuals/engine/network/port-publishing.md (accessed 2026-12-19).
[^docker-ipt]: Docker Inc., *Docker with iptables*, Docker documentation (source file in the docker/docs repository). https://github.com/docker/docs/raw/main/content/manuals/engine/network/firewall-iptables.md (accessed 2026-12-19).
