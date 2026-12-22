---
name: protect_sensitive_data
description: >
  Classify, minimize, encrypt and delete sensitive customer data: tiers,
  what to collect, transit and at-rest encryption, when to add field-level or
  envelope encryption, retention across backups, logs and LLM prompts. Use
  when adding a sensitive field, setting retention or handling a deletion
  request.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/data_protection/data_lifecycle.md
external:
  - path: ../../../engineering/secure_coding/use_cryptography/SKILL.md
    by: author
    summary: >
      Which cipher, mode and key practices to use; apply it when implementing
      the encryption this skill decides on.
  - path: ../../../engineering/infrastructure/backups/SKILL.md
    by: author
    summary: >
      Backup scheduling, encryption and restore tests; retention here sets
      how long those backups live.
---

# Protect Sensitive Data

**Use this when:** a change stores or sends a new kind of customer or personal data, chooses encryption, sets or changes retention, or a customer asks for deletion. Scope: small-team SaaS; larger programs add formal catalogs.

## Rules
- Every table and bucket has a recorded tier (Public, Internal, Confidential, Restricted), owner, purpose and retention, kept in the repository.
- Don't store what you don't need. Let a payment provider hold card data; keep its reference. Never copy production data into dev or tests unmasked.
- TLS on every hop, including database connections and internal services. Network location is not trust.
- Disk or managed encryption everywhere. Restricted fields get application-level encryption (envelope: a DEK per record, wrapped by a KEK in a KMS or secrets store, tenant bound as authenticated context).
- The KEK is never stored beside the ciphertext. Use a vetted library and the cryptography skill's rules.
- Logs, traces and error reports never contain tokens, passwords, keys, payment or sensitive personal data. Log ids and events.
- Prompts and responses are copies: send models the minimum, store them at least as Confidential, and record the provider's retention terms.
- Deletion covers primary store, object versions, caches, search/vector indexes, exports, analytics and logs. Backups age out on a fixed short retention.
- Keep a deletion ledger (ids only) and replay it after every restore.
- Delete a key only after every needed copy under it has passed retention.
- Not legal advice: GDPR or state-law specifics go to counsel.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Key-encryption key (KEK) custody | AWS KMS / GCP KMS | Host secrets manager (VPS fallback) | Managed cloud KMS (pay per key + API calls) keeps KEKs in HSMs; host secrets fallback gives weaker separation |
| Field / file encryption | App-layer AEAD (`cryptography` AES-GCM) | `age` (files/exports), `SOPS` + `age`/KMS (config files), Postgres `pgcrypto` | Free, OSS (BSD-3-Clause `age`, MPL-2.0 `SOPS`); `pgcrypto` exposes key/plaintext briefly in DB server memory, so prefer app-layer encryption for Restricted fields |
| Finding leaked secrets in repos/logs | `Gitleaks` ([pipeline_security_gates](../../devsecops/pipeline_security_gates/SKILL.md)) | `TruffleHog` | Free, OSS (MIT `Gitleaks`, feature-complete security patches only) |

## Steps
1. Classify the new data; add it to the data inventory with retention and owner.
2. Ask what can be dropped, coarsened or tokenized; remove it from payloads, logs and prompts.
3. Pick the encryption layer from the tier; for Restricted fields implement envelope encryption and test that a wrong tenant context fails.
4. Write the retention job and the deletion path (all places in the inventory); test an account deletion end to end.
5. Set backup retention to match the deletion promise; add the ledger replay to the restore runbook.
6. Check logs and traces for the field after a real request.

## Decisions
- If a field's theft would be a reportable breach → field-level encryption and the smallest audience.
- If customers or contracts demand cryptographic separation → KEK per tenant; otherwise one per environment.
- If there is no KMS → a KEK in the secrets manager, readable only by the service; accept the weaker separation.
- If a legal hold or mandatory retention applies → restrict access, keep the key, record the reason.
- If unsure → grill the maintainer.
