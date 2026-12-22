---
title: Backup Security and Ransomware Resilience
summary: "How backups survive ransomware and a compromised admin: 3-2-1 plus offline/immutable copies, separate backup credentials, S3 Object Lock and append-only repositories, restic vs. BorgBackup vs. Kopia, Postgres pg_dump vs. PITR with pgBackRest or WAL-G, Supabase caveats, and restore drills."
sensitivity: public
skills:
  - ../../../skills/defensive_security/data_protection/back_up_and_restore/SKILL.md
external:
  - path: ../../engineering/infrastructure/backups_and_recovery.md
    by: author
    summary: >
      Core RPO/RTO definitions, 3-2-1 baseline, consistent database snapshot
      mechanics, and basic restore drills; this article covers security against
      ransomware, compromised admins, and the backup tool landscape.
last_verified: 2026-12-21
---

# Backup Security and Ransomware Resilience

> **In short:** A backup reachable with the production server's or admin's credentials will be encrypted or deleted during a compromise. Keep at least one copy offline or immutable (S3 Object Lock in Compliance mode or an append-only repository whose pruning key never sits on the source host), encrypt before upload with keys stored outside the host, pick the Postgres method (`pg_dump` vs. PITR via `pgBackRest` or `WAL-G`) that matches your RPO, and run scheduled restore drills onto clean infrastructure.

General backup scheduling, recovery targets (RPO and RTO), and database snapshot consistency live in [backups and recovery](../../engineering/infrastructure/backups_and_recovery.md). This article adds the adversarial threat model: what happens when ransomware runs as root on your server or an attacker compromises a cloud admin account.

## Why ordinary backups fail in an incident

CISA's *#StopRansomware Guide* states plainly to "Maintain offline, encrypted backups of critical data, and regularly test the availability and integrity of backups in a disaster recovery scenario" because many ransomware variants actively locate and delete or encrypt accessible backups so recovery is impossible without paying.[^cisa-ransom]

Three failure modes repeat in small-team breaches:

1. **Shared credentials.** The application server holds an S3 key or SSH key with `s3:DeleteObject` or write-overwrite permission on the backup bucket. Anyone who compromises the host wipes the backups first.
2. **Same cloud account or org.** An attacker with compromised root or admin credentials deletes the cloud account's snapshots, RDS instances, or project—taking every same-account backup with it. CISA specifically advises considering a multi-cloud backup copy in case all accounts under one vendor are impacted.[^cisa-ransom]
3. **Missing recovery dependencies.** Restoring a database without the `postgresql.conf`, TLS keys, Infrastructure-as-Code templates, or app secrets leaves the team unable to rebuild. CISA recommends keeping IaC template backups, golden system images, and required executables offline as well.[^cisa-ransom]

## Immutability and credential separation

To survive both host compromise and credential theft, separate the role that *writes* backups from the role that *deletes or shortens* them:

- **AWS S3 Object Lock (WORM).** Object Lock blocks deletion or overwriting for a set retention period in two modes.[^s3-lock] In **Governance mode**, users cannot delete locked objects unless they hold `s3:BypassGovernanceRetention` and pass the explicit bypass header—useful for testing retention rules safely.[^s3-lock] In **Compliance mode**, a protected object version cannot be overwritten or deleted "by any user, including the root user in your AWS account" until its retention period expires (the only way to remove it early is deleting the AWS account itself).[^s3-lock] CISA notes one practical caution: immutable storage misconfiguration can impose significant storage costs because locked mistakes cannot be deleted early.[^cisa-ransom]
- **Append-only self-hosted targets.** If you back up to your own storage server, `restic`'s `rest-server` supports `--append-only`, which permits creating new snapshots while preventing clients from deleting or modifying existing backups.[^rest-server] Similarly, BorgBackup supports an append-only mode where Borg will never overwrite or delete committed segment files until compaction is run later from a separate trusted admin host.[^borg-notes]
- **Cross-account isolation.** On AWS, ship backups into a separate backup-only account whose IAM credentials production servers cannot assume and whose deletion path requires hardware MFA or Compliance Object Lock.

## File and volume backup tools

All three established open-source tools below encrypt and deduplicate client-side before bytes leave the machine, meaning the storage provider sees only ciphertext—provided you store the repository password/key off the backed-up host.[^restic-readme]

- **restic.** Written in Go under BSD-2-Clause, restic supports local directories, SFTP, HTTP `rest-server` (with `--append-only`), Amazon S3 and S3-compatible stores, Backblaze B2, Azure Blob, GCS, and `rclone` backends.[^restic-readme] It is the simplest default for Linux servers and S3-compatible buckets. Note restic's warning: losing the repository password makes the data irrecoverably lost.[^restic-readme]
- **BorgBackup (Borg 1.4.x).** Written in Python/C under BSD-3-Clause, Borg excels at fast, content-defined deduplicated backups over SSH to a Linux storage target or NAS, with authenticated encryption and append-only server mode.[^borg-readme][^borg-notes] Choose the stable 1.4.x release line; Borg's repository warns explicitly not to use the unstable Borg 2 (`master` branch) for production backups.[^borg-readme]
- **Kopia.** Written in Go under Apache-2.0, Kopia offers both CLI and GUI clients, error correction, end-to-end encryption, and native support for S3 Object Lock (including Backblaze B2 via its S3-compatible endpoint) and Google Cloud Storage retention locks (`storage.objects.setRetention`).[^kopia-readme][^kopia-repos] Choose Kopia when you want built-in S3 Object Lock awareness or a desktop GUI alongside CLI automation.

