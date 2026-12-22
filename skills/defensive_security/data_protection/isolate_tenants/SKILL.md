---
name: isolate_tenants
description: >
  Keep one customer's data from reaching another in a shared SaaS: tenant
  from the verified session, Postgres row-level security with a constrained
  role, per-tenant storage, cache and job scoping, and a two-tenant test. Use
  when building or reviewing anything multi-tenant, especially on Supabase.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/data_protection/multi_tenant_isolation.md
  - ../../../../wiki/defensive_security/data_protection/postgres_row_level_security.md
external:
  - path: ../../../engineering/secure_coding/handle_secrets/SKILL.md
    by: author
    summary: >
      How to hold and rotate credentials; the service and secret keys that
      bypass tenant isolation must be handled this way.
  - path: ../../../engineering/data/design_schema/SKILL.md
    by: author
    summary: >
      Schema design; every tenant-owned table needs a non-null tenant column
      added at design time.
---

# Isolate Tenants

**Use this when:** a product serves several customers from shared infrastructure, or a change adds a table, bucket, cache, queue, job, view or service credential that touches tenant data. Scope: shared-table Postgres/Supabase by default; separate schemas or databases only when a customer or auditor requires it.

## Rules
- The tenant comes from the verified session or membership lookup, never from the body, a header or a message field. Client tenant ids are selectors to verify.
- Every tenant-owned table has a `NOT NULL tenant_id`, RLS enabled and forced, a policy with both `USING` and `WITH CHECK`, and an index on the tenant column.
- The request path connects as a role that is not a superuser, not `BYPASSRLS` and not the table owner. Migrations use the owner.
- Set the tenant per transaction (`set_config(..., true)` / `SET LOCAL`), never per session on a pooled connection. No tenant set means an error, not an unfiltered query.
- Views use `security_invoker = true`; `SECURITY DEFINER` functions pin `search_path = ''` and live outside exposed schemas.
- On Supabase, revoke the default grants from `anon`/`authenticated` that the app does not need; policies do not take grants back. Authorization data lives in `app_metadata` or a membership table, never `user_metadata`.
- The secret / `service_role` key stays on servers. Any code using it (jobs, webhooks, agents, admin scripts) scopes its own tenant explicitly and logs what it touched.
- Cache keys, object keys, queue messages, search and vector records all carry the tenant. Object prefix ends in `/` (`tenants/acme/`). Tenant files go in private buckets.
- Inbound email/webhook agents take the tenant from the verified channel (mailbox, signing secret, integration), fixed for the whole run.
- Random ids are not authorization.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Row-level isolation enforcement | PostgreSQL RLS (`FORCE ROW LEVEL SECURITY` + `NOBYPASSRLS` role) | Separate database per regulated tenant | Built-in to Postgres; test through the constrained role, never a superuser |
| Cross-tenant isolation tests | `pytest` + `psycopg2` (with `pg_class` catalog coverage query) | `pgTAP` (`supabase test db`) | Free, OSS; run in CI against real migrations on every schema change |
| Supabase access & storage audit | Supabase CLI (`supabase db diff` / `supabase test db`) | Direct `psql` inspection of `pg_policies` and `storage.objects` | Free, OSS CLI; verify default `anon`/`authenticated` grants are revoked |

## Steps
1. List every store and path tenant data uses: database, storage, caches, queues, search/vector indexes, logs, backups.
2. For each, name the boundary (role + policy, storage policy, key prefix, message scope) and its owner.
3. Write the policies and grants in one migration with the table. Start from the schema in the paired RLS article.
4. Add the two-tenant test: each tenant sees only its rows; ID-guessing returns nothing; cross-tenant insert, update and delete fail; no tenant set errors; the request role has `rolsuper` and `rolbypassrls` false; every table with a tenant column has forced RLS (catalog query, not a hand-kept list). Run it in CI through the real role.
5. Review every use of the service/secret key and every background job against the rules above.
6. Test a single-tenant restore: restore into a separate resource, copy back one tenant, confirm the other is absent.
7. Alert on denied cross-tenant attempts; log verified tenant and actor on security events.

## Decisions
- If a customer needs credential-level separation or a contract demands it → separate database for that tenant; keep the rest shared.
- If a policy must read another table → security definer helper in a private schema, plus tests for member and non-member.
- If a job needs all tenants → separate named least-privilege identity; otherwise loop per tenant through the constrained role.
- If a revocation must be immediate → check a membership table, not a JWT claim.
- If unsure → grill the maintainer.
