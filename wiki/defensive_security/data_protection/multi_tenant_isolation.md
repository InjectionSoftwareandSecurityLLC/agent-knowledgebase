---
title: Multi-Tenant Isolation
summary: "How one customer's data is kept from another's in a shared SaaS: choosing an isolation boundary, deriving the tenant from a verified identity, and closing the side doors (caches, storage paths, background jobs, service keys, backups)."
sensitivity: public
skills:
  - ../../../skills/defensive_security/data_protection/isolate_tenants/SKILL.md
external:
  - path: ../../engineering/secure_coding/access_control_and_ssrf.md
    by: author
    summary: >
      Object-level access control and deny-by-default in application code; the
      per-request ownership check that tenant isolation builds on.
  - path: ../../engineering/infrastructure/backups_and_recovery.md
    by: author
    summary: >
      How to schedule, encrypt and test backups; this article only adds what
      changes when a backup holds several tenants.
last_verified: 2026-12-19
---

# Multi-Tenant Isolation

> **In short:** In a multi-tenant product, one bug can show every customer's data to every other customer. Put the tenant boundary where the data lives (database role and row policy, storage policy, cache key, job scope), derive the tenant from the verified session and never from the request, and test with two tenants through the same role the app really uses.

A multi-tenant application serves many customers from shared infrastructure, a shared codebase and often a shared database. OWASP's multi-tenant cheat sheet puts the cost plainly: a single vulnerability can expose all tenants' data, and a misconfiguration can leak data across tenant boundaries.[^owasp] For a small team the usual stack (one Postgres, one object store, one worker fleet, a few agents reading inbound mail) is exactly this shape, so the habits below apply from the first paying customer.

## Pick the boundary

OWASP lists four ways to separate tenants in the database and states what each one needs before it is a real boundary.[^owasp]

| Strategy | Boundary | What it needs to hold |
|---|---|---|
| Separate databases | Database and credential | Isolated credentials, network access, admin paths and backups; highest operating cost |
| Separate schemas | Namespace and database role | Disciplined grants, role separation, `search_path` handling and migrations |
| Shared tables, row level | Policy and row | Tenant ownership on every row, policy coverage, a constrained request role and negative-path tests |
| Hybrid | Varies by workload or tier | A documented, tested boundary per data class |

For a solo or small team the sensible default is shared tables with row-level security, because it keeps migrations and operations to one schema. Move one large or regulated customer to its own database when a contract or an audit asks for a credential-level boundary; that is a business decision, not a default. [Postgres row-level security](postgres_row_level_security.md) shows the shared-table pattern end to end.

## The tenant comes from the verified identity

The most common cross-tenant bug is trusting a tenant identifier the client sent: a `tenant_id` in a JSON body, an `X-Tenant-ID` header, a URL segment. OWASP's rule is "Treat client-supplied tenant identifiers as selectors only." and the next sentence says what to do instead: verify that the authenticated principal is authorized to act in the selected tenant.[^owasp] Its middleware example fails closed twice: it returns 401 when the verified claims carry no tenant, and 403 when the principal has no active membership in that tenant.[^owasp]

Three consequences follow.

- **Resolve the tenant once, early, from server-verified claims or a membership lookup,** then pass it down. Components below the entry point must not replace it with unverified input.[^owasp]
- **Opaque IDs are not authorization.** Random identifiers can reduce enumeration, but OWASP is explicit that they are not an authorization control.[^owasp]
- **In Supabase, keep authorization data where users cannot edit it.** Supabase documents that `raw_user_meta_data` can be updated by the signed-in user, while `raw_app_meta_data` cannot, so only the second is a good place for authorization data.[^sbrls] It also warns that a JWT is not always current: after removing a user from a team, the change is not reflected in `auth.jwt()` until the token is refreshed.[^sbrls] Where revocation must be immediate, check a membership table instead of trusting a claim.

Query parameterization stops injection but does not enforce isolation; tenant-scoped queries and authorization are still required.[^owasp] The per-request ownership check itself is covered in [access control and SSRF](../../engineering/secure_coding/access_control_and_ssrf.md).

## Every path to the data needs the boundary

Isolation fails at the path nobody wrapped. List every place tenant data travels, and give each the same boundary.

