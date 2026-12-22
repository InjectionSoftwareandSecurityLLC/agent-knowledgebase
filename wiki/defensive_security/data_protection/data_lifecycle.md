---
title: Data Lifecycle
summary: "How sensitive data should be classified, minimized, encrypted and eventually deleted, including the awkward copies in backups, logs and LLM prompts, with the GDPR Article 5 principles as a cited example."
sensitivity: public
skills:
  - ../../../skills/defensive_security/data_protection/protect_sensitive_data/SKILL.md
external:
  - path: ../../engineering/secure_coding/applied_cryptography.md
    by: author
    summary: >
      Which cipher, mode and key-derivation function to use and how to avoid
      nonce mistakes; this article only decides where encryption belongs.
  - path: ../../engineering/secure_coding/secrets_management.md
    by: author
    summary: >
      Where credentials and keys may live and how to rotate them; key custody
      here builds on it.
  - path: ../../engineering/infrastructure/backups_and_recovery.md
    by: author
    summary: >
      Backup schedules, encryption and restore drills; this article adds what
      deletion and retention mean for those copies.
last_verified: 2026-12-19
---

# Data Lifecycle

> **In short:** Know what sensitive data you hold, collect less of it, encrypt it in transit and at rest with keys you can account for, and decide in advance when each copy is deleted. The copies that get forgotten are backups, logs, caches, search indexes and the prompts you send to or store for language models.

Data is a liability as well as an asset: every copy is something to protect, to disclose after a breach, and to delete on request. The lifecycle view asks the same questions at each stage: what is it, why do we have it, who can reach it, how is it protected, and when does it go. This article gives the options and the reasons; the decisions a small team can take from it are in the paired skill.

## Classify what you hold

You cannot apply the right protection to data you have not named. AWS's Well-Architected guidance asks you to understand your classification scheme, identify the sensitive data your workloads process, and "Capture the data in a data catalog that provides a single view of where data resides in the organization and the level of sensitivity of that data."[^aws-class] It also suggests resource tags such as `Classification` and `Sensitivity`, so that tooling can alert when a resource changes in a way that breaks its protection requirements.[^aws-class]

