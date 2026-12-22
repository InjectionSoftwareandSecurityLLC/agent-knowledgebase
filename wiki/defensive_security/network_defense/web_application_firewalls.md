---
title: Web Application Firewalls and Edge Protection
summary: "What sits in front of a web app or API: reverse proxies, WAF engines (ModSecurity under OWASP, Coraza) with the OWASP Core Rule Set, rate limiting, CrowdSec vs. fail2ban, managed edges (Cloudflare, AWS WAF and Shield), tuning paranoia levels, and tool maturity as of 2026-12."
sensitivity: public
skills:
  - ../../../skills/defensive_security/network_defense/protect_web_edge/SKILL.md
external:
  - path: ../../engineering/infrastructure/reverse_proxies_and_tls_certificates.md
    by: author
    summary: >
      How reverse proxies terminate TLS, manage ACME certificates and set
      trusted forwarded headers; this article covers the security controls at
      that edge.
last_verified: 2026-12-21
---

# Web Application Firewalls and Edge Protection

> **In short:** Put a maintained reverse proxy in front of every web app, rate-limit abusive endpoints, ban repeat scanners with CrowdSec or fail2ban, and add a WAF running the OWASP Core Rule Set (in detection mode first) or a managed edge like Cloudflare or AWS WAF when public traffic or compliance requires it. A WAF buys time and cuts noise; it never replaces fixing the application.

Anything reachable on ports 80 and 443 receives automated probing within minutes of DNS publication. Edge protection does not replace input validation or authentication in application code, which belong in secure coding, nor does it replace TLS and proxy hygiene ([reverse proxies and TLS certificates](../../engineering/infrastructure/reverse_proxies_and_tls_certificates.md)). Its job is to absorb volumetric floods, throttle brute-force and scraping traffic, and block common HTTP exploit payloads before they reach the application runtime.

## Layers at the web edge

A small-team web edge usually combines four layers, though a managed CDN collapses several into one service:

1. **Reverse proxy and TLS termination.** Handles HTTPS, normalizes malformed HTTP, strips untrusted `X-Forwarded-*` headers, and forwards only expected hostnames and paths to loopback or private-subnet app servers ([network segmentation](network_segmentation.md)). Caddy, nginx, and Traefik are the standard self-hosted choices; Caddy terminates TLS automatically with Let's Encrypt or ZeroSSL by default.[^caddy-readme]
2. **Rate limiting and connection caps.** Stops credential stuffing, expensive search abuse, and simple floods at the proxy before requests hit the database. For example, nginx's `ngx_http_limit_req_module` limits request rates per key such as client IP using the "leaky bucket" method.[^nginx-limit]
3. **Behavioral IP banning.** Reads proxy and auth logs to block repeat offenders at the firewall or proxy. `fail2ban` acts locally from regexes on log files;[^f2b-readme] CrowdSec pairs local log parsing with an AppSec WAF component built on Coraza and an optional shared IP reputation list.[^crowdsec-readme]
4. **Web Application Firewall (WAF).** Inspects HTTP headers, paths, parameters, and bodies against attack signatures such as the OWASP Core Rule Set (CRS), which targets broad categories like SQL injection, cross-site scripting, and protocol violations.[^crs-readme]

## Self-hosted WAF engines and rulesets

**OWASP Core Rule Set (CRS).** CRS is the standard open-source rule set, distributed under the Apache 2.0 license for use with ModSecurity, Coraza, or compatible engines.[^crs-readme] It protects against common attack classes including the OWASP Top Ten while aiming for low false alerts.[^crs-readme]

**ModSecurity v3 (now under OWASP).** Trustwave ended commercial support for ModSecurity in 2024 and transferred custodianship of the project to the OWASP Foundation.[^modsec-home] Contrary to lingering rumors of abandonment, ModSecurity remains actively maintained as a community-driven OWASP project: in December 2026 it released `mod_security2` 2.9.16, `libmodsecurity3` 3.0.18, and `ModSecurity-nginx` 1.0.5.[^modsec-home] Choose ModSecurity v3 (`libmodsecurity3` + `ModSecurity-nginx`) when your edge already runs nginx and you want the mature C++ SecLang engine.

