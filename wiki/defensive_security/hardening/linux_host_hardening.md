---
title: Linux Host Hardening
summary: "A small-team baseline for a Linux server or home box: automatic security updates, SSH with keys only and no root login, only the services you need, a default-deny firewall, and persistent logs, with CIS Benchmarks and NIST SP 800-123 as the references."
sensitivity: public
skills:
  - ../../../skills/defensive_security/hardening/harden_linux_host/SKILL.md
external: []
last_verified: 2026-12-19
---

# Linux Host Hardening

> **In short:** Hardening means removing what you do not need and locking what is left. For a VPS or home server that is five jobs: patch automatically, allow SSH by key only with no root login, run only the services you chose, deny inbound traffic by default, and keep logs that survive a reboot. The reference documents are NIST SP 800-123 and the CIS Benchmark for your distribution.

A fresh Linux image is configured for convenience, not for exposure to the internet. NIST's server security guide says as much: default configurations are typically set by manufacturers "to emphasize features, functions, and ease of use, at the expense of security", so each administrator must configure new servers to reflect their own requirements.[^nist-123] The goal it states is to "give attackers as few opportunities as possible to breach a system."[^nist-123] This page is the baseline for one such host; the general setup (users, services, mounts) is in [linux_users_permissions_and_filesystems](../../engineering/infrastructure/linux_users_permissions_and_filesystems.md) and [linux_services_and_systemd](../../engineering/infrastructure/linux_services_and_systemd.md), and the procedure to configure hosts repeatably is in [configuration_management](../../engineering/infrastructure/configuration_management.md).

## The references

**NIST SP 800-123, *Guide to General Server Security*** (July 2008) lists the steps for securing an operating system: patch and upgrade it, remove or disable unnecessary services, applications and network protocols, configure user authentication, configure resource controls, install additional security controls if needed, and test.[^nist-123] It is old but the sequence has not changed.

**CIS Benchmarks** are described by the Center for Internet Security as "prescriptive configuration recommendations for more than 25+ vendor product families", the consensus-based work of cybersecurity experts worldwide.[^cis-bench] The CIS page lists benchmarks per product, including Debian Linux 12 and 13 and Ubuntu Linux 22.04, 24.04 and 26.04 LTS. Use the benchmark as a checklist to read through once, apply what suits the host, and write down what you skip and why. CIS also lists an assessor tool, CIS-CAT Pro, to assess system conformance to the Benchmarks.[^cis-bench] A full benchmark is written for large fleets; for a single VPS the five jobs below cover the ground that matters most.

## 1. Patch automatically

NIST says known vulnerabilities in an OS should be corrected "before using it to host a server or otherwise exposing it to untrusted users", and recommends a documented patching process.[^nist-123] On Ubuntu this is mostly done for you: "Ubuntu will apply security updates automatically, without user interaction", through the `unattended-upgrades` package, which is installed by default and runs once per day.[^ubuntu-auto]

Three details from Ubuntu's documentation matter:

- **Only the configured origins are updated.** Adding a package repository does not make unattended-upgrades consider it; the allowed origins are listed in `/etc/apt/apt.conf.d/50unattended-upgrades`.[^ubuntu-auto] Third-party repositories need to be added deliberately.
- **Reboots are off by default.** `Unattended-Upgrade::Automatic-Reboot` defaults to `false`, so a kernel update does not take effect until you reboot.[^ubuntu-auto] Either schedule reboots (the `Automatic-Reboot-Time` option takes an `hh:mm` time) or reboot on your own cadence; a patched but unrebooted host is still vulnerable.
- **Logs are in `/var/log/unattended-upgrades`**, and mail reports can be turned on.[^ubuntu-auto]

Container images and application dependencies are not covered by OS updates; see [container_hardening](container_hardening.md) and the [supply chain article](../../engineering/secure_coding/software_supply_chain.md).

## 2. SSH: keys only, no root, few users

SSH is the one service almost every host exposes, so it gets the most attention. The relevant `sshd_config` keywords and their documented defaults:[^sshd-config]

| Keyword | Default | Set it to |
|---|---|---|
| `PermitRootLogin` | `prohibit-password` | `no` |
| `PasswordAuthentication` | `yes` | `no` |
| `KbdInteractiveAuthentication` | `yes` | `no` |
| `PermitEmptyPasswords` | `no` | leave |
| `MaxAuthTries` | `6` | `3` |
| `AllowUsers` | all users allowed | list the one or two admin accounts |

