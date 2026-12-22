---
sensitivity: public
---

# Data Protection

Procedures for separating tenants, protecting sensitive data, and keeping backups resilient against ransomware and compromised admins. The explanations are in [wiki/defensive_security/data_protection](../../../wiki/defensive_security/data_protection/README.md).

| Skill | Use when |
|---|---|
| [isolate_tenants](isolate_tenants/SKILL.md) | Building or reviewing a multi-tenant product, adding a table, bucket, cache, job or service key that touches more than one customer's data |
| [protect_sensitive_data](protect_sensitive_data/SKILL.md) | Adding a field of sensitive data, choosing encryption, setting retention, or handling a deletion request |
| [back_up_and_restore](back_up_and_restore/SKILL.md) | Setting up or hardening ransomware-resilient backups (3-2-1, immutable/append-only storage, restic/Borg/Kopia, Postgres PITR, Supabase, and restore drills) |