**OWASP Coraza.** Coraza is an open-source WAF written in Go that aims to be a drop-in alternative compatible with SecLang and OWASP CRS v4.[^coraza-readme] Its core Go library and Caddy plugin (`coraza-caddy`) are stable—though the README notes `coraza-caddy` is seeking a maintainer, its `proxy-wasm` integration for Envoy is still under development, and `libcoraza` for nginx is marked experimental.[^coraza-readme] Choose Coraza when you run Caddy, Envoy, or a Go proxy, or when you want a memory-safe Go engine instead of C++.

**All-in-one packaged edges.** Projects such as BunkerWeb wrap nginx, ModSecurity/CRS, rate limiting, and bad-behavior blocking into a single managed container or package for teams that prefer a pre-wired stack over assembling nginx modules by hand.[^bunkerweb-readme]

## Managed edges: Cloudflare and AWS

Self-hosting a WAF leaves volumetric DDoS absorption on your own server link: if an attacker saturates your VPS network interface, local `nginx` or `nftables` rules cannot save the host. Managed edges absorb floods before traffic reaches your origin.

- **Cloudflare.** The Free plan includes unmetered L3–L7 DDoS protection, custom rules, one rate-limiting rule, and Cloudflare's Free Managed Ruleset.[^cf-ddos][^cf-waf] Full WAF managed rulesets and the OWASP Core Ruleset start on paid plans (Pro and up), while payload logging and sensitive data detection require Enterprise.[^cf-waf] Traffic terminates at Cloudflare's edge, so TLS plaintext passes through Cloudflare's servers; lock your origin firewall to Cloudflare's IP ranges or use authenticated origin pulls so attackers cannot bypass the edge by hitting the origin IP directly.
- **AWS WAF and AWS Shield.** Applications running on AWS receive AWS Shield Standard "at no additional cost", providing automatic protection against common volumetric DDoS vectors such as UDP reflection attacks and TCP SYN floods.[^aws-shield] AWS WAF sits in front of CloudFront, API Gateway, or an Application Load Balancer and bills per Web ACL, rule, and million requests; AWS Shield Advanced adds managed DDoS response and cost protection at substantial monthly cost.[^aws-waf][^aws-shield]

## How to choose

| Situation | Practical default | Why |
|---|---|---|
| Solo or small SaaS on one Linux VPS | Caddy or nginx + rate limits + CrowdSec or fail2ban | Low memory and ops overhead; add CRS once baseline traffic is clean |
| Public web app facing automated exploit scans or compliance | nginx + ModSecurity v3 + CRS, or Caddy + Coraza + CRS | Full OWASP CRS coverage without per-request cloud fees |
| High-availability SaaS or DDoS target | Cloudflare (Free or Pro) in front of locked-down origin, or AWS CloudFront + AWS WAF + Shield Standard | Absorbs volumetric L3–L7 floods off-origin |
| All-in-one Dockerized edge with UI | BunkerWeb | Pre-integrates nginx, CRS, and automated IP bans under AGPL-3.0 |

**Data and confidentiality trade-offs.** CrowdSec's community model shares observed attacker IPs and triggered scenario metadata with CrowdSec's Central API to build its community blocklist;[^crowdsec-readme] if strict network isolation prohibits outbound reporting, disable central sharing or use `fail2ban`, which runs strictly locally. Putting Cloudflare or any third-party CDN in front of your app means that provider decrypts every HTTP request and response, which must match your data-classification rules ([data lifecycle](../data_protection/data_lifecycle.md)).

## Paranoia levels, anomaly scoring, and tuning false positives

