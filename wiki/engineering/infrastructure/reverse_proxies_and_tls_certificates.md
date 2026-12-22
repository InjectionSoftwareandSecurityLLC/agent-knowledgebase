---
title: Reverse Proxies and TLS Certificates
summary: What a reverse proxy does in front of an application, how automatic certificate issuance works and how it is changing, and the header, redirect and renewal mistakes that cause outages.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/expose_service_securely/SKILL.md
  - ../../../skills/engineering/infrastructure/deploy_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Reverse Proxies and TLS Certificates

> **In short:** A reverse proxy sits in front of your application, ends TLS, and forwards requests to it. Let it obtain and renew certificates automatically through ACME, keep the application on a private address, and make sure the app sees the real client and scheme through headers the proxy sets and the app trusts only from the proxy. Certificates are getting shorter-lived, so manual renewal is the wrong plan.

## What the proxy is for

An application server listening on a high port, on localhost or a private network, is simple to run and easy to restart. The proxy in front of it holds what you want in one place: the public ports 80 and 443, the certificates, redirects from HTTP to HTTPS, and routing of several hostnames to several backends. The application then needs no TLS code at all. Two widely used proxies are Caddy and nginx; their approaches differ mostly in how much they do for you.

```text
example.com {
    reverse_proxy 127.0.0.1:8080
}
```

That Caddyfile is a complete site. For a public domain name, Caddy provisions TLS certificates and keeps them renewed, and it redirects HTTP to HTTPS on its own.[^caddy] The conditions are those of any production site: the domain's A or AAAA records point to the server, ports 80 and 443 are open externally and Caddy can bind to them, and its data directory is writable and persistent.[^caddy] That last condition matters because the certificates and account state live there; a container that loses it on every restart would have to obtain certificates again each time, which is a judgement about how rate limits will then bite.

The nginx equivalent is explicit, and obtaining certificates is a separate job done by an ACME client:

