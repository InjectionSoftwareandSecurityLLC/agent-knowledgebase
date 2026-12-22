---
name: back_up_and_restore
description: >
  Design and verify backups that survive ransomware and a compromised admin:
  3-2-1 with an offline or immutable copy (S3 Object Lock, restic/Borg
  append-only), separate backup credentials, client-side encryption with
  off-host keys, Postgres pg_dump vs. PITR (pgBackRest, WAL-G, Supabase),
  and scheduled restore drills. Use when setting up, hardening, or testing
  backups for any service or database.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/data_protection/backup_and_ransomware_resilience.md
external:
  - path: ../../../engineering/infrastructure/backups/SKILL.md
    by: author
    summary: >
      Baseline backup scheduling, RPO/RTO targets, SQLite/Postgres dump
      mechanics, and systemd timer alerting that this skill extends for
      ransomware resilience and tool selection.
---

# Back Up and Restore

**Use this when:** establishing or hardening backups for a SaaS, database, or server fleet so data survives ransomware, host compromise, or a compromised admin account. Scope: Linux hosts, Postgres/Supabase, and object storage; builds on [backups](../../../engineering/infrastructure/backups/SKILL.md).

## Rules
- Follow 3-2-1 plus an **immutable or offline copy**: three copies, two media types, one offsite, with at least one copy the production host and normal admin credentials cannot delete or overwrite.
- Separate backup credentials: the host being backed up may only append/upload new objects; pruning and retention changes run from a separate trusted admin path or under S3 Object Lock.
- Never keep backups only in the same cloud account or Supabase project without an independent off-account or Object-Lock-Compliance copy.
- Encrypt every backup client-side before upload; store repository passwords/keys outside the source host and outside the backup bucket.
- Use database-native tooling (`pg_dump` or PITR WAL archiving via `pgBackRest` / `WAL-G`), never file copies of a live database; back up `postgresql.conf`, `pg_hba.conf`, IaC templates, and secrets alongside data.
- On Supabase, treat project backups as incomplete alone: supplement with offsite `supabase db dump` exports and separate Storage bucket backups.
- Alert on *absence* of a successful backup within the RPO window, and verify backup integrity (`restic check` / `pgbackrest verify`) on a schedule.
- Run scheduled restore drills onto clean infrastructure and replay the deletion ledger before serving restored data ([protect_sensitive_data](../protect_sensitive_data/SKILL.md)).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Encrypted file & stream backups | `restic` (with S3 or `rest-server --append-only`) | `BorgBackup` 1.4.x (`--append-only` over SSH), `Kopia` (CLI/GUI, native S3 Object Lock) | Free, OSS (BSD-2-Clause / BSD-3-Clause / Apache-2.0); avoid Borg 2 beta on `master` for production; losing the repo key loses all data |
| PostgreSQL backups (daily RPO / portable) | `pg_dump` + `restic` / `age` | `supabase db dump` (Supabase Free/offsite export) | Built-in; use for small databases and off-vendor portable snapshots |
| PostgreSQL PITR (seconds/minutes RPO) | `pgBackRest` | `WAL-G` (streaming Go binary to S3/GCS/Azure) | Free, OSS (MIT / Apache-2.0); `pgBackRest` adds page-checksum verification and multi-repo support |
| Immutable cloud storage | AWS S3 Object Lock (test Governance, enforce Compliance) | Self-hosted `rest-server --append-only` or `borg serve --append-only` | Managed S3 feature (pay per GB); Compliance Lock blocks even AWS root from early deletion—test retention rules in Governance mode first |
| Managed Postgres backups (Supabase) | Supabase Pro+ daily backups + PITR add-on + offsite `pg_dump` | — | Paid on Pro/Team/Enterprise (Free has no auto-backups); project deletion deletes platform backups, and DB backups exclude Storage API files |

## Steps
1. Record RPO and RTO per dataset (databases, uploaded files, IaC/config, secrets) and choose `pg_dump` vs. PITR (`pgBackRest` or `WAL-G`) accordingly ([backups](../../../engineering/infrastructure/backups/SKILL.md)).
2. Create an isolated backup destination: either an S3 bucket in a separate backup AWS account with Object Lock enabled (test in Governance mode before switching production prefixes to Compliance mode) or a hardened backup host running `rest-server --append-only` / `borg serve --append-only`.
3. Provision write-only/append-only credentials for each production host so it cannot run `s3:DeleteObject`, `s3:BypassGovernanceRetention`, or repository pruning.
4. Configure encrypted backups (`restic` / `Kopia` / `Borg` 1.4.x for files and dumps; `pgBackRest` or `WAL-G` for Postgres PITR), storing repository passphrases and recovery keys in an off-host secrets store and an offline break-glass copy.
5. Add automated integrity checks (`restic check` / `pgbackrest verify`) and dead-man's-switch alerting if no backup completes within the RPO interval.
6. Schedule a restore drill onto a fresh host using only off-host credentials and the runbook; verify app queries, replay any deletion ledger ([protect_sensitive_data](../protect_sensitive_data/SKILL.md)), and record actual RTO.

## Decisions
- If the dataset is multi-tenant and one customer needs recovery → restore into an isolated temporary database and selectively copy back only that tenant ([isolate_tenants](../isolate_tenants/SKILL.md)).
- If a Supabase project holds critical data → enable PITR on Pro+ *and* schedule an offsite `supabase db dump` + Storage sync to an isolated locked bucket.
- If an account or host shows signs of ransomware → isolate the host ([triage_compromised_host](../../incident_response/triage_compromised_host/SKILL.md)) and restore only from verified immutable/offline snapshots older than the intrusion.
- If unsure → grill the maintainer.