Turning a WAF straight onto blocking mode at high sensitivity breaks real users—especially on JSON APIs, Markdown editors, and rich-text inputs that contain SQL-like keywords or HTML fragments. OWASP CRS separates detection sensitivity from blocking decisions using two independent controls:

- **Paranoia levels (PL 1 to PL 4).** PL 1 provides baseline rules that rarely trigger false positives, while PL 2 through PL 4 layer on progressively stricter rules for higher-risk applications at the cost of significantly more false alarms that require tuning.[^crs-pl] The CRS documentation warns that setting a high paranoia level in blocking mode without adequate tuning risks breaking legitimate traffic and tempting operators to switch the WAF off altogether.[^crs-pl] Start at PL 1; raise to PL 2 only when handling sensitive user data and after testing.
- **Anomaly scoring.** Rather than having individual rules drop requests immediately, CRS rules increment an inbound or outbound anomaly score (typically 5 for a critical match and lower values for minor protocol violations).[^crs-as] Once all rules finish inspecting the request, the blocking evaluation compares the total against a threshold (for example, 5 blocks on one critical rule, whereas 10 requires two critical matches or several smaller ones).[^crs-as]

**Safe rollout workflow:**
1. Run CRS in **detection-only** (`SecRuleEngine DetectionOnly`) for one to two weeks against real traffic, or set a high anomaly threshold so nothing blocks yet.
2. Inspect audit logs for matched rule IDs, matched variable names, and request URIs, and write narrow rule exclusions (disabling a specific rule ID only for a specific parameter or path, never disabling CRS globally).[^crs-pl]
3. Switch to blocking mode (`SecRuleEngine On`) at PL 1 once false positives are resolved, then tighten thresholds or test PL 2 via the *executing paranoia level* feature before enforcing it.

The short script below parses sample ModSecurity/CRS audit entries and groups them by rule ID and URI so a team can see which narrow exclusions to write instead of turning off a whole rule set.

<!-- check: run -->
```python
from collections import Counter

SAMPLE_MATCHES = [
    ("942100", "/api/notes", "ARGS:body"),
    ("942100", "/api/notes", "ARGS:body"),
    ("941100", "/api/notes", "ARGS:body"),
    ("920350", "/", "REQUEST_HEADERS:Host"),
]

counts = Counter(SAMPLE_MATCHES)
for (rule_id, uri, target), n in counts.most_common():
    print(f"rule={rule_id} count={n} uri={uri} target={target}")
```

Output:

<!-- check: output -->
```
rule=942100 count=2 uri=/api/notes target=ARGS:body
rule=941100 count=1 uri=/api/notes target=ARGS:body
rule=920350 count=1 uri=/ target=REQUEST_HEADERS:Host
```

## Tool landscape and maturity (as of 2026-12)

| Tool | What it is | License | Maintainer | Maturity (as of 2026-12) |
|---|---|---|---|---|
| Caddy[^caddy-gh] | Reverse proxy with automatic HTTPS | Apache-2.0 | Caddy project | Active; v2.11.9 (2026-11-05), not archived |
| nginx[^nginx-gh] | High-performance reverse proxy and web server | BSD-2-Clause | NGINX / F5 | Active; release-1.31.11 (2026-12-09), not archived |
| Traefik[^traefik-gh] | Cloud-native reverse proxy and ingress | MIT | Traefik Labs | Active; v3.8.3 (2026-12-17), not archived |
| OWASP CRS[^crs-gh] | Generic attack-detection rule set for WAFs | Apache-2.0 | OWASP CRS project | Active; v4.31.0 (2026-11-23), not archived |
| OWASP ModSecurity[^modsec-gh] | C++ SecLang WAF engine (v3 / libmodsecurity) | Apache-2.0 | OWASP Foundation | Active; v3.0.18 (2026-12-14), not archived |
| OWASP Coraza[^coraza-gh] | Go SecLang WAF engine compatible with CRS v4 | Apache-2.0 | OWASP Coraza project | Active; v3.8.2 (2026-12-16), not archived; Caddy plugin seeking maintainer |
| CrowdSec[^crowdsec-gh] | Log-based IPS, Coraza AppSec WAF, and shared blocklist | MIT | CrowdSec | Active; v1.8.3 (2026-12-07), not archived |
| fail2ban[^f2b-gh] | Local log parser that bans abusive IPs in the firewall | GPL-2.0 | Fail2ban community | Active; 1.1.1 (2026-08-15), not archived |
| BunkerWeb[^bunkerweb-gh] | All-in-one nginx + ModSecurity/CRS + bad-behavior edge | AGPL-3.0 | Bunkerity | Active; v1.6.20 (2026-12-10), not archived |
| Cloudflare WAF & DDoS[^cf-waf] | Managed CDN, DDoS mitigation, and WAF (free tier available) | Proprietary | Cloudflare | Commercial SaaS; active |
| AWS WAF & Shield[^aws-waf] | Managed cloud WAF and DDoS protection for CloudFront/ALB | Proprietary | Amazon Web Services | Commercial SaaS; active |

