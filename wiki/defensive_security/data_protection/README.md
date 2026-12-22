---
sensitivity: public
---

# Data Protection

How to keep customers' data separate, safe, and recoverable: isolating tenants in a shared product, using Postgres row-level security, managing sensitive data from classification to deletion, and securing backups against ransomware and credential compromise. The matching how-to skills are in [skills/defensive_security/data_protection](../../../skills/defensive_security/data_protection/README.md).

| Article | What it explains |
|---|---|
| [Multi-Tenant Isolation](multi_tenant_isolation.md) | Choosing an isolation boundary, deriving the tenant from a verified identity, and closing the side doors: caches, storage paths, background jobs, service keys, backups |
| [Postgres Row-Level Security](postgres_row_level_security.md) | How row security policies work, a tested tenant-isolation example, and the Supabase pitfalls |
| [Data Lifecycle](data_lifecycle.md) | Classification, minimization, encryption at rest and in transit, envelope encryption, and deleting data from backups, logs and LLM prompts |
| [Backup Security and Ransomware Resilience](backup_and_ransomware_resilience.md) | Surviving ransomware and compromised admins: 3-2-1 with immutable/offline copies, separate credentials, restic/Borg/Kopia, Postgres `pg_dump` vs. PITR (`pgBackRest`, `WAL-G`), Supabase caveats, and restore drills |
