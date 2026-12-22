---
name: web_app_hardening
description: >
  Harden a web application or HTTP API: cookies, CSRF, CSP, CORS, access
  control, login, error handling, limits and defaults. Use when building a
  new service or front end, adding login or sessions, or doing a security pass
  on an existing one.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/secure_coding/browser_security.md
  - ../../../../wiki/engineering/secure_coding/access_control_and_ssrf.md
  - ../../../../wiki/engineering/secure_coding/password_storage_and_login.md
  - ../../../../wiki/engineering/secure_coding/secure_defaults_and_least_privilege.md
external: []
---

# Harden a Web App

**Use this when:** building or reviewing anything served over HTTP, from a small Go service to a front end. Scope: universal; Go samples, any framework.

## Rules
- **Access:** deny by default; authentication and authorization in middleware at the router, not per handler; roles from a server-side session, never from a client header; object lookups scoped to the caller.
- **Session cookie:** `__Host-` prefix, `Secure`, `HttpOnly`, `SameSite=Lax` (Strict if it fits), `Path=/`, no `Domain`. New session ID on login. IDs from `crypto/rand`.
- **CSRF:** framework protection if it has one; otherwise Go 1.25+ `http.NewCrossOriginProtection().Handler(mux)`, or synchronizer tokens. No state change on GET, HEAD or OPTIONS.
- **XSS:** contextual auto-escaping templates (`html/template`); `textContent` not `innerHTML`; a maintained sanitizer for user HTML.
- **CSP:** per-response random nonce, `script-src 'nonce-...'; object-src 'none'; base-uri 'none'`; start in `Content-Security-Policy-Report-Only`; no `'unsafe-inline'` for scripts.
- **CORS:** off unless needed. Allow only listed origins, add `Vary: Origin`, never `*` with credentials, never echo `Origin` back unchecked.
- **Login:** password hash per use_cryptography; the same message and status for unknown user and wrong password; rate-limit failures; TLS only.
- **Limits:** `http.MaxBytesReader` on bodies; server read, write and header timeouts; page and result limits.
- **Errors:** generic message and an error ID to the client; detail only in logs; no stack traces.
- **Host header:** never build links or reset URLs from it; use configuration; allow only your own host names.
- **Outbound fetches of user URLs:** per secure_code_review (allowlist or checked dialer, no redirects).
- Dev servers bind `127.0.0.1` by default.

## Steps
1. List routes and mark each public, user, or admin. Anything unmarked is denied.
2. Set the cookie, CSRF and CSP settings above in one middleware chain.
3. Test with two accounts: A's objects requested as B must all fail.
4. Test CSRF by posting cross-site (`Sec-Fetch-Site: cross-site`) and confirm a 403.
5. Run the CSP in report-only for a release cycle, fix violations, then enforce.
6. Check response headers on every route class (HTML, API, static, error pages).

## Decisions
- If the API is called only by non-browser clients with bearer tokens → CSRF protection is not the control; token handling and CORS off are.
- If a third-party script is unavoidable → nonce plus `'strict-dynamic'`, accepting the weaker guarantee, and note it.
- If HTML from users must be shown → sanitize server or client side with a maintained library; do not write a regex.
- If a subdomain is not under your control → do not set cookies for the parent domain.
- If unsure → grill the maintainer.
