---
name: secure_admin_accounts
description: >
  Lock down the few accounts that can take over everything (email, domain
  registrar and DNS, GitHub, cloud root, payment provider, password manager)
  with phishing-resistant MFA, and set up break-glass and recovery. Use when
  onboarding a founder or admin, after a phishing scare, or before a
  security review.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/identity_and_access/phishing_resistant_authentication.md
external:
  - path: ../../../engineering/backend/add_authentication/SKILL.md
    by: author
    summary: >
      Building login for your own product's users; this skill covers the
      accounts you hold at providers.
---

# Secure Admin Accounts

**Use this when:** you hold or are about to create an account whose compromise would give an attacker control of your product, domain, money or customers' data. Scope: solo founders and small teams; larger orgs use an identity provider and central policy.

## Rules
- Crown-jewel list, kept current: email used for recovery, registrar and DNS, GitHub owners, cloud root and admin, payment provider, password manager, SSO/identity provider.
- Each gets a passkey or hardware security key. Authenticator-app codes only where nothing better exists. SMS never as the only or a fallback factor.
- Register at least two authenticators per account, stored in different places.
- No shared logins. Named accounts, least-privilege roles, two GitHub owners.
- Cloud root: no access keys, MFA on, group-managed email, used only for tasks that need it, sign-ins alerted. Daily work uses a separate admin user or SSO.
- The recovery email and recovery phone are guarded as much as the account; no one person holds both for the cloud root where a second person exists.
- Recovery codes are stored offline, not only in the password manager they might unlock.
- Break-glass is written down, tested yearly, and its use triggers an alert and rotation.
- Registrar: use one that supports MFA; lock the domain; alert on record changes; watch certificate transparency for certificates you did not request.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Team password manager | Bitwarden (or self-hosted Vaultwarden) | 1Password (commercial SaaS); KeePassXC for offline break-glass vaults | Bitwarden AGPL-3.0/source-available (Free personal, paid Teams); Vaultwarden AGPL-3.0 self-hosted; KeePassXC GPL-2.0/3.0 |
| Phishing-resistant MFA | Hardware FIDO2 security keys (e.g., YubiKey, Nitrokey) | Synced passkeys for ordinary accounts; TOTP app only when FIDO2 unsupported | Hardware purchase (~$25–$75 each, buy two); device-bound keys for root, registrar and vault |
| Infrastructure JIT & session audit (team scale) | Provider SSO + IAM Identity Center | Teleport Community Edition for SSH, Kubernetes and database JIT access | Teleport modified Apache-2.0 self-hosted (Cloud/Enterprise paid) |

## Steps
1. List every crown-jewel account, its login email, its MFA methods, who can recover it.
2. Buy two hardware security keys per admin (one spare, stored apart). Enrol passkeys or keys on every listed account; remove SMS.
3. Require 2FA on the GitHub organization; confirm two owners; download recovery codes and store them offline.
4. AWS root (or equivalent): enable several MFA devices, delete any access keys, set a business-managed email, create an admin user and stop using root.
5. Registrar and DNS: enable MFA, domain lock, change the password, audit current records (A, MX, NS) once.
6. Write the break-glass record: where keys and codes are, who can reach recovery email and phone, steps, who to notify. Store offline.
7. Do one recovery drill per year on a non-critical account, and after any staff change.
8. Set alerts: root or owner sign-in, new MFA device, DNS change, recovery event.

## Decisions
- If a service offers only TOTP → use it with a unique password in the manager and rely on a strong recovery plan; revisit when passkeys arrive.
- If you are solo → hardware key in a safe plus a second registered device elsewhere, and a sealed record held by someone you trust.
- If a synced passkey versus a device-bound key → synced for ordinary accounts; a hardware key for registrar, cloud root and password manager.
- If an account is suspected compromised → follow [account compromise response](../../incident_response/respond_to_account_compromise/SKILL.md).
- If unsure → grill the maintainer.
