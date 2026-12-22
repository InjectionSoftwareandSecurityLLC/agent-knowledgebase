---
name: use_cryptography
description: >
  Choose and call cryptographic primitives correctly: random tokens, password
  hashing, authenticated encryption, MACs, key derivation and TLS. Use when
  code generates tokens, hashes passwords, encrypts or signs data, derives
  keys, or opens a TLS connection or server.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/secure_coding/applied_cryptography.md
  - ../../../../wiki/engineering/secure_coding/password_storage_and_login.md
external: []
---

# Use Cryptography

**Use this when:** any code needs randomness, hashing, encryption, signatures, or TLS. Scope: universal; Go and Python specifics.

## Rules
- Never invent an algorithm or protocol. Use the standard library, or a maintained package (`golang.org/x/crypto`, Python `cryptography`).
- **Randomness:** Go `crypto/rand` (`rand.Read`, `rand.Text` from 1.24); Python `secrets`. Never `math/rand` or `random` for tokens, keys, salts, IDs or nonces. Session IDs need at least 64 bits of entropy.
- **Encrypting data:** an AEAD only (AES-GCM or ChaCha20-Poly1305), key at least 128 bits, 256 preferred. Go: `cipher.NewGCMWithRandomNonce` (1.24+), and one key must not encrypt more than 2^32 messages. Python: `cryptography` `AESGCM`, `ChaCha20Poly1305` or `Fernet`.
- Never reuse a nonce under one key. Put context (record ID, user, version) in the associated data.
- Store a key ID with each ciphertext so keys can rotate. Keys are generated randomly, independent per purpose, and stored apart from the data.
- **Several keys from one secret:** HKDF (Go `crypto/hkdf`, 1.24+) with a distinct `info` string per purpose. HKDF is not for passwords.
- **Message authentication:** HMAC-SHA-256; verify with `subtle.ConstantTimeCompare` or `hmac.compare_digest`, never `==`.
- **Passwords:** Argon2id (`golang.org/x/crypto/argon2` `IDKey`), minimum 19 MiB memory, 2 iterations, 1 lane, and stronger where servers allow. Fallbacks: scrypt N=2^17, r=8, p=1 (`hashlib.scrypt` in Python); bcrypt (cost 10+, 72-byte limit) only for legacy; PBKDF2-HMAC-SHA-256 600,000+ only when FIPS is required. Unique 16-byte random salt; store parameters with the hash; NFC-normalise input.
- **Password policy (NIST SP 800-63B-4):** min 15 characters (8 if only part of MFA), accept at least 64, no composition rules, no forced periodic change, blocklist check, allow paste, rate-limit failures.
- **TLS:** keep defaults (Go minimum is TLS 1.2; leave `CipherSuites` empty). Never `InsecureSkipVerify: true`. For a private CA or self-signed cert, trust it through `RootCAs`. Python: `ssl.create_default_context()`.

## Steps
1. Name the job (token, password, encrypt, authenticate, derive, transport) and pick the row above.
2. Write a test that fails on tampering: flip one bit of the ciphertext, change the associated data, and expect decryption to error.
3. For password code, test that the same password hashes to two different stored values and verifies.
4. Search for banned calls: `grep -rn "math/rand\|InsecureSkipVerify\|md5\|sha1" --include=*.go .` and the Python equivalent (`random.`, `verify=False`).

## Decisions
- If asked to use a plain SHA-2 hash for passwords → refuse; use the password hash.
- If an old record uses a weaker hash → verify, then re-hash with current parameters on the next successful login.
- If a certificate is self-signed in a test → trust that certificate through `RootCAs`; do not disable checks.
- If an algorithm choice is constrained by FIPS or a regulator → follow that constraint and say so in a comment.
- If unsure → grill the maintainer.
