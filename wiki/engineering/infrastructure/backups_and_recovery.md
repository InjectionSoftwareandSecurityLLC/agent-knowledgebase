---
title: Backups and Recovery
summary: How to decide what a backup must achieve, how to take a consistent copy of files and databases, and how to prove, by restoring, that it works.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/backups/SKILL.md
external: []
last_verified: 2026-12-11
---

# Backups and Recovery

> **In short:** Decide how much data you can lose and how long you can be down, keep at least three copies on two kinds of media with one offsite, take database copies with the database's own tools, encrypt them, and restore them on a schedule. A backup that has never been restored is an assumption.

## Targets first

Two numbers shape every design. NIST defines the recovery point objective as the point in time to which data must be recovered after an outage, and the recovery time objective as the overall length of time a system's components can be in the recovery phase before negatively impacting the organization's mission.[^rpo][^rto] In plainer terms: how much recent data may you lose, and how long may you be down? A nightly dump gives you up to a day of loss. Continuous archiving can give minutes. Recovery time covers finding the backup, getting a machine, restoring, and checking, and is almost always longer than people guess until they time it.

Different data wants different targets. Uploaded customer files, a database of orders, build caches and a rebuildable container image are four separate answers. Anything fully described by code (see [infrastructure as code](infrastructure_as_code.md)) needs only its source repository and its secrets backed up, not the machines.

## The 3-2-1 rule

CISA's guidance on backup options gives a simple baseline: keep three copies of any important file (one primary and two backups), on two different media types to protect against different hazards, and one copy offsite.[^cisa] For businesses it adds one onsite backup and another offsite, through a separate data service or the organisation's own servers, and to encrypt data stored with a cloud provider and keep media physically secure.[^cisa] Two traps hide in that rule. A snapshot on the same disk array as the data is not a second copy, and a backup the production credentials can delete is not safe from the attacker or the mistake that reaches production. Object stores can enforce immutability: S3 Object Lock offers a write-once-read-many model, with compliance mode in which an object cannot be deleted before its retention date, and governance mode where only users with special permissions can alter it.[^lock] The same idea exists in other providers under other names.

## Taking a consistent copy

Copying the files of a running database does not give a usable backup, because the files change while you copy.

- **SQLite:** copying the file while clients write is a procedure with shortcomings; writers must wait, and a power or OS failure during the copy can corrupt the backup. SQLite provides an online backup API for copying a live database.[^sqlite] [SQLite](../data/sqlite.md) names the practical options, including `VACUUM INTO` and the `.backup` command.
- **PostgreSQL** (see [PostgreSQL](../data/postgresql.md) for the database itself): there are three fundamentally different approaches: an SQL dump, a file-system-level backup and continuous archiving.[^pgbackup] A dump from `pg_dump` is internally consistent, a snapshot as of when `pg_dump` began, and does not block other operations (except those needing an exclusive lock).[^pgdump] `pg_dumpall` dumps each database separately, so snapshots of different databases are not synchronised.[^pgdump] Dumps are logical and cannot be used as a base for continuous archiving.[^pgarchive] Continuous archiving, a base backup plus an unbroken sequence of archived WAL files, supports point-in-time recovery and is described as the preferred technique in many situations where high reliability is needed. It restores only an entire cluster, needs a lot of archival storage, and recovery needs every WAL file from the start of the base backup onward.[^pgarchive] Set it up and test the archiving procedure before taking the first base backup.[^pgarchive]
- **Files and volumes:** snapshot the filesystem or volume if you can, or stop the writer briefly.

A WAL archive also does not restore changes to configuration files such as `postgresql.conf`, so back those up with your normal file backups.[^pgarchive]

## Encrypted, deduplicated file backups

A tool such as restic handles versioned, encrypted backups to many storage backends. Its documentation states plainly that knowledge of the repository password is required to access it and that losing the password means the data is irrecoverably lost.[^restic] That is the encryption trade-off: store the password somewhere that survives the loss of the machine, such as a password manager and a sealed copy offline.

