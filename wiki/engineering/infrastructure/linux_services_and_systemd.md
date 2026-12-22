---
title: Linux Services and systemd
summary: How to run a program as a managed Linux service with systemd, including unit files, start-up types, restarts, sandboxing, timers and the journal.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/deploy_service/SKILL.md
  - ../../../skills/engineering/infrastructure/configure_hosts/SKILL.md
external: []
last_verified: 2026-12-11
---

# Linux Services and systemd

> **In short:** On most Linux distributions, systemd starts and supervises long-running programs. You describe a service in a unit file, run it as an unprivileged user, let `Restart=on-failure` bring it back after a crash, and turn on its sandboxing options. Logs go to the journal, and scheduled work uses timers instead of cron.

A service that you start by hand in a terminal stops when you log out, does not come back after a reboot and leaves no record. A unit file fixes all three. The reference for every option is the systemd manual; this page covers the ones a typical application service needs. The manual pages quoted here are for systemd 262.[^unit]

## A unit file

```ini
[Unit]
Description=Example web service
After=network-online.target
Wants=network-online.target

[Service]
Type=exec
ExecStart=/usr/local/bin/web --listen 127.0.0.1:8080
Restart=on-failure
RestartSec=2
DynamicUser=yes
StateDirectory=web
NoNewPrivileges=yes
ProtectSystem=strict
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
```

Put it in `/etc/systemd/system/web.service`, then run `systemctl daemon-reload`, `systemctl enable --now web`, and `systemctl status web`. systemd must be told to reload unit configuration after the files change on disk.[^unit] To change someone else's unit without editing it, use a drop-in: a `web.service.d/` directory whose `.conf` files are merged in alphanumeric order after the main file.[^unit] `systemctl edit UNIT` creates one for you and reloads the configuration when you save.[^systemctl]

## Start-up types

`Type=` decides when systemd considers the service started. With `simple`, the unit counts as started right after the process is forked, before the binary has even been executed, so `systemctl start` reports success even if the binary is missing or the configured user does not exist. `exec` waits until the binary has really been executed and reports failure in those cases, and the manual says it is typically the better choice.[^service] The manual also says PID files should be avoided in modern projects, and to use `Type=notify`, `notify-reload` or `simple` where possible.[^service] `notify` suits programs that tell systemd when they are ready, which gives dependent units a real readiness signal.

## Restarting

`Restart=` defaults to `no`. The manual calls `on-failure` the recommended choice for long-running services, to increase reliability by attempting automatic recovery from errors.[^service] It restarts on a non-zero exit, on death by most signals, and on timeouts, but not after a clean exit or a stop you requested.[^service] A service that crashes immediately will be restarted repeatedly; the start rate is limited by `StartLimitIntervalSec=` and `StartLimitBurst=`.[^service] Treat a unit in a restart loop as a bug to fix, not a state to live with.

## Running with less privilege

Most services need very little access to the machine, and systemd can enforce that.

- **`DynamicUser=yes`** allocates a user and group when the unit starts and releases them when it stops. They are not added to `/etc/passwd`.[^exec]
- **`NoNewPrivileges=yes`** ensures the service process and its children can never gain new privileges through `execve()`, for example through setuid bits. The manual calls it the simplest and most effective way to ensure that.[^exec] It affects only the unit's own processes.[^exec]
- **`ProtectSystem=strict`** mounts the entire file system hierarchy read-only except `/dev`, `/proc` and `/sys`; the manual recommends turning `ProtectSystem=` on for all long-running services that don't need to modify the operating system.[^exec] Directories such as `StateDirectory=` are excluded from the effect, so the service still has a place to write.[^exec]
- **`PrivateTmp=yes`** gives the service its own `/tmp`.

`systemd-analyze security UNIT` reports an exposure level from 0.0 to 10.0 for a service, where high values mean very little sandboxing was applied; it analyses only the per-service security features systemd offers.[^analyze] Use it as a to-do list, not as a pass mark. Run it, add the options the service tolerates, and test the service afterwards, because a too-strict setting shows up as a runtime permission error.

The same ideas apply to ordinary users and files; see [Linux users, permissions and filesystems](linux_users_permissions_and_filesystems.md).

## Timers instead of cron

A timer unit triggers a service unit. A timer using `OnCalendar=` can also set `Persistent=true`, which stores the last trigger time on disk so that, if the machine was off at the scheduled time, the service runs immediately when the timer next activates.[^timer] That catch-up is useful for backups (see [backups and recovery](backups_and_recovery.md)). It applies only to timers using `OnCalendar=`.[^timer]

```ini
# backup.timer
[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

## Logs

Output a service writes to standard output or standard error can be connected to the journal.[^exec] `journalctl -u web` shows the messages for a unit (the `-u` option accepts a unit name or a pattern).[^journalctl] Writing plain lines to stdout and letting the journal collect them is simpler than managing log files; for shipping them elsewhere see [observability](observability.md).

## What bites

- **Running as root** because it was easier. Set `User=` or `DynamicUser=`.
- **Forgetting `daemon-reload`**, then wondering why the edit had no effect.
- **`Type=simple` hiding a broken start.** The `start` command succeeds although the binary never ran.
- **Binding port 80 or 443** as a non-root user needs a plan, usually a reverse proxy; see [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md).
- **Writing outside the allowed paths** once `ProtectSystem=strict` is on. Give the service a `StateDirectory=` instead of widening access.

## References

[^unit]: systemd project, *systemd.unit*, systemd manual (262). https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html (accessed 2026-12-11).
[^systemctl]: systemd project, *systemctl*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/systemctl.html (accessed 2026-12-11).
[^service]: systemd project, *systemd.service*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html (accessed 2026-12-11).
[^exec]: systemd project, *systemd.exec*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html (accessed 2026-12-11).
[^analyze]: systemd project, *systemd-analyze*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html (accessed 2026-12-11).
[^timer]: systemd project, *systemd.timer*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html (accessed 2026-12-11).
[^journalctl]: systemd project, *journalctl*, systemd manual. https://www.freedesktop.org/software/systemd/man/latest/journalctl.html (accessed 2026-12-11).