The page documents `PermitRootLogin` as accepting `yes`, `prohibit-password`, `forced-commands-only` or `no`; the default, `prohibit-password`, still allows root with a key, so set `no` and log in as a normal user with `sudo`.[^sshd-config] `AllowUsers` means "login is allowed only for user names that match one of the patterns."[^sshd-config] Generate keys with `ssh-keygen`, which supports Ed25519 keys (default file `~/.ssh/id_ed25519`).[^ssh-keygen]

One rule trips people up: "for each keyword, the first obtained value will be used."[^sshd-config] The `Include` keyword pulls in files in lexical order, so a vendor or cloud-image drop-in that sorts before yours can win.[^sshd-config] Name your file so it sorts first and confirm the *effective* configuration, not just your file. `sshd -t` checks that the configuration is valid, and `sshd -T` checks it and prints the effective configuration.[^sshd-man]

<!-- check: skip: needs an SSH server -->
```bash
sudo tee /etc/ssh/sshd_config.d/00-hardening.conf >/dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
MaxAuthTries 3
AllowUsers deploy
EOF
sudo sshd -t && sudo sshd -T | grep -Ei '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|allowusers) '
```

Check the effective values mechanically, so a later image change cannot silently re-enable passwords. This script reads `sshd -T` output (a sample is embedded) and reports any mismatch; with `--strict` it exits non-zero, which suits a cron job or CI step.

<!-- check: run -->
```python
import sys

EXPECTED = {
    "permitrootlogin": "no",
    "passwordauthentication": "no",
    "kbdinteractiveauthentication": "no",
}

SAMPLE = """port 22
permitrootlogin no
passwordauthentication no
kbdinteractiveauthentication yes
maxauthtries 3
"""

def check(sshd_t_output):
    seen = dict(line.split(" ", 1) for line in sshd_t_output.splitlines() if " " in line)
    return [k for k, want in EXPECTED.items() if seen.get(k, "").strip() != want]

bad = check(SAMPLE)
for key in bad:
    print("WRONG:", key)
print("ok" if not bad else f"{len(bad)} setting(s) wrong")
sys.exit(1 if bad and "--strict" in sys.argv else 0)
```

<!-- check: output -->
```
WRONG: kbdinteractiveauthentication
1 setting(s) wrong
```

Before closing the old way in, keep your current session open, test a new login from a second terminal, and apply changes with a reload so a typo cannot lock you out.

Better still, take SSH off the public internet: bind it to the mesh VPN address or allow it only from the VPN interface ([network_segmentation](../network_defense/network_segmentation.md)).

## 3. Run only what you need

NIST lists removing or disabling unnecessary services, applications and network protocols as a core step.[^nist-123] List what is listening with `ss -ltunp`, and what is enabled with `systemctl list-unit-files --state=enabled`; every line should have a reason. Remove packages you do not use rather than merely stopping them. For the services you keep, run them as unprivileged users with systemd's sandboxing options, as in [linux_services_and_systemd](../../engineering/infrastructure/linux_services_and_systemd.md).

## 4. A default-deny firewall

On Ubuntu, `ufw` is the default firewall tool, and "ufw by default is initially disabled."[^ubuntu-fw] It can set the default policy per direction (`default allow|deny|reject` for `incoming`, `outgoing` or `routed`), and a rule can be restricted to an interface.[^ufw-man] NIST's firewall guidance explains why to start from deny.[^nist-41]