```nginx
server {
    listen 443 ssl;
    server_name example.com;
    ssl_certificate     /etc/ssl/example.com/fullchain.pem;
    ssl_certificate_key /etc/ssl/example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host              $host;
        proxy_set_header X-Forwarded-For   $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Headers: the app sees the proxy, not the client

Behind a proxy, the connection the application sees comes from the proxy. Real client address and scheme arrive in headers. nginx's defaults are `Host $proxy_host` and `Connection close`, and the `Host` and `Connection` headers from the original request are not passed unless you set them, as in the example.[^nginx] Two traps follow from nginx's rules. `proxy_set_header` directives are inherited from the previous level only if there are none defined on the current level, so adding one header inside a `location` silently drops the ones set at `server` level.[^nginx] And a header like `X-Forwarded-For` can be forged by any client unless something overwrites it.

Caddy by default passes the incoming headers, including `Host`, through, with three exceptions: it sets or augments `X-Forwarded-For`, and sets `X-Forwarded-Proto` and `X-Forwarded-Host`. It ignores incoming values of the X-Forwarded headers by default, to prevent spoofing, and when another proxy such as a CDN sits in front you configure `trusted_proxies` with the address ranges whose values may be trusted.[^caddyproxy] The rule for your application is the same under either proxy: believe forwarded headers only on connections that come from your own proxy. Otherwise a client can claim any address, and an IP-based rate limit or allow-list (see [rate limiting and load shedding](../backend/rate_limiting_and_load_shedding.md)) is defeated.

## Certificates and ACME

ACME, defined in RFC 8555, is a protocol that a certificate authority and an applicant use to automate domain verification and certificate issuance.[^rfc8555] Let's Encrypt offers challenge types with different trade-offs:

| Challenge | Proves control by | Notes |
|---|---|---|
| HTTP-01 | Serving a token over HTTP on port 80 | Easy to automate and works with off-the-shelf servers, but cannot issue wildcard certificates and needs the file on every server behind the name[^challenge] |
| DNS-01 | Publishing a DNS TXT record | Needed for wildcard certificates; it makes sense when your DNS provider has an API you can use for automation[^challenge] |

HTTP-01 can only be done on port 80, because the ACME standard does not allow clients to choose arbitrary ports.[^challenge] That is why a firewall that closes port 80 breaks renewal even though the site itself is served only on 443. A DNS-01 setup means a DNS credential somewhere. Let's Encrypt warns that full DNS API credentials on a web server greatly increase the impact of a compromise, and says the best practice is narrowly scoped credentials or validating from a separate server and copying the certificates over.[^challenge]

While you develop or test a client, use the staging environment rather than production, to avoid hitting rate limits.[^limits]

## Shorter lifetimes

Let's Encrypt announced in December 2025 that it is reducing certificate validity from 90 days to 45 days by 2028, following the CA/Browser Forum Baseline Requirements, with a default-profile change to 64-day certificates on 10 February 2027 and opt-in `tlsserver` (45-day) and `shortlived` (6-day) profiles.[^shorter] The same announcement says that a client renewing at a hardcoded interval of 60 days will no longer be sufficient, and it recommends ACME Renewal Information (ARI), or renewing at roughly two thirds of the current certificate's lifetime.[^shorter] It also says manual renewal is not recommended because it will have to be done more often.[^shorter] The consequence for operations is to monitor expiry from outside (see [observability](observability.md)) instead of trusting the renewal job to be working.

## TLS versions and HSTS

TLS 1.0 and 1.1 are formally deprecated; TLS 1.2 became the recommended version for IETF protocols in 2008 and was obsoleted by 1.3 in 2018.[^rfc8996] A new deployment should offer 1.2 and 1.3 only. HSTS lets a site declare, with the `Strict-Transport-Security` response header, that it is accessible only over secure connections.[^rfc6797] Turn it on once HTTPS works everywhere on the name, and start with a short `max-age`: browsers remember the policy for the whole period, so a long lifetime set too early turns an HTTPS misconfiguration into an outage you cannot quickly undo. That is a judgement from how the policy is stored.

## CAA records

A CAA DNS record names the certificate authorities permitted to issue for a domain (RFC 8659).[^rfc8659] It is a cheap guard against issuance by a CA you never use; see [DNS](dns.md) for how records are published.

## What bites

- **Closing port 80** and breaking HTTP-01 renewal.
- **Losing the certificate store** on a redeploy and tripping rate limits.
- **Trusting `X-Forwarded-For` from anyone.**
- **Overriding one proxy header** in nginx and losing the rest.
- **Exposing the backend port** as well as the proxy. Bind the application to localhost or a private network and let only the proxy listen publicly; Kubernetes users should note the Ingress NGINX retirement described in [Kubernetes](kubernetes.md).
- **A renewal that fails silently** until the certificate expires.

**Defending it in operation:** [Attack Surface Management](../../defensive_security/network_defense/attack_surface_management.md) (Defensive Security).

## References

[^caddy]: Caddy project, *Automatic HTTPS*, Caddy Documentation. https://caddyserver.com/docs/automatic-https (accessed 2026-12-11).
[^caddyproxy]: Caddy project, *reverse_proxy*, Caddy Documentation. https://caddyserver.com/docs/caddyfile/directives/reverse_proxy (accessed 2026-12-11).
[^nginx]: nginx project, *Module ngx_http_proxy_module*, nginx documentation. https://nginx.org/en/docs/http/ngx_http_proxy_module.html (accessed 2026-12-11).
[^rfc8555]: R. Barnes, J. Hoffman-Andrews, D. McCarney and J. Kasten, *RFC 8555: Automatic Certificate Management Environment (ACME)*, IETF, 2019. https://www.rfc-editor.org/rfc/rfc8555.txt (accessed 2026-12-11).
[^challenge]: Let's Encrypt, *Challenge Types*. https://letsencrypt.org/docs/challenge-types/ (accessed 2026-12-11).
[^limits]: Let's Encrypt, *Rate Limits*. https://letsencrypt.org/docs/rate-limits/ (accessed 2026-12-11).
[^shorter]: Matthew McPherrin, *Decreasing Certificate Lifetimes to 45 Days*, Let's Encrypt, 2025. https://letsencrypt.org/2025/12/02/from-90-to-45 (accessed 2026-12-11).
[^rfc8996]: K. Moriarty and S. Farrell, *RFC 8996: Deprecating TLS 1.0 and TLS 1.1*, IETF, 2021. https://www.rfc-editor.org/rfc/rfc8996.txt (accessed 2026-12-11).
[^rfc6797]: J. Hodges, C. Jackson and A. Barth, *RFC 6797: HTTP Strict Transport Security (HSTS)*, IETF, 2012. https://www.rfc-editor.org/rfc/rfc6797.txt (accessed 2026-12-11).
[^rfc8659]: P. Hallam-Baker, R. Stradling and J. Hoffman-Andrews, *RFC 8659: DNS Certification Authority Authorization (CAA) Resource Record*, IETF, 2019. https://www.rfc-editor.org/rfc/rfc8659.txt (accessed 2026-12-11).
