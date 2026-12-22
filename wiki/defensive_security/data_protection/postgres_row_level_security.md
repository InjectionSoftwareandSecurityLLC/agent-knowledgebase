---
title: Postgres Row-Level Security
summary: "How PostgreSQL row security policies work, a complete tenant-isolation example with a test that proves it, and the Supabase-specific pitfalls (grants, service keys, views, storage, stale JWT claims)."
sensitivity: public
skills:
  - ../../../skills/defensive_security/data_protection/isolate_tenants/SKILL.md
external:
  - path: ../../engineering/data/postgresql.md
    by: author
    summary: >
      General PostgreSQL usage (roles, connections, indexes); this article only
      covers the row-security feature.
last_verified: 2026-12-19
---

# Postgres Row-Level Security

> **In short:** Row-level security (RLS) makes PostgreSQL itself filter every query by a policy, so a forgotten `WHERE tenant_id = ...` in application code cannot leak another customer's rows. It only works if the application connects as a role that RLS applies to, the tenant comes from a verified source, and a test proves it.

[Multi-tenant isolation](multi_tenant_isolation.md) explains why the boundary should sit in the data layer. This article is the Postgres half: what a policy is, the settings that quietly turn it off, a worked example and its test, and what changes on Supabase.

## What RLS does

By default a table has no policies, so any role with table privileges sees every row. Once row security is enabled on a table, all normal access must be allowed by a policy, and if no policy exists a default-deny policy applies: no rows are visible or can be modified.[^pg] Whole-table operations such as `TRUNCATE` and `REFERENCES` are not subject to row security.[^pg]

A policy has two expressions, and the difference matters:[^policy]

- `USING` filters **existing** rows: rows for which it returns false or null are not visible, usually without an error.
- `WITH CHECK` validates **new** rows from `INSERT` and `UPDATE`: false or null raises an error. A policy with only `USING` uses the same expression for both.[^pg]

Permissive policies (the default) combine with OR; restrictive ones combine with AND, so a restrictive policy can add a condition that every row must also meet.[^pg]

## What silently switches it off

The PostgreSQL manual lists the exceptions, and each is a common way a "protected" table turns out not to be:

- "Superusers and roles with the BYPASSRLS attribute always bypass the row security system when accessing a table."[^pg] `NOBYPASSRLS` is the default for a new role, and only a superuser or a role with `BYPASSRLS` can grant the attribute.[^role]
- Table owners "normally bypass row security as well", unless the table has `FORCE ROW LEVEL SECURITY`.[^pg] Migrations usually run as the owner, so the app must not.
- Referential integrity checks (unique keys, foreign keys) always bypass row security, which can create a covert channel: an insert that fails on a duplicate key reveals that a row exists.[^pg]
- Security-definer functions run with the privileges of their owner, so a function owned by a superuser has `BYPASSRLS` effect.[^sbrls]
- A policy that consults other tables can race with concurrent updates; the manual gives a worked example and suggests `SELECT ... FOR SHARE` in the sub-select, or a lock on the referenced table, as ways around it.[^pg]

## A worked example

A shared `projects` table, one request role, and a policy that compares each row's `tenant_id` to a setting the application sets for the transaction. The shape follows the OWASP cheat sheet's example (enable, force, one policy), with the safety details added: a `WITH CHECK`, a non-bypassing role, an explicit grant and an index.[^owasp]

<!-- check: skip: needs a PostgreSQL server -->
```sql
-- Roles: the request path connects as app_user, which has neither SUPERUSER nor BYPASSRLS.
-- (Run this setup as the owner of the tables, not as app_user.)
CREATE ROLE app_user NOLOGIN NOSUPERUSER NOBYPASSRLS;

CREATE TABLE tenants (
  id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL
);

CREATE TABLE projects (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants (id),
  name      text NOT NULL
);
CREATE INDEX projects_tenant_id_idx ON projects (tenant_id);

ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects FORCE ROW LEVEL SECURITY;

-- current_setting(..., false) raises an error when app.tenant_id was never set,
-- so a request that forgot to set a tenant fails closed instead of seeing no filter.
CREATE POLICY tenant_isolation ON projects
  FOR ALL TO app_user
  USING      (tenant_id = (SELECT current_setting('app.tenant_id')::uuid))
  WITH CHECK (tenant_id = (SELECT current_setting('app.tenant_id')::uuid));

GRANT SELECT, INSERT, UPDATE, DELETE ON projects TO app_user;
```

Points worth noticing:

- `app_user` is created `NOSUPERUSER NOBYPASSRLS`; the application's login role is made a member of it and switches with `SET LOCAL ROLE app_user`, or connects as it directly. The table owner runs migrations.
- `FORCE ROW LEVEL SECURITY` makes the policy apply to the owner too, but still not to a superuser or `BYPASSRLS` role.[^owasp]
- `current_setting('app.tenant_id')` has no `missing_ok` argument, so a missing setting is an error, not NULL. OWASP calls this a deliberate fail-closed choice.[^owasp] Wrapping it in `(SELECT ...)` lets the planner evaluate it once per statement instead of per row; Supabase documents the same trick for `auth.uid()`.[^sbrls]
- The tenant index matters: Supabase's performance advice is to index the columns policies filter on.[^sbrls]

## Setting the tenant per transaction

A plain `SET` lasts until the session ends, while `SET LOCAL` lasts only for the current transaction. A connection pool that reuses a session without resetting it can therefore hand the next request the previous tenant.[^owasp] OWASP's pattern is to open a transaction, call `set_config('app.current_tenant', tenant_id, true)` (the `true` makes it transaction-local), run the queries in the same transaction, and commit or roll back before the connection returns to the pool.[^owasp] Re-establish the tenant for every transaction and never assume a borrowed connection is clean.