## Postgres: `pg_dump` vs. PITR (`pgBackRest` and `WAL-G`)

Pick the Postgres mechanism from your Recovery Point Objective (RPO) in [backups and recovery](../../engineering/infrastructure/backups_and_recovery.md):

| Approach | Typical RPO | Pros | Cons |
|---|---|---|---|
| Logical dump (`pg_dump`) | Hours to 1 day | Portable across Postgres versions and cloud vendors; simple to encrypt with `restic`/`age` and copy off-vendor | Re-reads whole DB each run; loses changes since last dump |
| Physical base backup + WAL archiving (PITR) | Seconds to minutes | Restores to an exact timestamp before a bad migration or attack; incremental/differential blocks | Restores full cluster; tied to Postgres major version and architecture |

Two open-source tools dominate production PostgreSQL PITR:

- **pgBackRest.** MIT-licensed C tool built specifically for PostgreSQL, supporting parallel backup and restore, per-file and page-level checksum verification (catching silent corruption before valid backups expire), backup resume, delta restore, and multiple repositories (for example, a short-retention local repo for fast restores plus a long-retention S3 repo).[^pgbackrest-readme] Best default for dedicated Postgres servers or clusters where reliability and checksum verification matter most.
- **WAL-G.** Apache-2.0 Go tool that streams compressed, encrypted full/incremental PostgreSQL backups and WAL segments directly to remote object storage (S3, GCS, Azure) without staging them on local disk.[^walg-pg] Best fit for containerized or cloud-native Postgres deployments already standardized on Go single-binary sidecars.

### Supabase backup realities

If your SaaS runs on Supabase, check the exact boundaries in Supabase's platform documentation before assuming you are covered:[^sb-backups]

- **Automated daily backups** run only on paid plans: 7 days on Pro, 14 days on Team, and 30 days on Enterprise; **Free tier projects have no automated backups** and Supabase recommends exporting regularly with `supabase db dump` and storing copies offsite.[^sb-backups]
- **Point-in-Time Recovery (PITR)** is a paid add-on on Pro, Team, and Enterprise plans offering up to seconds of granularity.[^sb-backups]
- **Two critical gaps for security resilience:** first, deleting a Supabase project permanently removes all associated data including its backups stored in S3; second, database backups cover only metadata for Supabase Storage API objects, not the stored files themselves.[^sb-backups] For ransomware and compromised-admin resilience, supplement Supabase backups with periodic offsite `supabase db dump` exports and separate object-store syncs into locked storage you control.

## Restore drills, retention, and privacy

A backup that cannot be restored under stress is a false sense of security. Combine scheduled restore tests onto a clean host with the privacy rules in [data lifecycle](data_lifecycle.md) and [multi-tenant isolation](multi_tenant_isolation.md):

