---
name: harden_linux_host
description: >
  Apply the small-team baseline to a Linux server or home box: automatic
  security updates, SSH keys only with no root login, minimal services, a
  default-deny firewall and persistent logs. Use when provisioning or
  reviewing a VPS, home server or lab machine.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/hardening/linux_host_hardening.md
external:
  - path: ../../../engineering/infrastructure/configure_hosts/SKILL.md
    by: author
    summary: >
      The general host setup (users, packages, services). This skill adds only
      the security baseline on top of it.
---

# Harden a Linux Host

**Use this when:** a new host goes live, an inherited host is reviewed, or a hardening drift check is due.
## Rules
- Do it in provisioning code (cloud-init, Ansible, a script), not by hand.
- SSH: keys only, `PermitRootLogin no`, `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `AllowUsers` set, reachable only over the VPN where possible.
- First value wins in `sshd_config`: put your drop-in first (`00-hardening.conf`) and check `sshd -T`.
- Security updates automatic; plan reboots (`Automatic-Reboot` defaults off).
- Run only needed services; every listener has a reason.
- Firewall default deny incoming; allow SSH before enabling.
- Logs persistent and shipped off the host.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Host hardening audit | Lynis | OpenSCAP (`oscap`) with ComplianceAsCode for a named CIS or STIG report | GPL-3.0 / LGPL-2.1; free, self-hosted; keep `--upload` off unless using paid Lynis Enterprise |
| Repeatable hardening code | Ansible (`dev-sec.hardening`) | Ansible Lockdown CIS roles for named CIS profiles; `cloud-init` on first boot | Apache-2.0 / MIT; free, self-hosted; runs over SSH |
| Firewall & auto-patching | `ufw` + `unattended-upgrades` | `nftables` or `firewalld` on RHEL-family distributions | Built into Ubuntu/Debian; free, local |

## Steps
1. Create a named admin user with a key and `sudo`; test login in a second session.
2. Write `/etc/ssh/sshd_config.d/00-hardening.conf`; run `sudo sshd -t`, reload, check `sudo sshd -T`.
3. Install and confirm `unattended-upgrades`; set a reboot time or schedule reboots.
4. `ss -ltunp` and `systemctl list-unit-files --state=enabled`: remove or disable what is unused.
5. `ufw default deny incoming`, allow SSH on the VPN interface and 80/443 if public, then `ufw enable`.
6. Make journald persistent (`Storage=persistent`); add `auditd` if you need file or command auditing; ship logs ([security_logging](../../detection_and_monitoring/security_logging/SKILL.md)).
7. Read the CIS Benchmark for the distribution; record skipped items and why.
8. Re-check from outside ([audit_exposure](../../network_defense/audit_exposure/SKILL.md)).

## Decisions
- If the host runs Docker → published ports bypass ufw; see [harden_containers](../harden_containers/SKILL.md).
- If the host is multi-user or holds customer data → also apply the full CIS Level 1 profile.
- If reboots are risky → patch on a schedule you own; do not turn updates off.
- If unsure → grill the maintainer.