Where the value comes from is the other half: the verified session, never the request body ([see the tenant rule](multi_tenant_isolation.md#the-tenant-comes-from-the-verified-identity)). A pooler in transaction mode is compatible with this pattern precisely because the setting never outlives the transaction.

One detail to expect: after a transaction that used `set_config(..., true)`, the setting reads back as an empty string on that session rather than as unset, so the `::uuid` cast fails with an error instead of the unrecognized-parameter error. Either way the query errors, which is the point.

## A cross-tenant test

Test through the same role and connection path the application uses; a privileged connection can make a correct policy look broken.[^owasp] The test below seeds two tenants as the owner, then runs each probe as `app_user` with the tenant set locally. It checks each tenant's view, an ID-guessing read, cross-tenant writes, fail-closed behaviour when no tenant is set, the request role's attributes, and a coverage query that finds tenant tables without forced RLS.

<!-- check: skip: needs a PostgreSQL server and psycopg2 -->
```python
"""Cross-tenant test for the projects table: run it against a throwaway database that has the schema applied."""
import os

import psycopg2
import psycopg2.errors as pgerr

conn = psycopg2.connect(os.environ["TEST_DATABASE_URL"])  # owner/superuser: used only to seed data
conn.autocommit = True
cur = conn.cursor()

cur.execute("INSERT INTO tenants (name) VALUES ('acme'), ('globex') RETURNING id")
acme, globex = (row[0] for row in cur.fetchall())
cur.execute(
    "INSERT INTO projects (tenant_id, name) VALUES (%s, 'acme-plan'), (%s, 'globex-plan') RETURNING id",
    (acme, globex),
)
acme_row, globex_row = (row[0] for row in cur.fetchall())


def as_tenant(tenant_id, sql, params=()):
    """Run one statement as the app does: own transaction, request role, tenant set locally."""
    cur.execute("BEGIN")
    try:
        cur.execute("SET LOCAL ROLE app_user")
        if tenant_id is not None:
            cur.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
        cur.execute(sql, params)
        result = cur.fetchall() if cur.description else cur.rowcount
        cur.execute("COMMIT")
        return result
    except Exception:
        cur.execute("ROLLBACK")
        raise


def test_each_tenant_sees_only_its_rows():
    assert [r[0] for r in as_tenant(acme, "SELECT name FROM projects")] == ["acme-plan"]
    assert [r[0] for r in as_tenant(globex, "SELECT name FROM projects")] == ["globex-plan"]


def test_guessing_another_tenants_id_returns_nothing():
    assert as_tenant(acme, "SELECT * FROM projects WHERE id = %s", (globex_row,)) == []


def test_cross_tenant_writes_are_denied():
    assert as_tenant(acme, "UPDATE projects SET name = 'x' WHERE id = %s", (globex_row,)) == 0
    assert as_tenant(acme, "DELETE FROM projects WHERE id = %s", (globex_row,)) == 0
    try:
        as_tenant(acme, "INSERT INTO projects (tenant_id, name) VALUES (%s, 'planted')", (globex,))
    except pgerr.InsufficientPrivilege:
        pass
    else:
        raise AssertionError("cross-tenant INSERT was allowed")


def test_missing_tenant_fails_closed_and_does_not_leak_to_the_next_transaction():
    as_tenant(acme, "SELECT 1")  # a transaction that did set a tenant
    try:
        as_tenant(None, "SELECT * FROM projects")
    except (pgerr.UndefinedObject, pgerr.InvalidTextRepresentation):
        pass
    else:
        raise AssertionError("a query ran with no tenant set")


def test_request_role_cannot_bypass_rls():
    cur.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'app_user'")
    assert cur.fetchone() == (False, False)


def test_every_table_with_a_tenant_id_has_forced_rls():
    cur.execute(
        """
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id' AND NOT a.attisdropped
        WHERE n.nspname = 'public' AND c.relkind = 'r'
          AND NOT (c.relrowsecurity AND c.relforcerowsecurity)
        """
    )
    assert cur.fetchall() == []
```

The coverage test follows OWASP's advice to derive the table list from the catalog (`pg_class.relrowsecurity` and `relforcerowsecurity`) instead of a hand-kept list that drifts.[^owasp] Run it in CI against a database built from your migrations, and run a check that `app_user` is not a superuser or `BYPASSRLS` role against the deployed environment too.

The same assertions can live in the database as pgTAP tests, which Supabase's CLI runs with `supabase test db`.[^sbtest] Supabase's own checklist for every exposed table is: enable RLS and set grants, write a policy per operation, add a test file that asserts allow and deny for select, insert, update and delete for each client role, and run the suite; until it passes, you do not know whether the policies do what you intended.[^sbrls]

<!-- check: skip: needs PostgreSQL with the pgTAP extension -->
```sql
begin;
select plan(4);

-- Seed as the owner, then act as the request role.
insert into tenants (id, name) values
  ('00000000-0000-0000-0000-00000000000a', 'acme'),
  ('00000000-0000-0000-0000-00000000000b', 'globex');
insert into projects (tenant_id, name) values
  ('00000000-0000-0000-0000-00000000000a', 'acme-plan'),
  ('00000000-0000-0000-0000-00000000000b', 'globex-plan');

set local role app_user;
select set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000a', true);

select results_eq(
  $$ select name from projects $$,
  $$ values ('acme-plan') $$,
  'acme sees only its own projects');

select is_empty(
  $$ select 1 from projects where name = 'globex-plan' $$,
  'acme cannot read globex rows by name');

select throws_ok(
  $$ insert into projects (tenant_id, name)
     values ('00000000-0000-0000-0000-00000000000b', 'planted') $$,
  '42501', null,
  'acme cannot insert a row for globex');

select results_eq(
  $$ update projects set name = 'x'
     where tenant_id = '00000000-0000-0000-0000-00000000000b' returning 1 $$,
  $$ select 1 where false $$,
  'acme updates zero globex rows');

reset role;
select * from finish();
rollback;
```

## On Supabase

Supabase exposes Postgres through an API that maps each request to a database role, so the choices above look different.

**Roles, grants and policies are two checks.** Postgres checks grants first, then policies: grants decide whether a role may run an operation on the table at all, and policies decide which rows it applies to.[^sbrls] On existing projects a new table in `public` starts with every privilege granted to `anon`, `authenticated` and `service_role`, and "Adding policies doesn't take those grants back."[^sbrls] Revoke what the app does not need, and put grants and RLS in the same migration.

**The key that bypasses everything.** Policies never apply to a secret key, because `service_role` has the `BYPASSRLS` attribute.[^sbkeys] Write policies for `anon` and `authenticated`, keep the secret key on servers you control, and treat every code path that uses it as needing its own tenant check ([background jobs](multi_tenant_isolation.md#background-jobs-and-service-keys-the-usual-leak)). Supabase also states it is deprecating the `anon` and `service_role` keys in early 2027 in favour of publishable (`sb_publishable_...`) and secret (`sb_secret_...`) keys; the secret key bypasses RLS in the same way.[^sbkeys]

**A tenant policy from membership.** Rather than carry the tenant in a request field, join through a membership table keyed on the signed-in user:

<!-- check: skip: needs Supabase (auth schema and auth.uid()) -->
```sql
create table public.memberships (
  tenant_id uuid not null references public.tenants (id) on delete cascade,
  user_id   uuid not null references auth.users (id)   on delete cascade,
  primary key (tenant_id, user_id)
);
-- The primary key leads with tenant_id, so user_id needs its own index.
create index memberships_user_id_idx on public.memberships (user_id);

alter table public.memberships enable row level security;
revoke all on table public.memberships from anon, authenticated;
grant select on table public.memberships to authenticated;
create policy "users read their own memberships" on public.memberships
  for select to authenticated
  using (user_id = (select auth.uid()));

alter table public.projects enable row level security;
revoke all on table public.projects from anon, authenticated;
grant select, insert, update, delete on table public.projects to authenticated;
create policy "members use their tenants' projects" on public.projects
  for all to authenticated
  using      (tenant_id in (select tenant_id from public.memberships
                            where user_id = (select auth.uid())))
  with check (tenant_id in (select tenant_id from public.memberships
                            where user_id = (select auth.uid())));
```

Supabase notes that a column counts as indexed only when it comes first in a btree index, so a membership table keyed on `(team_id, user_id)` has no index on `user_id`; the extra index above is that point.[^sbrls] Role-specific write policies (an admin may delete, a viewer may not) are an extension of the same shape, and the membership role belongs in the policy, not in a claim the user can edit.

**Claims.** `raw_user_meta_data` "can be updated by the authenticated user" through the client, so it is not a place for authorization data; `raw_app_meta_data` cannot be updated by the user.[^sbrls] A JWT can be stale: removing a user from a team is not reflected in `auth.jwt()` until the token refreshes.[^sbrls] Membership-table policies avoid both problems at the price of one indexed lookup.

**Storage** has its own policies on `storage.objects`; see [multi-tenant isolation](multi_tenant_isolation.md#every-path-to-the-data-needs-the-boundary) for the bucket and signed-URL rules.[^sbstorage]

## Views and functions

"Views bypass RLS by default because they are usually created with the postgres user."[^sbrls] A view over a protected table hands out every row its policies were meant to withhold. From Postgres 15 a view can be created with `security_invoker = true`, which makes the base tables be checked against the privileges of the user querying the view instead of its owner.[^view] On older versions, revoke access from the client roles or keep the view in an unexposed schema.[^sbrls]

<!-- check: skip: needs a PostgreSQL server -->
```sql
create view project_names
  with (security_invoker = true)
  as select id, tenant_id, name from projects;
grant select on project_names to app_user;
```

Against the example schema, a plain view owned by a superuser returned both tenants' rows to `app_user`, and the `security_invoker` view returned only the caller's. Functions have the matching trap: a `SECURITY DEFINER` function runs as its owner, so one owned by a superuser behaves like a `BYPASSRLS` role. Supabase's advice is to use one when a policy must read another table, to set `search_path = ''` on every such function and schema-qualify the names inside it, and never to create one in an exposed schema, because it is callable over the Data API with its creator's privileges.[^sbrls]

## Limits

- RLS is a last line of defence, not the only one. OWASP calls ORM-level filtering defence in depth and database policies and constrained roles the final boundary where the architecture supports them.[^owasp]
- It does not stop a stolen service credential, a superuser connection, or a bug that runs privileged SQL on behalf of a user.
- Policies that read other tables cost performance and can race; keep the common case a comparison of columns in the row itself, which the manual calls the simplest and best-performing case.[^pg]
- A backup taken through row security could silently omit rows. Setting `row_security` to off does not bypass it; it makes any query that a policy would filter raise an error instead.[^pg] Take backups with a role that is meant to see everything.

## Traps that really bite

- Connecting the app as the table owner or a superuser, then wondering why policies "do nothing".
- `ENABLE` without any policy: the table returns nothing and someone "fixes" it by connecting as `postgres`.
- A policy without `WITH CHECK` on insert and update paths where the default is wrong for the case.
- A new table with no RLS, because the test list was written by hand.
- A view or `SECURITY DEFINER` function that returns more than the policy would.
- `SET app.tenant_id` outside a transaction on a pooled connection.
- An `anon` policy of `using (true)`, which grants every unauthenticated visitor read access to every row the role can already reach through grants.[^sbrls]

## Further reading

- PostgreSQL, *Row Security Policies* and *CREATE POLICY*: the authoritative semantics, with the passwd-file example and the race-condition discussion.
- Supabase, *Row Level Security*: grants, helper functions, views, performance and the testing checklist.
- [Multi-tenant isolation](multi_tenant_isolation.md) for the parts RLS does not cover.

## References

[^pg]: PostgreSQL Global Development Group, *5.10. Row Security Policies*, PostgreSQL 19 Documentation. https://www.postgresql.org/docs/current/ddl-rowsecurity.html (accessed 2026-12-19).
[^policy]: PostgreSQL Global Development Group, *CREATE POLICY*, PostgreSQL 19 Documentation. https://www.postgresql.org/docs/current/sql-createpolicy.html (accessed 2026-12-19).
[^role]: PostgreSQL Global Development Group, *CREATE ROLE*, PostgreSQL 19 Documentation. https://www.postgresql.org/docs/current/sql-createrole.html (accessed 2026-12-19).
[^view]: PostgreSQL Global Development Group, *CREATE VIEW*, PostgreSQL 19 Documentation. https://www.postgresql.org/docs/current/sql-createview.html (accessed 2026-12-19).
[^owasp]: OWASP Cheat Sheet Series Team, *Multi-Tenant Application Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^sbrls]: Supabase, *Row Level Security*, Supabase Docs. https://supabase.com/docs/guides/database/postgres/row-level-security (accessed 2026-12-19).
[^sbkeys]: Supabase, *API keys*, Supabase Docs. https://supabase.com/docs/guides/api/api-keys (accessed 2026-12-19).
[^sbstorage]: Supabase, *Control access to Storage files*, Supabase Docs. https://supabase.com/docs/guides/storage/security/access-control (accessed 2026-12-19).
[^sbtest]: Supabase, *Testing Your Database*, Supabase Docs. https://supabase.com/docs/guides/database/testing (accessed 2026-12-19).