A small team does not need a catalog product; a table in the repository is enough. Four tiers are workable (the tiers are this article's suggestion, not a standard):

| Tier | Examples | Handling |
|---|---|---|
| Public | Marketing pages, public docs | No restriction |
| Internal | Roadmap, internal runbooks | Staff only; no special encryption |
| Confidential | Customer content, customer contact data, business records | Per-tenant access control, encrypted at rest and in transit, retention set |
| Restricted | Credentials and keys, government identifiers, health data, payment data, anything a regulator names | As Confidential, plus field-level or envelope encryption, no logging, shortest retention, smallest audience |

For each table or bucket, record its tier, its owner, why it exists, and its retention. The same list is what you will need for a security questionnaire or a data processing agreement ([governance](../governance_and_compliance/README.md)).

## Collect less

OWASP's cryptographic storage cheat sheet is blunt: "The best way to protect sensitive information is to not store it in the first place."[^owasp-crypto] Its worked example is payment card data, which attackers want and which carries strict storage requirements under PCI DSS.[^owasp-crypto] The practical consequence, in this article's reading, is to let a payment provider hold card data and keep only the provider's reference to it.

GDPR states the same idea as a legal principle. The European Commission's summary lists data minimisation as "The company/organisation must collect and process only the personal data that is necessary to fulfil that purpose."[^ec] Practical checks:

- Before adding a column, say what feature needs it and when it can be deleted.
- Prefer a derived or coarse value (a country, an age band, the last four digits) to the raw one.
- Do not copy production data into development, tests or analytics. If you must, mask or pseudonymise it first.
- Do not send fields to a third party (an LLM API, an analytics tool, an error tracker) that the feature does not need.

## Encrypt in transit

Encrypt every hop, including the ones inside your own network. NIST's zero trust model states that "Network location alone does not imply trust" and that all communication should be secured whatever the location.[^nist207] In practice that means TLS for browsers and APIs, TLS between services, and TLS on the database connection: PostgreSQL's SSL connections "encrypt all data sent across the network: the password, the queries, and the data returned", and `pg_hba.conf` can require them per client with the `hostssl` record type.[^pg-enc] A mesh VPN adds encryption between hosts but does not replace service-level authentication ([zero trust](../identity_and_access/zero_trust_architecture.md)). TLS configuration details are in [applied cryptography](../../engineering/secure_coding/applied_cryptography.md).

## Encrypt at rest, and know what each layer buys

OWASP lists four places encryption can be performed (application, database, filesystem, hardware) and says that which layers are appropriate depends on the threat model; hardware-level encryption protects against theft of the machine but not against someone who compromises the running server remotely.[^owasp-crypto] PostgreSQL's manual makes the same point for the storage layer: file system or block encryption keeps data unreadable if drives or the whole computer are stolen, but "This does not protect against attacks while the file system is mounted".[^pg-enc]

| Layer | Protects against | Does not protect against |
|---|---|---|
| Disk or volume encryption (LUKS, cloud disk encryption) | Stolen drives, discarded hardware, snapshot theft | Anyone who can query the running database or log in to the host |
| Managed database or storage encryption | Same as above, with less work | A stolen database credential or a SQL injection |
| Application field-level encryption | A stolen database, dump, backup or replica; a curious operator | A compromise of the application that holds the key |
| Client-side encryption (service never sees plaintext) | The service operator and the database | Loss of the user's key; any server-side feature that needs the data (search, reports) |

Turn on the first two everywhere; they are close to free. Add the third for the Restricted tier, and for fields whose theft would be a reportable breach, so that a leaked backup or an over-broad read-only database role does not expose them. PostgreSQL's `pgcrypto` module can store fields encrypted, but the manual notes that the decrypted data and the key are briefly present on the server, so someone with complete access to the database server could intercept them.[^pg-enc] Encrypting in the application, before the data reaches the database, avoids that exposure at the price of doing the work in code.

### Envelope encryption: how to hold the keys

Encrypting many records with one key is hard to rotate and hard to scope. Envelope encryption uses a data encryption key (DEK) for the data and a key encryption key (KEK) that wraps the DEK. AWS describes it as using "two or more cryptographic keys to secure a message", typically a long-term key plus a per-message key, with the two values (wrapped key, ciphertext) packaged together.[^aws-kms] Google's guidance for the DEK, reduced: generate it locally, keep it encrypted whenever it is stored, store it near the data it encrypts, "Generate a new DEK every time you write the data", and "Do not use the same DEK to encrypt data from two different users"; keep the KEKs central, and rotate them regularly and after a suspected incident.[^gcp-kms] OWASP adds that the KEK must be stored separately from the DEK, or the scheme adds little.[^owasp-crypto]

Cloud KMS products hold the KEK in managed hardware and let your code ask for a wrap or unwrap, so the key never sits in your application's memory or configuration. In AWS KMS the KMS keys never leave its validated hardware security modules unencrypted, and using one means calling the service.[^aws-kms] On a VPS without a KMS, the fallback is a KEK in a secrets manager or a file readable only by the service, which OWASP rates as limited value where KEK and DEK cannot be separated.[^owasp-crypto]

The sketch below uses a local stand-in for the KMS. It shows three properties that matter: a new DEK per write, the tenant bound as authenticated context so a record cannot be replayed under another tenant, and *crypto-shredding*, where destroying the wrapped DEK makes the ciphertext unreadable. Use a real KMS and a vetted library in production; see [applied cryptography](../../engineering/secure_coding/applied_cryptography.md) for nonce and mode rules.

<!-- check: run -->
```python
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class LocalKMS:
    """Stand-in for a cloud KMS: it holds the key-encryption key (KEK) and only wraps and unwraps."""

    def __init__(self) -> None:
        self._kek = AESGCM.generate_key(bit_length=256)

    def wrap(self, dek: bytes, context: bytes) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(self._kek).encrypt(nonce, dek, context)

    def unwrap(self, wrapped: bytes, context: bytes) -> bytes:
        return AESGCM(self._kek).decrypt(wrapped[:12], wrapped[12:], context)


def seal(kms: LocalKMS, tenant_id: str, plaintext: bytes) -> dict:
    context = tenant_id.encode()  # authenticated, so a record cannot be replayed under another tenant
    dek = AESGCM.generate_key(bit_length=256)  # a new data key for every write
    nonce = os.urandom(12)
    return {
        "wrapped_dek": kms.wrap(dek, context),  # stored beside the data; useless without the KEK
        "nonce": nonce,
        "ciphertext": AESGCM(dek).encrypt(nonce, plaintext, context),
    }


def open_sealed(kms: LocalKMS, tenant_id: str, record: dict) -> bytes:
    context = tenant_id.encode()
    dek = kms.unwrap(record["wrapped_dek"], context)
    return AESGCM(dek).decrypt(record["nonce"], record["ciphertext"], context)


kms = LocalKMS()
record = seal(kms, "acme", b"iban=DE00 0000 0000 0000 00")
assert open_sealed(kms, "acme", record) == b"iban=DE00 0000 0000 0000 00"

# The same bytes presented as another tenant's record do not decrypt.
try:
    open_sealed(kms, "globex", record)
except InvalidTag:
    pass
else:
    raise SystemExit("record opened under the wrong tenant")

# Destroying the wrapped data key (or the KEK) makes the ciphertext unrecoverable.
record["wrapped_dek"] = b""
try:
    open_sealed(kms, "acme", record)
except Exception:
    print("ok: unrecoverable once the wrapped key is gone")
else:
    raise SystemExit("decrypted without the data key")
```

OWASP's multi-tenant sheet notes that tenant-specific encryption keys may be warranted by the risk or compliance model, while shared managed keys with enforced access context may also be appropriate.[^owasp-mt] One key per tenant makes offboarding and some customer demands easy; it also multiplies keys to manage. A small team usually starts with one KEK per environment and a DEK per record, and moves to a KEK per tenant when a contract asks.

## Decide when each copy goes

GDPR's storage limitation principle: "The company or organisation must ensure that personal data is stored for no longer than necessary for the purposes for which it was collected."[^ec] The engineering form of that is a retention schedule: for each data set, how long it is kept and what triggers deletion (a fixed age, an account closure, a contract end).

OWASP's multi-tenant sheet says to "Apply a documented retention and deletion policy to every place tenant data lives: active stores, caches, object versions, replicas, exports, backups, and encryption keys."[^owasp-mt] Walk that list for each class of data:

| Place | What to decide |
|---|---|
| Primary database | Hard delete or soft delete with a purge date; cascade to dependent rows |
| Object storage | Versioning, lifecycle rules and replicas keep copies after you delete the object |
| Caches and search or vector indexes | Delete or expire the derived copy when the source goes |
| Exports and reports | Where did they go, and who deletes the file? |
| Backups | Keep the retention short and fixed; see below |
| Logs and traces | Do not record the data at all; otherwise a retention period shorter than the data's |
| Analytics and error trackers | Scrub fields on the way in; set the vendor's retention |
| Language-model inputs and outputs | See below |
| Encryption keys | Delete only when no needed copy depends on them |

### Backups

A deleted row is still in last night's backup. Two options exist: rewrite old backups (rarely practical) or let them age out on a retention period short enough to defend, and make sure a restore does not bring deleted data back. OWASP's tenant restore guidance says the restore should reapply current access and retention rules, since a backup can contain old memberships or data that should no longer be accessible.[^owasp-mt] A simple way to do that is a deletion ledger: record ids (not personal data) of every erasure, and replay it after each restore, before the system serves traffic.

<!-- check: run -->
```python
import sqlite3

db = sqlite3.connect(":memory:")
db.executescript(
    """
    CREATE TABLE customers (id INTEGER PRIMARY KEY, email TEXT NOT NULL);
    -- The ledger holds ids only: enough to repeat a deletion, nothing that identifies a person.
    CREATE TABLE erasure_ledger (customer_id INTEGER PRIMARY KEY, erased_on TEXT NOT NULL);
    """
)
db.executemany("INSERT INTO customers VALUES (?, ?)", [(1, "a@example.com"), (2, "b@example.com")])
backup = db.execute("SELECT id, email FROM customers").fetchall()  # taken before the deletion


def erase(customer_id: int) -> None:
    with db:  # one transaction: the deletion and its ledger entry succeed or fail together
        db.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
        db.execute("INSERT OR IGNORE INTO erasure_ledger VALUES (?, date('now'))", (customer_id,))


def restore(rows) -> None:
    with db:
        db.execute("DELETE FROM customers")
        db.executemany("INSERT INTO customers VALUES (?, ?)", rows)
        # Re-apply every deletion made since the backup, before the data is served again.
        db.execute("DELETE FROM customers WHERE id IN (SELECT customer_id FROM erasure_ledger)")


erase(1)
restore(backup)  # the old backup still contains customer 1
assert db.execute("SELECT id FROM customers").fetchall() == [(2,)]
print("restored without the erased customer")
```

For keys: OWASP warns to delete a tenant encryption key only after every copy encrypted under it, including backups, replicas and records under legal hold, has passed its retention period, unless you intend to destroy those copies too.[^owasp-mt] That is the same crypto-shredding trade-off as in the sketch above: destroying the key erases every copy at once, and also erases the copies you were required to keep.

### Logs

Logs are the most common accidental store of sensitive data. OWASP's logging cheat sheet says certain data "should usually not be recorded directly in the logs, but instead should be removed, masked, sanitized, hashed, or encrypted", and its list includes access tokens, session identifiers, authentication passwords, connection strings, encryption keys and primary secrets, payment card and bank account data, and sensitive personal data.[^owasp-log] For personal data that is useful but not sensitive, it suggests de-identification such as deletion, scrambling or pseudonymization where the individual's identity is not required.[^owasp-log] Detection needs logs, so the answer is to log identifiers and events, not content ([security logging](../detection_and_monitoring/README.md)).

### Language-model prompts and outputs

A prompt is a copy of whatever you put in it, held by a model provider, in your debug logs, in traces, in evaluation sets and in vector stores. OWASP's LLM02 entry on sensitive information disclosure recommends data sanitization so that user data does not enter a training model, scrubbing or masking sensitive content before it is used, and clear policies on retention, usage and deletion.[^owasp-llm] Apply the same ladder as to any other copy:

- Send the model the minimum fields; replace identifiers with placeholders where the task allows.
- Treat stored prompts, responses and traces as Confidential at least, subject to the log rules above.
- Read the provider's retention and training terms for the account type you use, and record them next to the data's tier. Those terms differ by provider and plan and change, so check them rather than assume.
- A self-hosted model keeps the data on your hardware but not out of scope: its logs, caches and conversation stores are copies too.

## GDPR Article 5 as an example of the principles

These engineering habits line up with a legal text. The European Commission summarises the seven key principles of the GDPR as lawfulness, fairness and transparency; purpose limitation; data minimisation; accuracy; storage limitation; integrity and confidentiality; and accountability.[^ec] Integrity and confidentiality is stated as the duty to "implement appropriate technical and organisational measures to ensure the security of the personal data", including protection against unauthorised or unlawful processing and against accidental loss, destruction or damage.[^ec] The principles are set out in Article 5 of the Regulation; this article cites the Commission's summary page, not the Regulation's own text. Other laws (US state privacy and breach statutes, sector rules such as health or payment standards) state similar duties with different details and thresholds.

This is engineering guidance, not legal advice. Which laws apply to you, what counts as personal data, which retention periods are mandatory and what you must tell individuals depend on facts and jurisdictions: check with counsel before relying on any of it. [GDPR for SaaS builders](../governance_and_compliance/README.md) and [breach notification](../incident_response/README.md) go further.

## Traps that really bite

- Encryption at rest switched on, and the same database credential able to read every plaintext column.
- The KEK and the ciphertext stored together, for instance both in the same bucket or repository.
- Deleting an account in the app while its files, search entries and analytics events remain.
- A "temporary" production export on a laptop or shared drive.
- Debug logging of request bodies or full prompts left on in production.
- A restored backup that resurrects data a customer had deleted.
- Key deletion planned without checking which backups still need it.

## Further reading

- OWASP, *Cryptographic Storage Cheat Sheet*: where to encrypt, algorithms, and key lifetimes.
- Google Cloud, *Envelope encryption*: the DEK and KEK practices in detail.
- OWASP, *Logging Cheat Sheet*, "Data to exclude".
- European Commission, *Principles of the GDPR*: a plain summary of the seven principles.

**If data is exposed anyway:** [Breach Notification](../incident_response/breach_notification.md) covers who must be told and how fast.

## References

[^aws-class]: Amazon Web Services, *SEC07-BP01 Understand your data classification scheme*, AWS Well-Architected Framework, Security Pillar. https://docs.aws.amazon.com/wellarchitected/latest/security-pillar/sec_data_classification_identify_data.html (accessed 2026-12-19).
[^owasp-crypto]: OWASP Cheat Sheet Series Team, *Cryptographic Storage Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html (accessed 2026-12-19).
[^ec]: European Commission, *Principles of the GDPR*. https://commission.europa.eu/law/law-topic/data-protection/reform/rules-business-and-organisations/principles-gdpr_en (accessed 2026-12-19).
[^nist207]: Rose, S., Borchert, O., Mitchell, S., Connelly, S., *Zero Trust Architecture*, NIST Special Publication 800-207, August 2020, section 2.1. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf (accessed 2026-12-19).
[^pg-enc]: PostgreSQL Global Development Group, *18.8. Encryption Options*, PostgreSQL 19 Documentation. https://www.postgresql.org/docs/current/encryption-options.html (accessed 2026-12-19).
[^aws-kms]: Amazon Web Services, *AWS KMS cryptography essentials*, AWS Key Management Service Developer Guide. https://docs.aws.amazon.com/kms/latest/developerguide/kms-cryptography.html (accessed 2026-12-19).
[^gcp-kms]: Google Cloud, *Envelope encryption*, Cloud Key Management Service documentation. https://cloud.google.com/kms/docs/envelope-encryption (accessed 2026-12-19).
[^owasp-mt]: OWASP Cheat Sheet Series Team, *Multi-Tenant Application Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^owasp-log]: OWASP Cheat Sheet Series Team, *Logging Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html (accessed 2026-12-19).
[^owasp-llm]: OWASP GenAI Security Project, *LLM02:2025 Sensitive Information Disclosure*. https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/ (accessed 2026-12-19).
