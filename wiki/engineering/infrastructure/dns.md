---
title: DNS
summary: How a name becomes an address, who answers at each step, what TTLs and negative caching mean for changes, and the record-type rules that cause real outages.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/expose_service_securely/SKILL.md
external: []
last_verified: 2026-12-11
---

# DNS

> **In short:** DNS is a distributed, cached database of resource records. Your program asks a stub resolver, which asks a recursive resolver, which walks down to the authoritative servers for the zone. Every answer can be cached for its TTL, and a missing name can be cached too, so DNS changes are never instant and you plan them around the TTL.

## Who answers

Three roles show up in every incident. An **authoritative server** knows the content of a zone, the part of the name space it is responsible for.[^rfc1034] A **recursive resolver** does the resolution work on behalf of clients, following referrals from server to server. A **stub resolver** cannot perform all resolution itself and generally depends on a recursive resolver to do it.[^rfc9499] Your application's library is a stub; the recursive resolver is usually your cloud network's or your provider's. The records you edit live at the authoritative servers, which is typically your DNS host or registrar.

## Records you use

| Type | Holds |
|---|---|
| A / AAAA | An IPv4 / IPv6 address for a name |
| CNAME | The canonical name that this name is an alias of[^rfc1034] |
| NS | The authoritative name servers for a zone[^rfc1034] |
| MX | A mail exchanger and a preference value; lower is preferred[^rfc1034] |
| TXT | Free text, used for domain-ownership and mail-policy proofs |
| CAA | Which certificate authorities may issue for the name; see [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md) |

Records with the same name and type form a set, and the TTLs of all records in a set must be the same.[^rfc2181]

## The CNAME rule

A CNAME record is not allowed to coexist with any other data at its name: if `www.example.com` is an alias, it cannot also have an MX, an A or even a TXT record.[^rfc1912] RFC 1034 gives the reason: it ensures the data for a canonical name and its aliases cannot differ.[^rfc1034] The practical trap is the zone apex. The apex of a zone carries its NS records, so a CNAME there would coexist with other data, and RFC 1912 specifically warns against combining CNAMEs and NS records.[^rfc1912] Providers that offer an "alias" or "flattened CNAME" at the apex do something non-standard on their side, so check what yours returns. That last point is a judgement based on the rule, not a documented behaviour of any provider.

## TTLs and caching

A TTL is the maximum time a record may be cached before the source should be consulted again. It is a maximum because a cache operator may shorten it, for example under a policy against long TTLs.[^rfc9499] Consequences:

- **A change takes up to the old TTL to be seen everywhere.** If a record has a one-day TTL, some resolvers may serve the old value for a day after you change it.
- **Plan a move.** Lower the TTL well ahead (at least the old TTL before the change), make the change, check, then raise it again. This is a procedure that follows from the definition, not a quoted rule.
- **Missing names are cached too.** A negative answer is cached for a time taken from the minimum of the SOA record's MINIMUM field and the SOA record's own TTL.[^rfc2308] So if something looked up a hostname before you created it, that resolver may keep answering "does not exist" until the negative TTL expires.

RFC 1912 offers a sense of scale for stable data: records that are referenced often and rarely change can have long TTLs (one to two weeks, for things like the A and MX records of mail hosts and the NS records of a zone).[^rfc1912] For records behind a failover or a migration, short TTLs trade extra query load for faster change.

## Looking at DNS

`dig` asks one server directly. Ask the authoritative server to see what you published, and a recursive resolver to see what clients see:

```bash
dig +noall +answer example.com A
dig +noall +answer example.com NS
dig +noall +answer @ns1.example.com www.example.com A
dig +noall +comments +authority nonexistent.example.com
```

Comparing the third answer, from the authoritative server, with the first, from your resolver, tells you whether you have a publishing problem or a caching one. The last command returns the SOA in the authority section, which is where a negative answer's TTL comes from.[^rfc2308]

## What bites

- **Expecting an instant change.** The old value lives until its TTL runs out.
- **A CNAME next to other records**, most often at the apex or alongside the MX.
- **Hostnames in config instead of re-resolving.** Some long-lived clients resolve once at start-up and cache the address indefinitely. When a service's address changes, they keep using the old one; a restart or a connection pool refresh fixes it. This is a common pattern worth testing in your own clients, not a documented guarantee.
- **Dangling records** (a judgement, not a quoted rule). A name that still points at an address you released is a name someone else can end up serving. Remove records when you remove the resource.
- **Registrar and DNS host confusion.** The NS records at the registrar decide who is authoritative; editing records at a provider that is not authoritative changes nothing.

For how DNS names are used by load balancers and cloud networks, see [cloud networking and identity](cloud_networking_and_identity.md).

**Defending it in operation:** [Attack Surface Management](../../defensive_security/network_defense/attack_surface_management.md) (Defensive Security).

## References

[^rfc1034]: P. Mockapetris, *RFC 1034: Domain Names - Concepts and Facilities*, IETF, 1987. https://www.rfc-editor.org/rfc/rfc1034.txt (accessed 2026-12-11).
[^rfc9499]: P. Hoffman and K. Fujiwara, *RFC 9499: DNS Terminology*, IETF, 2024. https://www.rfc-editor.org/rfc/rfc9499.txt (accessed 2026-12-11).
[^rfc2181]: R. Elz and R. Bush, *RFC 2181: Clarifications to the DNS Specification*, IETF, 1997. https://www.rfc-editor.org/rfc/rfc2181.txt (accessed 2026-12-11).
[^rfc1912]: D. Barr, *RFC 1912: Common DNS Operational and Configuration Errors*, IETF, 1996. https://www.rfc-editor.org/rfc/rfc1912.txt (accessed 2026-12-11).
[^rfc2308]: M. Andrews, *RFC 2308: Negative Caching of DNS Queries (DNS NCACHE)*, IETF, 1998. https://www.rfc-editor.org/rfc/rfc2308.txt (accessed 2026-12-11).