<!-- check: skip: needs root on a Linux host with ufw -->
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow in on tailscale0 to any port 22 proto tcp
sudo ufw allow 80,443/tcp
sudo ufw enable
sudo ufw status verbose
```

Add the SSH rule before `ufw enable`, or you lock yourself out. If the host runs Docker, `ufw` does not govern published container ports; read [the Docker and ufw trap](../network_defense/attack_surface_management.md#the-docker-and-ufw-trap).

## 5. Logs that survive a reboot

If you cannot see what happened, you cannot investigate. `journald` keeps its logs in memory only unless persistent storage is on: with `Storage=persistent` they go to `/var/log/journal`, and with `auto` they go there only if that directory exists.[^journald] Create the directory or set `Storage=persistent` on any host you may need to investigate. For file and command auditing, `auditd` is the userspace component of the Linux Auditing System, and `auditctl` can place a watch on a file path.[^auditd][^auditctl] Which events to collect, where to ship them and which alerts to write are covered in [security_logging_and_monitoring](../detection_and_monitoring/security_logging_and_monitoring.md); a host whose logs live only on the host loses them to the attacker who compromises it.

## 6. Accounts and the rest

NIST's list includes configuring operating-system user authentication and resource controls.[^nist-123] In practice: one named account per admin, `sudo` instead of root logins, no shared passwords, service accounts without shells, and disk and memory limits for services that take untrusted input. The mechanics are in [linux_users_permissions_and_filesystems](../../engineering/infrastructure/linux_users_permissions_and_filesystems.md).

## Keeping it hardened

A one-time hardening drifts. Put the baseline into the host's provisioning (cloud-init, Ansible or a script in the repository) so a rebuilt host starts hardened, run the effective-configuration check from time to time, and re-run the external scan in [attack_surface_management](../network_defense/attack_surface_management.md) after changes. Treat anything the CIS Benchmark recommends and you skip as a recorded decision, not an oversight.

## Common traps

- **Editing the wrong file.** With first-value-wins and `Include`, your setting may be ignored. Check `sshd -T`.
- **Disabling passwords before a key works.** Test the key login from a second session first.
- **Enabling the firewall before allowing SSH.**
- **Updates without reboots.** Kernel and `libc` fixes need a restart to take effect.
- **Open model and database ports.** A service bound to `0.0.0.0` is exposed no matter how good the SSH config is; see [network_segmentation](../network_defense/network_segmentation.md).
- **Logs only on the host.** Ship them off-box.

## Further reading

- NIST SP 800-123 sections 4 and 5 for the full list of OS and server-software steps.
- The CIS Benchmark for your distribution, to read for ideas rather than to apply wholesale.
- Ubuntu Server's *Automatic updates* page for every `unattended-upgrades` option.

## References

[^nist-123]: K. Scarfone, W. Jansen and M. Tracy, *Guide to General Server Security*, NIST SP 800-123, July 2008. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-123.pdf (accessed 2026-12-19).
[^cis-bench]: Center for Internet Security, *CIS Benchmarks*. https://www.cisecurity.org/cis-benchmarks (accessed 2026-12-19).
[^ubuntu-auto]: Canonical, *Automatic updates*, Ubuntu Server documentation. https://documentation.ubuntu.com/server/how-to/software/automatic-updates/ (accessed 2026-12-19).
[^sshd-config]: *sshd_config(5)*, OpenBSD manual pages. https://man.openbsd.org/sshd_config (accessed 2026-12-19).
[^sshd-man]: *sshd(8)*, Linux manual page, man7.org. https://man7.org/linux/man-pages/man8/sshd.8.html (accessed 2026-12-19).
[^ssh-keygen]: *ssh-keygen(1)*, OpenBSD manual pages. https://man.openbsd.org/ssh-keygen (accessed 2026-12-19).
[^ubuntu-fw]: Canonical, *Firewall*, Ubuntu Server documentation. https://documentation.ubuntu.com/server/how-to/security/firewalls/ (accessed 2026-12-19).
[^ufw-man]: *ufw(8)*, Ubuntu manpage (Noble). https://manpages.ubuntu.com/manpages/noble/en/man8/ufw.8.html (accessed 2026-12-19).
[^nist-41]: K. Scarfone and P. Hoffman, *Guidelines on Firewalls and Firewall Policy*, NIST SP 800-41 Rev. 1, September 2009. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-41r1.pdf (accessed 2026-12-19).
[^journald]: *journald.conf(5)*, Linux manual page, man7.org. https://man7.org/linux/man-pages/man5/journald.conf.5.html (accessed 2026-12-19).
[^auditd]: *auditd(8)*, Linux manual page, man7.org. https://man7.org/linux/man-pages/man8/auditd.8.html (accessed 2026-12-19).
[^auditctl]: *auditctl(8)*, Linux manual page, man7.org. https://man7.org/linux/man-pages/man8/auditctl.8.html (accessed 2026-12-19).
