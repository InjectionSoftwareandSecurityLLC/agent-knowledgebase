---
name: handle_secrets
description: >
  Load, store, log and rotate secrets (API keys, passwords, tokens, private
  keys, connection strings) safely, and respond when one leaks. Use whenever
  code reads a credential, a config or deploy file is added, or a secret may
  have been committed.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/secure_coding/secrets_management.md
  - ../../../../wiki/engineering/secure_coding/applied_cryptography.md
external: []
---

# Handle Secrets

**Use this when:** code, config, CI or a container needs a credential, or one may have been exposed. Scope: universal.

## Rules
- No secret in source, test fixtures, Dockerfile `ENV` or `ARG`, image layers, or committed config. Commit `.env.example` with fake values only; `.env` is in `.gitignore`.
- Read secrets at start-up from the platform (injected file or volume, or a secrets manager). Environment variables are acceptable for small tools; prefer files for credentials in services.
- Missing secret at start-up → exit with a clear message naming the variable, never a default value.
- Wrap secrets in a type that redacts itself: Go `type Secret string` with `String`, `GoString`, `LogValue` returning "[redacted]"; Python dataclass `field(repr=False)`.
- Never log request `Authorization` headers, cookies, or submitted passwords.
- Launching child processes: set `cmd.Env` explicitly in Go; a nil `Env` passes the whole environment.
- Config files holding secrets: mode `0600`, owned by the service account.
- One credential per purpose and per environment; least privilege; short-lived where the service allows it. CI uses OIDC federation, not stored long-lived keys.
- Rotate machine credentials by automation; do not force periodic human password changes.
- Add secret scanning as a pre-commit hook and in CI.

## Steps
1. Adding a secret: add it to the secrets store, add the loader with a redacting type, add a start-up check, document the name (not the value) in the README.
2. Before committing: run the scanner over the diff.
3. **If a secret was exposed (commit, log, paste, screenshot):**
   1. Revoke it at the provider now.
   2. Issue a replacement and deploy it.
   3. Search logs and history for use of the old one between exposure and revocation.
   4. Only then clean the repository history, and only if the maintainer agrees (it rewrites commits).
   5. Add the case to the scanner rules.
4. Never paste a real secret into a chat, issue or prompt; use a placeholder.

## Decisions
- If a secret must reach a subprocess → pass by stdin or file, not argument list or inherited environment.
- If a keys-at-rest question appears (encrypting data) → follow the use_cryptography skill; keep keys apart from the data they protect.
- If history rewriting is proposed → revocation first; ask before force-pushing anything.
- If a leaked secret may already have been used → also [respond_to_account_compromise](../../../defensive_security/incident_response/respond_to_account_compromise/SKILL.md).
- If unsure → grill the maintainer.
