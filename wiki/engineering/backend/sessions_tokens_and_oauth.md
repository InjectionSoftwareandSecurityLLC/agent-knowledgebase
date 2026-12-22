---
title: Sessions, Tokens, and OAuth
summary: How a web app remembers who a user is — server sessions versus tokens like JWT — and what OAuth 2.0 and OpenID Connect actually do.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/add_authentication/SKILL.md
external: []
last_verified: 2026-12-11
---

# Sessions, Tokens, and OAuth

> **In short:** HTTP is stateless, so after a user logs in the app needs a way to recognise them on the next request. Two models: a *session* stores state on the server and gives the browser an opaque cookie; a *token* like a JWT carries signed claims the server verifies without a lookup. OAuth 2.0 is not a login system — it is a framework for one app to get *delegated access* to another's resources. OpenID Connect is the login layer built on top of it. Knowing which problem each solves prevents the most common auth mistakes.

Authentication (who are you?) and session management (staying logged in) are where security bugs cluster. Start from what each mechanism is actually for. The storage and verification details are in [password storage and login](../secure_coding/password_storage_and_login.md); this page is about keeping a user logged in and delegating access.

## Sessions: state on the server

The traditional model: on login the server creates a session record (in memory, Redis or a database), generates a random opaque session id, and sends it as a cookie. Each request carries the cookie; the server looks up the session. Properties:

- **Revocable instantly** — delete the server record and the session is dead.
- **Small cookie, server holds the data**, so the data can be large and is never exposed.
- **Needs session storage** shared across server instances (a sticky load balancer or a shared store).

Set the cookie `HttpOnly` (JavaScript can't read it), `Secure` (HTTPS only) and `SameSite` (CSRF defence). This is a safe default for most web apps.

## Tokens: state in the client

A token model sends the user a signed token the server verifies on each request without a lookup. A JWT is "a compact, URL-safe means of representing claims to be transferred between two parties";[^jwt] it holds claims (user id, expiry, scopes) and a signature. Properties:

- **Stateless verification** — any instance checks the signature, no shared store needed. Good for many services and APIs.
- **Hard to revoke** — a valid token is valid until it expires, because there's no server record to delete. This is the key trade-off.

The standard answer to revocation is **short-lived access tokens plus a long-lived refresh token**: the access token expires in minutes (so a leak is brief), and the client exchanges the refresh token for a new one, with the refresh token revocable server-side. Pitfalls: never put secrets in a JWT (the payload is only base64, readable by anyone); always verify the signature and the algorithm (reject `alg: none`); and storing a token in the browser trades the cookie's `HttpOnly` protection for XSS exposure, so weigh it.

## Sessions or tokens?

| If you… | Prefer |
|---|---|
| Run a single web app, want instant logout | Server sessions (secure cookie) |
| Have many services/APIs, want stateless checks | Short access tokens + refresh token |
| Have a mobile or third-party client | Tokens |
| Need both revocation and statelessness | Access/refresh tokens with a revocation list for refresh tokens |

Session-cookie auth is underrated; reach for JWTs when statelessness across services genuinely pays, not by default.

## OAuth 2.0 is delegation, not login

OAuth 2.0 is widely misunderstood. It is "The OAuth 2.0 Authorization Framework" for *delegated authorization*: letting an application act "on behalf of a resource owner"[^oauth] to access resources it owns elsewhere — e.g. letting an app read your Google Calendar without giving it your Google password. The roles are the resource owner (the user), the client (the app), the authorization server (issues tokens), and the resource server (holds the data). The user approves a scope of access; the client gets an access token for *that resource*, not an identity.

Using an OAuth access token as proof of *who the user is* is the classic error — a token meant for accessing an API is not an authentication of identity.

## OpenID Connect is the login layer

OpenID Connect (OIDC) is the identity layer built on OAuth 2.0: it adds an **ID token** (a JWT about the authenticated user) and a standard userinfo endpoint, so sign-in-with-Google/Apple-style flows work. If you want *login via a third party*, you want OIDC, not raw OAuth. Use a vetted library; implementing the flows by hand is where redirect and token-validation bugs creep in.

Modern practice favours the **authorization code flow with PKCE** for both web and mobile/SPA clients, and increasingly **passkeys** (WebAuthn) for passwordless first-party login — strong against phishing because the credential is bound to the site.

## Further reading

- IETF, [RFC 6749 *The OAuth 2.0 Authorization Framework*](https://www.rfc-editor.org/rfc/rfc6749) and [RFC 7519 *JWT*](https://www.rfc-editor.org/rfc/rfc7519): the specifications.
- [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html): the login layer, if you must understand the flows.

## References

[^jwt]: M. Jones, J. Bradley, N. Sakimura, *JSON Web Token (JWT)*, RFC 7519, 2015. https://www.rfc-editor.org/rfc/rfc7519 (accessed 2026-12-11).
[^oauth]: D. Hardt, Ed., *The OAuth 2.0 Authorization Framework*, RFC 6749, 2012. https://www.rfc-editor.org/rfc/rfc6749 (accessed 2026-12-11).