## Common traps

- **Turning on a WAF in blocking mode on day one.** Without a detection-only baseline, legitimate rich-text or JSON payloads get blocked and the team disables the WAF.
- **Leaving the origin IP reachable past a CDN.** If port 443 on the VPS accepts connections from `0.0.0.0/0`, attackers bypass Cloudflare or CloudFront simply by connecting to the origin IP directly.
- **Writing global rule disables.** Disabling SQL-injection rules everywhere because `/api/notes` had a false positive leaves `/login` unprotected; exclude only the specific parameter and path.
- **Trusting client-supplied `X-Forwarded-For` for rate limits.** If the proxy appends rather than overwrites `X-Forwarded-For` from untrusted callers, an attacker rotates the header to bypass per-IP rate limits.
- **Forgetting to log WAF and rate-limit blocks.** Unlogged blocks hide both ongoing attacks and broken user requests; ship edge logs to your monitoring pipeline ([security logging](../detection_and_monitoring/security_logging_and_monitoring.md)).

## Further reading

- [OWASP CRS Paranoia Levels](https://coreruleset.org/docs/2-how-crs-works/2-2-paranoia_levels/) and [Anomaly Scoring](https://coreruleset.org/docs/2-how-crs-works/2-1-anomaly_scoring/) for the exact tuning workflow.
- [Reverse proxies and TLS certificates](../../engineering/infrastructure/reverse_proxies_and_tls_certificates.md) for ACME, TLS versions, and header hygiene.
- [Attack surface management](attack_surface_management.md) for checking from outside that only ports 80 and 443 of the edge are exposed.

## References

[^caddy-readme]: Caddy Project, *Caddy README*. https://raw.githubusercontent.com/caddyserver/caddy/master/README.md (accessed 2026-12-21).
[^nginx-limit]: NGINX, *Module ngx_http_limit_req_module*, NGINX Documentation. https://nginx.org/en/docs/http/ngx_http_limit_req_module.html (accessed 2026-12-21).
[^f2b-readme]: Fail2ban Contributors, *Fail2ban README* and *COPYING* (GPL-2.0). https://raw.githubusercontent.com/fail2ban/fail2ban/master/README.md (accessed 2026-12-21).
[^crowdsec-readme]: CrowdSec, *CrowdSec README*. https://raw.githubusercontent.com/crowdsecurity/crowdsec/master/README.md (accessed 2026-12-21).
[^crs-readme]: OWASP Core Rule Set Project, *OWASP CRS README*. https://raw.githubusercontent.com/coreruleset/coreruleset/main/README.md (accessed 2026-12-21).
[^modsec-home]: OWASP ModSecurity Project, *ModSecurity Project Home*. https://modsecurity.org/ (accessed 2026-12-21).
[^coraza-readme]: OWASP Coraza Project, *Coraza README*. https://raw.githubusercontent.com/corazawaf/coraza/main/README.md (accessed 2026-12-21).
[^bunkerweb-gh]: Bunkerity, *BunkerWeb repository metadata* (`bunkerity/bunkerweb`, v1.6.20, 2026-12-10) and *README*. https://raw.githubusercontent.com/bunkerity/bunkerweb/master/README.md (accessed 2026-12-21).
[^bunkerweb-readme]: Bunkerity, *BunkerWeb README*. https://raw.githubusercontent.com/bunkerity/bunkerweb/master/README.md (accessed 2026-12-21).
[^cf-ddos]: Cloudflare, *Cloudflare DDoS Protection Overview*, Cloudflare Docs. https://developers.cloudflare.com/ddos-protection/ (accessed 2026-12-21).
[^cf-waf]: Cloudflare, *Cloudflare Web Application Firewall (WAF) Overview*, Cloudflare Docs. https://developers.cloudflare.com/waf/ (accessed 2026-12-21).
[^aws-waf]: Amazon Web Services, *AWS WAF Developer Guide*. https://docs.aws.amazon.com/waf/latest/developerguide/waf-chapter.html (accessed 2026-12-21).
[^aws-shield]: Amazon Web Services, *AWS Shield Developer Guide*. https://docs.aws.amazon.com/waf/latest/developerguide/shield-chapter.html (accessed 2026-12-21).
[^crs-pl]: OWASP Core Rule Set Project, *Paranoia Levels*, CRS Documentation. https://coreruleset.org/docs/2-how-crs-works/2-2-paranoia_levels/ (accessed 2026-12-21).
[^crs-as]: OWASP Core Rule Set Project, *Anomaly Scoring*, CRS Documentation. https://coreruleset.org/docs/2-how-crs-works/2-1-anomaly_scoring/ (accessed 2026-12-21).
[^caddy-gh]: Caddy Project, *caddyserver/caddy* GitHub repository (`v2.11.9`, 2026-11-05). https://raw.githubusercontent.com/caddyserver/caddy/master/README.md (accessed 2026-12-21).
[^nginx-gh]: NGINX, *nginx/nginx* GitHub repository (`release-1.31.11`, 2026-12-09). https://nginx.org/en/docs/http/ngx_http_limit_req_module.html (accessed 2026-12-21).
[^traefik-gh]: Traefik Labs, *traefik/traefik* GitHub repository (`v3.8.3`, 2026-12-17). https://raw.githubusercontent.com/traefik/traefik/master/README.md (accessed 2026-12-21).
[^crs-gh]: OWASP CRS Project, *coreruleset/coreruleset* GitHub repository (`v4.31.0`, 2026-11-23). https://raw.githubusercontent.com/coreruleset/coreruleset/main/README.md (accessed 2026-12-21).
[^modsec-gh]: OWASP ModSecurity Project, *owasp-modsecurity/ModSecurity* GitHub repository (`v3.0.18`, 2026-12-14). https://raw.githubusercontent.com/owasp-modsecurity/ModSecurity/v3/master/README.md (accessed 2026-12-21).
[^coraza-gh]: OWASP Coraza Project, *corazawaf/coraza* GitHub repository (`v3.8.2`, 2026-12-16). https://raw.githubusercontent.com/corazawaf/coraza/main/README.md (accessed 2026-12-21).
[^crowdsec-gh]: CrowdSec, *crowdsecurity/crowdsec* GitHub repository (`v1.8.3`, 2026-12-07). https://raw.githubusercontent.com/crowdsecurity/crowdsec/master/README.md (accessed 2026-12-21).
[^f2b-gh]: Fail2ban Contributors, *fail2ban/fail2ban* GitHub repository (`1.1.1`, 2026-08-15) and `COPYING`. https://raw.githubusercontent.com/fail2ban/fail2ban/master/COPYING (accessed 2026-12-21).
