---
name: protect_web_edge
description: >
  Harden the HTTP/HTTPS edge in front of a web app or API: reverse proxy with
  TLS, rate limiting, CrowdSec or fail2ban for abusive IPs, a WAF with the
  OWASP Core Rule Set (ModSecurity v3 or Coraza), or a managed edge (Cloudflare,
  AWS WAF and Shield), plus safe false-positive tuning. Use when exposing or
  reviewing any public web service or API.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/network_defense/web_application_firewalls.md
external:
  - path: ../../../engineering/infrastructure/expose_service_securely/SKILL.md
    by: author
    summary: >
      Base reverse-proxy, DNS, ACME TLS, and forwarded-header setup that this
      skill hardens with rate limiting, IP banning, and WAF rules.
---

# Protect the Web Edge

**Use this when:** placing a web app, API, or self-hosted dashboard behind a public endpoint, or reviewing an existing HTTP/HTTPS edge. Scope: Linux VPS / Docker reverse proxies and common cloud edges (Cloudflare, AWS).

## Rules
- Put a reverse proxy in front of every public app; never expose the application server directly ([expose_service_securely](../../../engineering/infrastructure/expose_service_securely/SKILL.md)).
- Overwrite `X-Forwarded-For` and `X-Forwarded-Proto` at the outermost trusted proxy; never rate-limit on unverified client headers.
- Rate-limit login, password-reset, OTP, search, and expensive API routes before turning on a WAF.
- Start any WAF rule set (OWASP CRS) in `DetectionOnly` mode at Paranoia Level 1; tune narrow per-URI/per-parameter exclusions before switching to blocking.
- Never disable a WAF rule globally to silence one noisy endpoint.
- If using a managed CDN/WAF (Cloudflare, CloudFront), lock origin firewall rules to the provider's IP ranges or authenticated origin pulls so callers cannot bypass the edge.
- Ship WAF, rate-limit, and ban logs to central monitoring ([security_logging](../../detection_and_monitoring/security_logging/SKILL.md)); check CrowdSec data-sharing settings if attacker IP telemetry must stay local.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Reverse proxy with TLS | Caddy | nginx, Traefik | Free, OSS (Apache-2.0 / BSD-2-Clause / MIT); Caddy auto-renews ACME TLS; nginx needs Certbot/ACME client |
| Self-hosted WAF engine | OWASP ModSecurity v3 (on nginx) or OWASP Coraza (Go / Caddy) | BunkerWeb (all-in-one nginx + ModSecurity/CRS) | Free, OSS (Apache-2.0 / AGPL-3.0); ModSecurity actively maintained under OWASP; `coraza-caddy` seeks a maintainer |
| WAF rule set | OWASP Core Rule Set (CRS) v4 | Vendor managed rulesets | Free, Apache-2.0; pair with ModSecurity or Coraza |
| Abusive IP banning & rate limiting | CrowdSec + proxy rate limits (`limit_req`) | fail2ban (local-only) | Free, OSS (MIT / GPL-2.0); CrowdSec shares attacker IP metadata with Central API unless disabled; fail2ban is strictly local |
| Managed edge / DDoS absorption | Cloudflare (Free plan) | AWS WAF + AWS Shield Standard (ALB / CloudFront) | Cloudflare Free: unmetered DDoS, 1 rate-limit rule, Free Managed Ruleset (Pro+ for full OWASP CRS); AWS Shield Standard free, AWS WAF pay-per-use; TLS terminates at CDN |

## Steps
1. Configure the reverse proxy with automatic TLS, HTTP-to-HTTPS redirect, and trusted header overwriting ([expose_service_securely](../../../engineering/infrastructure/expose_service_securely/SKILL.md)).
2. Add proxy rate limiting on auth, search, and API endpoints (for example nginx `limit_req_zone` / `limit_req`), and verify with burst requests that 429/503 triggers using the real client IP.
3. Deploy `CrowdSec` (or `fail2ban` if zero outbound telemetry is required) against proxy access/error logs and SSH logs, wired to a firewall or proxy bouncer.
4. Enable OWASP CRS v4 on ModSecurity v3 or Coraza in `DetectionOnly` at Paranoia Level 1 (`tx.paranoia_level=1`).
5. Collect 7–14 days of audit logs; inspect matched rule IDs, URIs, and matched variables, and write targeted `SecRuleRemoveById` / `SecRuleUpdateTargetById` exclusions for legitimate traffic.
6. Switch the WAF to blocking mode (`SecRuleEngine On`) and verify clean traffic plus a test block against an obvious probe (for example `?test=<script>alert(1)</script>`).
7. If behind Cloudflare or AWS CloudFront + WAF, restrict origin ingress on 80/443 to the CDN's published ranges or mTLS origin pull, and verify direct origin IP access times out ([audit_exposure](../audit_exposure/SKILL.md)).

## Decisions
- If the app handles high-value user data and you have tuning time → test Paranoia Level 2 in executing mode before enforcing it.
- If volumetric DDoS or credential-stuffing traffic saturates a single VPS → put Cloudflare (or CloudFront + AWS WAF + Shield) in front of a locked-down origin.
- If strict confidentiality forbids third-party TLS termination or IP-telemetry sharing → self-host nginx/Caddy + ModSecurity/CRS + `fail2ban` (or CrowdSec with Central API disabled).
- If unsure → grill the maintainer.
