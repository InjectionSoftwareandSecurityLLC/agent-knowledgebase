---
name: backups
description: >
  Set up, schedule and test backups: recovery targets, the 3-2-1 rule,
  consistent database copies, encrypted file backups with restic, immutable
  storage and restore drills. Use when a service stores data or a restore has
  never been tested.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/backups_and_recovery.md
external: []
---

# Backups

**Use this when:** adding backups to a service that stores data, reviewing existing backups, or running a restore drill.

## Rules
- **Write down the targets first:** recovery point (how much data may be lost) and recovery time (how long may it take). They decide the method.
- **3-2-1:** three copies (one primary, two backups), two media types, one offsite.
- **A snapshot on the same storage, account or credentials as the data is not a backup copy.** The backup credentials cannot be used by the production service to delete backups.
- **Use the database's own tool:** `pg_dump` (consistent, non-blocking snapshot) or continuous archiving for point-in-time recovery; for SQLite the backup API, `VACUUM INTO` or `.backup`. Never copy live database files.
- **Postgres continuous archiving:** test WAL archiving before the first base backup; the archive command returns zero only on success and refuses to overwrite files; keep every WAL file from the base backup onward; back up `postgresql.conf` and `pg_hba.conf` separately.
- **Encrypt backups,** and store the key or password somewhere that survives the loss of the host. With restic, a lost password means the data is gone.
- **Back up the recovery set, not only the data:** infrastructure state, private keys, application secrets, config, and the runbook.
- **Prefer immutable storage** for the offsite copy (for example S3 Object Lock in compliance or governance mode).
- **Backups run from a systemd timer** with `Persistent=true`, or the platform's scheduler, and **alert when no backup has succeeded within the expected interval.**
- **Retention is chosen on purpose** (how many daily/weekly/monthly), and recorded.
- **A backup is not done until it has been restored.**

## Steps
1. List what must survive: databases, uploaded files, config, secrets, state. Note each one's targets.
2. Choose the method per item (dump, archiving, volume snapshot, restic for files).
3. Write the backup as a script that exits non-zero on any failure and logs one line on success.
4. Example for files: `restic backup /srv/app/data` with `RESTIC_REPOSITORY` and `RESTIC_PASSWORD_FILE` set; then `restic check` on a schedule.
5. Schedule it; send a success ping or metric on completion, and alert on absence.
6. Copy offsite to storage that production credentials cannot delete from.
7. Restore drill, at least on a schedule you set and after any change to the setup: restore to a fresh machine using only the documentation, run real queries or open real files, time it against the recovery time target.
8. Record each drill: date, duration, problems, fixes to the runbook.

## Decisions
- If the acceptable data loss is minutes → continuous archiving (Postgres) or replication plus backups; a nightly dump is not enough.
- If the database is small and loss of a day is acceptable → a scheduled dump, encrypted, copied offsite.
- If backup size or cost grows → change retention or deduplication before dropping a copy.
- If the restore needs something that only exists on the lost host → move it into the recovery set.
- If personal data is stored → check that retention and deletion rules are met by the backups too.
- If unsure → grill the maintainer.