```bash
export RESTIC_REPOSITORY=s3:s3.amazonaws.com/example-backups
export RESTIC_PASSWORD_FILE=/etc/restic/password
restic backup /srv/app/data
restic check
```

`restic check` verifies the repository's structural consistency and integrity, and can be told with flags to check the actual backed-up data too; restic recommends running it regularly because damage, whether from a faulty drive or deliberate modification, otherwise shows up only when you try to restore.[^resticcheck] Run backups from a systemd timer with `Persistent=true` so a missed night is caught up (see [Linux services and systemd](linux_services_and_systemd.md)), and alert when a backup has not succeeded, not only when it fails; silence is the failure mode (see [observability](observability.md)).

## Restore drills

The only evidence that a backup works is a restore. Schedule one: bring the backup up on a fresh machine, from documentation alone, run a few queries or open a few files, and time it against your recovery time objective. Write down every step that needed knowledge from someone's head. Treat a drill as a practice incident (see [incident response](incident_response.md)). Verify, too, that the restore does not need anything that only exists on the lost machine, such as encryption keys, certificates or a DNS name (see [DNS](dns.md)).

## What bites

- **Backups in the same failure domain** as the data: the same account, region or credentials.
- **Never restoring.** The first restore is during the incident.
- **Copying live database files.**
- **Losing the encryption key**, or keeping it only on the machine being backed up.
- **No retention thinking.** Keeping everything forever costs money and keeps data you may be obliged to delete; keeping too little lets a slow corruption age out of every copy. Choose a retention policy on purpose.
- **State files and secrets forgotten.** Infrastructure state, certificates' private keys and application secrets are part of the recovery set.

**Defending it in operation:** [Data Lifecycle](../../defensive_security/data_protection/data_lifecycle.md) (Defensive Security).

## References

[^rpo]: NIST, *Recovery Point Objective*, Computer Security Resource Center Glossary (source: NIST SP 800-34 Rev. 1). https://csrc.nist.gov/glossary/term/recovery_point_objective (accessed 2026-12-11).
[^rto]: NIST, *Recovery Time Objective*, Computer Security Resource Center Glossary (source: NIST SP 800-34 Rev. 1). https://csrc.nist.gov/glossary/term/recovery_time_objective (accessed 2026-12-11).
[^cisa]: Paul Ruggiero and Matthew A. Heckathorn, *Data Backup Options*, US-CERT/CISA. https://www.cisa.gov/sites/default/files/publications/data_backup_options.pdf (accessed 2026-12-11).
[^lock]: Amazon Web Services, *Locking objects with Object Lock*, Amazon S3 User Guide. https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html (accessed 2026-12-11).
[^sqlite]: SQLite project, *SQLite Backup API*. https://www.sqlite.org/backup.html (accessed 2026-12-11).
[^pgbackup]: The PostgreSQL Global Development Group, *Chapter 25. Backup and Restore*, PostgreSQL documentation. https://www.postgresql.org/docs/current/backup.html (accessed 2026-12-11).
[^pgdump]: The PostgreSQL Global Development Group, *25.1. SQL Dump*, PostgreSQL documentation. https://www.postgresql.org/docs/current/backup-dump.html (accessed 2026-12-11).
[^pgarchive]: The PostgreSQL Global Development Group, *25.3. Continuous Archiving and Point-in-Time Recovery (PITR)*, PostgreSQL documentation. https://www.postgresql.org/docs/current/continuous-archiving.html (accessed 2026-12-11).
[^restic]: restic contributors, *Preparing a new repository*, restic documentation. https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html (accessed 2026-12-11).
[^resticcheck]: restic contributors, *Working with repositories*, restic documentation. https://restic.readthedocs.io/en/stable/045_working_with_repos.html (accessed 2026-12-11).
