---
title: Digital Forensics Basics for a Compromised Server
summary: "How to collect and keep evidence from a suspected compromise without destroying it: the order of volatility, chain of custody, snapshots, a read-only Linux live-response routine for a VPS, and what changes for containers."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/triage_compromised_host/SKILL.md
external: []
last_verified: 2026-12-19
---

# Digital Forensics Basics for a Compromised Server

> **In short:** Evidence disappears as soon as you touch a system, so collect the most fragile data first, from outside the host where you can, copy it off immediately, record what you did, and take a provider snapshot before any clean-up. You are not trying to win a court case; you are trying to learn how they got in and what they took, and to keep the option of a case open.

When a server may be compromised, the instinct is to log in and look around. Every command you run, and every file you open, changes timestamps, memory and logs, and the attacker may be watching. This article gives the small-team version of professional practice: two public guides (RFC 3227 and NIST SP 800-86), then a concrete routine for a Linux VPS and a note on containers. It is a starting point, not a substitute for a forensic specialist when the stakes are high; see [the lifecycle article](incident_response_lifecycle.md) for when to call one.

## The two reference documents

**RFC 3227**, *Guidelines for Evidence Collection and Archiving* (February 2002), is an IETF best current practice written for system administrators.[^rfc] It says that if evidence collection is done correctly it is much more useful in apprehending the attacker and stands a much greater chance of being admissible in the event of a prosecution.[^rfc] It is short and still the clearest statement of the principles.

**NIST SP 800-86**, *Guide to Integrating Forensic Techniques into Incident Response* (August 2006), describes forensics "from an IT view, not a law enforcement view", and its abstract is explicit that the guide is not an all-inclusive step-by-step guide and should not be construed as legal advice.[^nist86page] Its process has four steps: data collection, examination, analysis and reporting.[^nist86] It is old, so its tooling examples are dated, but its process still holds. Where this article is more specific than either document (the Linux commands), it is the knowledgebase's own practice, not a quotation of them.

## Order of volatility

RFC 3227 tells the collector to proceed from the volatile to the less volatile, and gives an example order for a typical system.[^rfc]