**Database.** Use a request role that RLS actually constrains. A superuser and any role with the `BYPASSRLS` attribute always bypass row security.[^pgrls] OWASP therefore says to connect the normal request path as a least-privileged role that is neither, and to reserve privileged connections for migrations and explicitly authorized administrative jobs.[^owasp]

**Caches.** Put the tenant in every key whose value or authorization varies by tenant, and give intentionally shared entries an explicit global namespace. Authorize the request before reading the cached value, because key separation does not replace authorization.[^owasp]

**Object storage.** OWASP's wording is "Object naming or prefixes alone are not authorization boundaries." Pair a tenant-aware key with an enforceable storage policy, validate the tenant identifier against an allowlisted format, reject absolute paths and `..` components, and authorize the exact tenant, object and operation before you upload, download, delete or sign a URL.[^owasp] When deleting, use the exact prefix `tenants/acme/` rather than `tenants/acme`, because the shorter one also matches `tenants/acme-west/`.[^owasp]

<!-- check: run -->
```python
import re

TENANT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # allowlist: slug or uuid-like, nothing else
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")   # one path component, no separators


def tenant_prefix(tenant_id: str) -> str:
    if not TENANT.fullmatch(tenant_id):
        raise ValueError("bad tenant id")
    return f"tenants/{tenant_id}/"  # trailing slash: the exact-prefix boundary


def object_key(tenant_id: str, filename: str) -> str:
    if not NAME.fullmatch(filename) or ".." in filename:
        raise ValueError("bad file name")
    return tenant_prefix(tenant_id) + filename


def cache_key(tenant_id: str, name: str, user_id: str) -> str:
    tenant_prefix(tenant_id)  # validates
    return f"tenant:{tenant_id}:{name}:{user_id}"


assert object_key("acme", "report.pdf") == "tenants/acme/report.pdf"
assert object_key("acme-west", "x.txt").startswith(tenant_prefix("acme-west"))
# The two tenants' prefixes must not match each other's keys:
assert not object_key("acme-west", "x.txt").startswith(tenant_prefix("acme"))
for bad in ("../acme-west/x", "a/b", "..", ".hidden", ""):
    try:
        object_key("acme", bad)
    except ValueError:
        continue
    raise SystemExit(f"accepted {bad!r}")
try:
    tenant_prefix("acme/../globex")
except ValueError:
    pass
else:
    raise SystemExit("accepted a traversal in the tenant id")
print("ok")
```

**Search and vector indexes.** The same logic applies to anything derived from tenant data: embeddings, search indexes and analytics tables carry the tenant on every record and are filtered or partitioned by it. This is this article's reading of the principle, not a point OWASP's multi-tenant sheet makes about a specific product.

**Supabase Storage.** Storage denies every file operation until a policy on `storage.objects` allows it, and requests made with a secret key skip every policy.[^sbstorage] A public bucket "exposes every file it holds to anyone who has the file's path, whatever policies you write."[^sbstorage] Keep tenant files in a private bucket and give each tenant a folder, as Supabase's own per-user-folder policy example does.[^sbstorage] A signed URL skips the policy check, because Storage checked the policies when it created the URL.[^sbstorage]

## Background jobs and service keys: the usual leak

Request-path code is the part teams test. Cross-tenant leaks tend to live in the code that runs without a request: nightly jobs, queue consumers, webhook handlers, the agent that reads an inbound email, an admin script. These typically run with a credential that bypasses the isolation layer. Supabase's secret key (and the legacy `service_role` key) bypasses Row Level Security, and its docs say policies never apply to it because `service_role` has the `BYPASSRLS` attribute; they limit its use to backend components such as servers, APIs with their own authorization checks, and Edge Functions.[^sbkeys]

OWASP's guidance for this case:

- A privileged job must "explicitly authorize and constrain its tenant set or cross-tenant operation because RLS will not do so."[^owasp]
- Classify asynchronous work as global, tenant-scoped or explicitly cross-tenant. A shared queue or topic is not itself a tenant-isolation boundary.[^owasp]
- For tenant-scoped work, derive the tenant from the authenticated producer and bind it to the message through trusted routing, authenticated metadata or an integrity-protected payload, not an unverified message field. The consumer re-establishes tenant context and authorizes the operation, and re-checks membership when delayed execution could make the original decision stale.[^owasp]
- Scope idempotency keys, retry state and dead-letter access by tenant when their data or effects vary by tenant.[^owasp]