1. **Test restores on a schedule.** Restore to a throwaway host using only your runbook and off-host keys, verify row counts or checksums, and measure elapsed time against your RTO.
2. **Replay the deletion ledger.** Before putting a restored production database back into traffic, replay your erasure ledger so deleted user data is not resurrected ([data lifecycle](data_lifecycle.md#backups)).
3. **Restore single tenants selectively.** When recovering one customer from a shared backup, restore into an isolated database first and copy only that tenant's verified records ([multi-tenant isolation](multi_tenant_isolation.md#backups-export-and-offboarding)).

The check below verifies a backup inventory against two rules: every dataset has a fresh backup within its RPO, and every critical tier has either immutable or offline protection.

<!-- check: run -->
```python
from datetime import datetime, timezone

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
BACKUPS = [
    {"name": "prod-pg", "age_hours": 1.5, "max_rpo_hours": 2, "immutable_or_offline": True},
    {"name": "user-uploads", "age_hours": 30.0, "max_rpo_hours": 24, "immutable_or_offline": False},
]

for b in BACKUPS:
    errs = []
    if b["age_hours"] > b["max_rpo_hours"]:
        errs.append(f"stale ({b['age_hours']}h > {b['max_rpo_hours']}h)")
    if not b["immutable_or_offline"]:
        errs.append("no immutable or offline copy")
    print(b["name"], "OK" if not errs else "FAIL: " + ", ".join(errs))
```

Output:

<!-- check: output -->
```
prod-pg OK
user-uploads FAIL: stale (30.0h > 24h), no immutable or offline copy
```

## Tool landscape and maturity (as of 2026-12)

| Tool | What it is | License | Maintainer | Maturity (as of 2026-12) |
|---|---|---|---|---|
| `restic`[^restic-readme] | Encrypted, deduplicated file/stream backup CLI with S3, SFTP, and `rest-server` backends | BSD-2-Clause | restic contributors | Active; `v0.20.0` (2026-11-19), not archived |
| `BorgBackup`[^borg-readme] | Encrypted, deduplicated SSH/local archiver with append-only mode | BSD-3-Clause | The Borg Collective | Active; stable `1.4.5` (2026-07-18); Borg 2 beta on `master` not for production |
| `Kopia`[^kopia-readme] | Encrypted snapshot backup CLI/GUI with native S3 Object Lock and GCS retention support | Apache-2.0 | Kopia contributors | Active; `v0.23.1` (2026-06-16), not archived |
| `pgBackRest`[^pgbackrest-readme] | Parallel PostgreSQL physical backup, WAL archiving, and checksum verification | MIT | pgBackRest / PostgreSQL contributors | Active; `release/2.60.1` (2026-11-16), not archived |
| `WAL-G`[^walg-pg] | Streaming encrypted PostgreSQL backup and WAL archival tool for S3/GCS/Azure | Apache-2.0 | WAL-G contributors | Active; `v3.0.10` (2026-11-17), not archived |
| AWS S3 Object Lock[^s3-lock] | Managed WORM immutability (Governance and Compliance modes) on S3 buckets | Proprietary | Amazon Web Services | Managed cloud feature; active |
| Supabase Backups & PITR[^sb-backups] | Managed daily physical backups (Pro+) and WAL PITR add-on for Supabase Postgres | Proprietary | Supabase | Managed cloud feature; active |

## Common traps

- **Using the same IAM key or SSH key to write and prune backups.** Keep pruning on a separate admin host or under Object Lock so a compromised production node cannot delete history.
- **Assuming cloud snapshots or Supabase backups survive account compromise.** Deleting the AWS account or Supabase project deletes same-platform snapshots; keep an off-vendor or Compliance-locked copy.
- **Forgetting Storage buckets on Supabase.** Database backups do not back up files stored in Supabase Storage.
- **Enabling S3 Compliance Object Lock on a huge unpruned prefix without testing in Governance mode first.** Locked mistakes cannot be deleted until retention expires and accumulate billing.
- **Leaving encryption keys on the backed-up host.** Store `restic`/`Borg`/`Kopia` passphrases in an off-host secrets manager and an offline recovery sheet.

## Further reading

- [CISA #StopRansomware Guide](https://www.cisa.gov/stopransomware/ransomware-guide) for prevention and recovery checklists including offline backups and IaC recovery.
- [AWS S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html) for Governance vs. Compliance retention semantics.
- [Backups and recovery](../../engineering/infrastructure/backups_and_recovery.md) for general backup mechanics, SQLite, and systemd timer alerting.

## References

[^cisa-ransom]: CISA, *#StopRansomware Guide*, CISA / MS-ISAC / NSA / FBI. https://www.cisa.gov/stopransomware/ransomware-guide (accessed 2026-12-21).
[^s3-lock]: Amazon Web Services, *Locking objects with Object Lock*, Amazon S3 User Guide. https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html (accessed 2026-12-21).
[^rest-server]: restic contributors, *rest-server README* (`--append-only` mode). https://raw.githubusercontent.com/restic/rest-server/master/README.md (accessed 2026-12-21).
[^borg-notes]: The Borg Collective, *Additional Notes: Append-only mode*, BorgBackup 1.4.5 Documentation. https://borgbackup.readthedocs.io/en/stable/usage/notes.html (accessed 2026-12-21).
[^restic-readme]: restic contributors, *restic/restic* README and LICENSE (`BSD-2-Clause`, `v0.20.0`, 2026-11-19). https://raw.githubusercontent.com/restic/restic/master/README.md (accessed 2026-12-21).
[^borg-readme]: The Borg Collective, *borgbackup/borg* README and LICENSE (`BSD-3-Clause`, stable `1.4.5`, 2026-07-18). https://raw.githubusercontent.com/borgbackup/borg/master/README.rst (accessed 2026-12-21).
[^kopia-readme]: Kopia contributors, *kopia/kopia* README and LICENSE (`Apache-2.0`, `v0.23.1`, 2026-06-16). https://raw.githubusercontent.com/kopia/kopia/master/README.md (accessed 2026-12-21).
[^kopia-repos]: Kopia contributors, *Repositories*, Kopia Documentation. https://kopia.io/docs/repositories/ (accessed 2026-12-21).
[^pgbackrest-readme]: pgBackRest contributors, *pgbackrest/pgbackrest* README and LICENSE (`MIT`, `release/2.60.1`, 2026-11-16). https://raw.githubusercontent.com/pgbackrest/pgbackrest/main/README.md (accessed 2026-12-21).
[^walg-pg]: WAL-G contributors, *WAL-G for PostgreSQL* and `LICENSE.md` (`Apache-2.0`, `v3.0.10`, 2026-11-17). https://raw.githubusercontent.com/wal-g/wal-g/master/docs/PostgreSQL.md (accessed 2026-12-21).
[^sb-backups]: Supabase, *Database Backups*, Supabase Docs. https://supabase.com/docs/guides/platform/backups (accessed 2026-12-21).
