---
name: add_authentication
description: >
  Add login and session management to a service: choose sessions or tokens,
  set cookies safely, and use OAuth/OIDC correctly. Use when a service needs
  to authenticate users or integrate a third-party login.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/backend/sessions_tokens_and_oauth.md
external: []
---

# Add Authentication

**Use this when:** a service needs to log users in, keep them logged in, or integrate "sign in with" a provider.

## Rules
- **Default to server sessions with a secure cookie** for a single web app: `HttpOnly`, `Secure`, `SameSite`; instant revocation by deleting the server record.
- **Use tokens (short access + refresh)** when statelessness across many services or APIs genuinely pays. Access token minutes-long; refresh token revocable server-side.
- **JWT discipline:** never put a secret in the payload (it's readable); always verify the signature and reject `alg: none`; prefer a vetted library.
- **OAuth 2.0 is delegated access, not login** — don't use an OAuth access token as proof of identity. For third-party login use OpenID Connect (ID token).
- **Use authorization code flow with PKCE** for web and SPA/mobile; consider passkeys (WebAuthn) for passwordless first-party login.
- **Never hand-roll the flows** — redirect and token-validation bugs hide there. Use a maintained library.
- **Log out must actually revoke** (delete the session, or revoke the refresh token).

## Steps
1. Decide sessions vs tokens from the client shape (one web app → sessions; many services/mobile → tokens).
2. For first-party login, store credentials per [password storage and login](../../../../wiki/engineering/secure_coding/password_storage_and_login.md); issue the session/token.
3. For third-party login, add OIDC with a vetted library; validate the ID token.
4. Set cookie flags; add CSRF defence for cookie auth; test that logout revokes.

## Decisions
- If you need both statelessness and revocation → access/refresh tokens with a refresh-token revocation list.
- If storing a token in the browser → weigh the loss of `HttpOnly` against XSS; prefer a cookie when you can.
- If unsure → grill the maintainer.