For agents that act on inbound email or webhooks, the producer to authenticate is the channel, not the message text. The tenant should come from which verified mailbox, signing secret or integration received the event, then be fixed for the whole run, so that a sentence in a message cannot choose a different tenant. This is the application of OWASP's rule on message fields to agents, and is interpretation, not a quotation. [Designing agent permissions](../ai_defense/README.md) covers the agent side.

Run each job's database work through the same constrained role and set the tenant per tenant, in a loop, rather than with one privileged unscoped query. Where a job truly needs every tenant (billing, metrics), keep it as a separate, named, least-privileged identity and log what it touched.

## Backups, export and offboarding

A shared backup can hold several tenants. OWASP's guidance for single-tenant recovery is to restore into a separate resource and selectively recover the target tenant's data, to authorize the operator for that tenant, and to check tenant ownership before copying records back. It also asks for a test with two tenants: recover one, verify the other's records and objects are absent, and reject a request from an unauthorized actor.[^owasp] The restore must reapply current access and retention rules, since a backup can contain old memberships.[^owasp]

At offboarding, OWASP's order is: put the tenant in a state that rejects new operations, revoke all sessions and API keys, then delete active data, caches and objects as the retention policy allows, and keep an audit trail.[^owasp] Deletion across backups and keys is covered in [data lifecycle](data_lifecycle.md).

## Prove it with tests

Isolation that is not tested through the real role is a belief. OWASP's checks:[^owasp]

- **The authorization matrix:** for each protected table, expected cross-tenant operations are denied and expected same-tenant operations succeed.
- **Coverage discovery:** derive the tenant-scoped table list from the schema and compare it with PostgreSQL's `relrowsecurity`, `relforcerowsecurity` and `pg_policies`; fail when a new table is unclassified, has RLS off or lacks its policy. A hand-kept list drifts, because the omission that leaves RLS off a new table also leaves it out of the test.
- **The request role:** in the deployed environment, fail if the request role has `rolsuper` or `rolbypassrls`.
- **Connection reuse:** run requests for two tenants over reused connections and prove the second cannot observe the first's context.
- **Privileged test connections** can make a correct policy look broken, and a test that never uses the deployed request role can miss a bypass.

A runnable version of these tests for Postgres is in [Postgres row-level security](postgres_row_level_security.md#a-cross-tenant-test).

Monitoring completes the loop: log the verified tenant and actor on security events, and alert on denied or unexpected cross-tenant attempts, without treating authorized platform operations as violations.[^owasp] [Security logging](../detection_and_monitoring/README.md) covers the logging pipeline.

## Traps that really bite

- A `tenant_id` read from the body or a header and used as the filter.
- A background job or admin script using the service/secret key with no tenant constraint.
- A new table shipped without RLS or a policy, and absent from the tests.
- A view over a protected table that returns every row (see [the RLS article](postgres_row_level_security.md#views-and-functions)).
- Cache keys with no tenant in them, especially where user IDs collide across tenants.
- A public storage bucket for files that belong to one customer.
- Tests run as a superuser, which pass whatever the policies say.
- One backup restored over the live database to recover one customer.

## Further reading

- OWASP, *Multi-Tenant Application Security Cheat Sheet*: the checklist this article follows, including cache, queue, storage and offboarding sections.
- PostgreSQL, *Row Security Policies*: the mechanism behind the shared-table boundary.
- [Access control and SSRF](../../engineering/secure_coding/access_control_and_ssrf.md) for the object-level checks that sit above the database.

## References

[^owasp]: OWASP Cheat Sheet Series Team, *Multi-Tenant Application Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^pgrls]: PostgreSQL Global Development Group, *5.10. Row Security Policies*, PostgreSQL 19 Documentation. https://www.postgresql.org/docs/current/ddl-rowsecurity.html (accessed 2026-12-19).
[^sbrls]: Supabase, *Row Level Security*, Supabase Docs. https://supabase.com/docs/guides/database/postgres/row-level-security (accessed 2026-12-19).
[^sbstorage]: Supabase, *Control access to Storage files*, Supabase Docs. https://supabase.com/docs/guides/storage/security/access-control (accessed 2026-12-19).
[^sbkeys]: Supabase, *API keys*, Supabase Docs. https://supabase.com/docs/guides/api/api-keys (accessed 2026-12-19).
