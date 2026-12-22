---
name: expose_service_securely
description: >
  Put a service on the internet safely: DNS records, a reverse proxy with
  automatic TLS certificates, narrow firewall rules, trusted forwarded headers
  and renewal monitoring. Use when publishing any web service or API.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/dns.md
  - ../../../../wiki/engineering/infrastructure/reverse_proxies_and_tls_certificates.md
  - ../../../../wiki/engineering/infrastructure/cloud_networking_and_identity.md
  - ../../../../wiki/engineering/infrastructure/kubernetes.md
external: []
---

# Expose a Service Securely

**Use this when:** a service must be reachable from the public internet, or a public service is being reviewed.

## Rules
- **Only the proxy listens publicly,** on 80 and 443. The application binds to localhost or a private subnet.
- **Firewall allows the minimum:** 80 and 443 from anywhere; SSH from a named range or not at all; databases only from the application tier. A management port is never open to `0.0.0.0/0`.
- **HTTPS only,** with HTTP redirecting to it. Offer TLS 1.2 and 1.3; TLS 1.0 and 1.1 are deprecated.
- **Certificates are automatic (ACME),** never manual. Port 80 stays reachable for HTTP-01 validation; use DNS-01 for wildcards, with a narrowly scoped DNS credential.
- **The certificate store is persistent** (Caddy's data directory, the ACME client's account and certificate folders).
- **Forwarded headers are trusted only from your own proxy.** The proxy overwrites `X-Forwarded-For`, `X-Forwarded-Proto` and `X-Forwarded-Host`; the app and any rate limiter read the client address only from there.
- **nginx:** any `proxy_set_header` inside a `location` replaces all inherited ones, so repeat every header there.
- **No CNAME beside other records,** and none at the zone apex.
- **Add a CAA record** naming the CA you use.
- **HSTS starts with a short `max-age`,** raised only after HTTPS is verified on every subdomain it covers.
- **Expiry is monitored from outside,** independent of the renewal job.
- **Do not log or echo secrets** in proxy access logs (tokens in query strings).

## Steps
1. Choose the name; create the A/AAAA record. Lower its TTL first if replacing an existing record, and wait out the old TTL.
2. Check publication: `dig +noall +answer <name> A` against the authoritative server and a public resolver.
3. Configure the proxy. Caddy: `<name> { reverse_proxy 127.0.0.1:<port> }`. nginx: a `server` block with `proxy_pass` and the headers, plus an ACME client.
4. Open 80 and 443 in the firewall; confirm nothing else is reachable from outside (scan your own address from an outside host).
5. Issue the certificate in the provider's staging environment first, then production.
6. Verify: `curl -I http://<name>` redirects; `curl -I https://<name>` returns 200; the certificate validity and chain are correct in a browser.
7. Add an expiry check (alert well before the shortest renewal window) and an uptime check from outside.
8. Test that a forged `X-Forwarded-For` from outside does not change the client address the app sees.

## Decisions
- If the cluster uses Ingress NGINX → its retirement was announced for March 2026; migrate to a maintained controller or Gateway before exposing anything new.
- If a CDN or another proxy sits in front → configure it as the only trusted proxy and pass real addresses through a header that only it can set.
- If certificates are very short-lived or the client can't renew itself → use ACME Renewal Information where the client supports it; do not renew on a fixed long interval.
- If the service has users → the proxy is not the authentication; the service still authenticates every request.
- If you need to know everything you already expose → also [audit_exposure](../../../defensive_security/network_defense/audit_exposure/SKILL.md).
- If unsure → grill the maintainer.