| Rank | Data (RFC 3227's example order) | Where it is on a Linux VPS |
|---|---|---|
| 1 | Registers, cache | Not practically collectable; ignore |
| 2 | Routing table, ARP cache, process table, kernel statistics, memory | `ip route`, `ip neigh`, `ps`, `ss`, `/proc`, a memory image if you have a tool for it |
| 3 | Temporary file systems | `/tmp`, `/dev/shm`, `/run` |
| 4 | Disk | The root volume and data volumes |
| 5 | Remote logging and monitoring data relevant to the system | Your log aggregator, provider audit logs, CDN or firewall logs |
| 6 | Physical configuration, network topology | Provider console settings, firewall rules, VPN node list |
| 7 | Archival media | Backups |

The same document lists the traps: do not shut down until you have completed evidence collection, because much evidence may be lost and the attacker may have altered startup and shutdown scripts to destroy it; do not trust the programs on the system; do not run programs that modify the access time of all files, such as `tar`; and note that disconnecting the host from the network may trigger "deadman switches" that wipe evidence.[^rfc]

RFC 3227 also says to make a bit-level copy of the system's media, to do any forensic analysis on a copy of that copy because analysis almost certainly alters file access times, and to avoid doing forensics on the evidence copy itself.[^rfc] NIST makes the same point: if evidence may be needed for prosecution or disciplinary actions, the analyst should get a bit stream image of the original media, label the original media, and store it securely as evidence.[^nist86]

## Snapshot first, then look

On a cloud or VPS host, the provider can image the disk from outside the machine without running anything on it. Take that snapshot before you log in. A snapshot of a running VM is *crash-consistent* (it looks like the machine lost power), which is good enough for most investigations but does not contain memory. This ordering is the knowledgebase's practical reading of RFC 3227 (*interpretation*): the snapshot does not run code on the host, so it does not disturb the volatile data that RFC 3227 ranks above disk, and you can start it while you begin the live capture.

AWS's own guidance for an account with unauthorized activity makes the same point for EC2: if you must keep resources available for investigation, it is a best practice to back them up, and its example is to create an Amazon EBS snapshot before you terminate the instance.[^aws] Other providers have an equivalent feature under another name (snapshot, image, backup); use whichever copies the whole volume. Then restrict the machine's network access with the provider's firewall instead of powering it off, so that memory and running processes survive while you collect.

## Chain of custody and notes

RFC 3227 lists what chain of custody must document: where, when and by whom the evidence was discovered and collected; where, when and by whom it was handled or examined; who had custody and during what period, and how it was stored; and, when custody changed, when and how the transfer occurred.[^rfc] Its collection steps add: document each step, record the extent of the system's clock drift, and note who was there and what they observed.[^rfc] It also recommends, where feasible, generating checksums and cryptographically signing the collected evidence, without altering the evidence.[^rfc]

For a small team that becomes a plain text log and a hash of every file you collect. NIST SP 800-61 Rev. 3 adds a sense of proportion: formal evidence handling with chain of custody might not be performed for every incident, because most malware incidents will not result in prosecution, yet collected incident data is still considered evidence.[^nist61] Do the cheap version every time.

The helper below creates a hash manifest and a custody line for every file in an evidence folder. It reads only the files you give it, so it is safe to run anywhere.

<!-- check: run -->
```bash
set -eu
EVID=$(mktemp -d)
echo "sample evidence" > "$EVID/ps.txt"
# One manifest line per file: hash, size, UTC time, who collected it.
for f in "$EVID"/*; do
  h=$(shasum -a 256 "$f" | cut -d' ' -f1)
  s=$(wc -c < "$f" | tr -d ' ')
  printf '%s\t%s\t%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(basename "$f")" "$h" "$s" "collected-by:$(id -un)" >> "$EVID/custody.tsv"
done
test "$(wc -l < "$EVID/custody.tsv" | tr -d ' ')" = 1
echo "manifest ok"
rm -rf "$EVID"
```

## Live response on a Linux VPS

Do this only after the snapshot, and only from a trusted machine. The aim is a read-only capture streamed off the host so that nothing is written to the compromised disk.

Three habits:

1. **Run from outside.** Pipe a script to the host over SSH and write the output on your own machine. The attacker's files never reach your workstation as executable code, and you write nothing to the host's disk. Logging in still changes the host's authentication logs and process list; note the time of your own login in the log.
2. **Expect lies.** RFC 3227 says not to trust the programs on the system, that tools should be statically linked and run from protected read-only media, and that because modern rootkits may be installed through loadable kernel modules, your tools may not give you the full picture.[^rfc] A shell script that calls `ps` on the host uses the host's `ps`. Treat its output as a lead. The disk snapshot, analysed on a clean machine, is the authoritative copy.
3. **Copy, hash, then think.** Hash the capture as soon as it lands on your machine and record it in the custody log. Analyse a copy.

<!-- check: skip: needs a compromised host -->
```bash
#!/usr/bin/env bash
# collect.sh: read-only Linux live response. Run as root over SSH, e.g.
#   ssh root@HOST 'bash -s' < collect.sh > evidence/HOST-$(date -u +%Y%m%dT%H%M%SZ).txt
# It writes only to stdout. Order follows RFC 3227: volatile first.
set +e
sec() { printf '\n===== %s | %s =====\n' "$(date -u +%FT%TZ)" "$*"; }

sec "identity and clock";      date -u; uptime; hostname; id; uname -a
sec "network connections";     ss -tunap; ss -lntup
sec "routes, neighbours";      ip -br addr; ip route; ip neigh
sec "processes (tree, start times)"; ps -eo pid,ppid,user,lstart,etime,args --forest
sec "deleted-but-running binaries"; ls -l /proc/[0-9]*/exe 2>/dev/null | grep -i '(deleted)'
sec "open files over network"; lsof -nP -i 2>/dev/null
sec "kernel modules";          lsmod
sec "logged in now";           who -a; w
sec "recent logins";           last -Faiw | head -60
sec "failed logins";           lastb -Faiw 2>/dev/null | head -60
sec "tmp areas";               ls -laR /tmp /dev/shm /var/tmp 2>/dev/null | head -400
sec "users with uid 0";        awk -F: '$3==0 {print}' /etc/passwd
sec "all accounts";            getent passwd
sec "sudoers";                 cat /etc/sudoers /etc/sudoers.d/* 2>/dev/null
sec "ssh authorized_keys";     find / -xdev -name 'authorized_keys*' -exec ls -l {} \; -exec cat {} \; 2>/dev/null
sec "cron (system)";           ls -la /etc/cron* /var/spool/cron* 2>/dev/null; cat /etc/crontab 2>/dev/null
sec "cron (users)";            for u in $(cut -d: -f1 /etc/passwd); do crontab -l -u "$u" 2>/dev/null | sed "s/^/$u: /"; done
sec "systemd services";        systemctl list-units --type=service --all --no-pager
sec "systemd timers";          systemctl list-timers --all --no-pager
sec "systemd unit files changed in 14 days"; find /etc/systemd /usr/lib/systemd /lib/systemd -type f -mtime -14 -exec ls -l --time-style=full-iso {} \; 2>/dev/null
sec "shell profiles and rc";   ls -la /etc/profile.d /etc/rc.local /root/.bashrc /root/.profile 2>/dev/null
sec "ld.so.preload";           cat /etc/ld.so.preload 2>/dev/null
sec "packages: modified files (Debian)"; command -v debsums >/dev/null && debsums -c 2>/dev/null
sec "packages: modified files (RPM)";    command -v rpm >/dev/null && rpm -Va 2>/dev/null
sec "recently changed in system dirs";   find /bin /sbin /usr/bin /usr/sbin /usr/local /etc -xdev -type f -mtime -14 -exec ls -l --time-style=full-iso {} \; 2>/dev/null | head -500
sec "auth log";                journalctl --no-pager -S '14 days ago' -u ssh -u sshd 2>/dev/null | tail -2000
sec "docker";                  command -v docker >/dev/null && { docker ps -a --no-trunc; docker images --digests; docker network ls; }
sec "done";                    date -u
```

What each block is for:

| Question | Block |
|---|---|
| Who is connected, and to where? | network connections, logged in now, recent logins |
| What is running that should not be? | processes, deleted-but-running binaries, kernel modules |
| How would they come back? | authorized_keys, cron, systemd services and timers, `ld.so.preload`, shell profiles, sudoers |
| What changed? | package verification, recently changed files, new accounts |
| Which containers? | `docker ps -a` and the per-container steps below |

Run it only against a machine you are authorised to examine.

### Reading the results

A few findings that usually mean trouble: a process whose binary is shown as deleted; a listener on an unexpected port; an `authorized_keys` entry you cannot attribute to a person; a cron entry or systemd unit created near the time of the first suspicious login; a `uid 0` account that is not `root`; a modified package file under `/usr/bin`; a library listed in `/etc/ld.so.preload`. Each is a lead to confirm on the disk image, not a verdict from the live host.

## Containers

A container shares the host kernel, so a container compromise may also be a host compromise; examine the host first. For a container you want to keep:

<!-- check: skip: needs a compromised host -->
```bash
C=suspect_container
docker inspect "$C" > "$C.inspect.json"          # image, mounts, env, network
docker logs --timestamps "$C" > "$C.logs.txt" 2>&1
docker diff "$C" > "$C.diff.txt"                 # files added (A), changed (C), deleted (D) vs the image
docker export "$C" > "$C.fs.tar"                 # the container filesystem
shasum -a 256 "$C".* > "$C.sha256"
```

Do this before `docker stop` and `docker rm`. Then isolate by disconnecting the container from its networks or stopping it, rebuild from a clean image, and rotate every secret that was in its environment or mounted into it. Remember that anything in the environment, a mounted volume or the Docker socket may have been exposed. (The Docker commands above are standard CLI usage but their documentation could not be fetched while this article was written, so check `docker <command> --help` on your version.)

## Privacy and legal care

RFC 3227 reminds collectors to respect the privacy rules of their company and legal jurisdiction, not to collect from areas they would not normally access, such as personal file stores, unless there is a real incident, and to make sure collected data is not made available to anyone who would not normally have access to it.[^rfc] A customer database on a compromised server is exactly such data. NIST SP 800-86 advises applying its practices only after consulting management and legal counsel about applicable laws.[^nist86page] Treat your evidence folder as sensitive data in its own right: encrypted, access-controlled, and deleted when your retention period ends.

## Further reading

- [The lifecycle article](incident_response_lifecycle.md): where evidence collection sits in the response.
- [Breach Notification](breach_notification.md): the legal clock that starts when you become aware.
- RFC 3227 in full: it is nine pages.

## References

[^rfc]: D. Brezinski and T. Killalea, *Guidelines for Evidence Collection and Archiving*, RFC 3227, February 2002. https://www.rfc-editor.org/rfc/rfc3227 (accessed 2026-12-19).
[^nist86page]: NIST CSRC, *SP 800-86, Guide to Integrating Forensic Techniques into Incident Response*, publication record (August 2006). https://csrc.nist.gov/pubs/sp/800/86/final (accessed 2026-12-19).
[^nist86]: K. Kent, S. Chevalier, T. Grance and H. Dang, *Guide to Integrating Forensic Techniques into Incident Response*, NIST SP 800-86, August 2006. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-86.pdf (accessed 2026-12-19).
[^nist61]: Nelson, Rekhi, Souppaya, Scarfone, *Incident Response Recommendations and Considerations for Cybersecurity Risk Management: A CSF 2.0 Community Profile*, NIST SP 800-61 Rev. 3, April 2025, RS.AN-07. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf (accessed 2026-12-19).
[^aws]: AWS re:Post, *What can I do if I notice unauthorized activity in my AWS account?* https://repost.aws/knowledge-center/potential-account-compromise (accessed 2026-12-19).
