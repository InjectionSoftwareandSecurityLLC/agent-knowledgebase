---
title: Applied Cryptography
summary: Which cryptographic tool to use for which job, covering randomness, authenticated encryption and nonces, key derivation, message authentication, and TLS, with Go and Python examples.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/use_cryptography/SKILL.md
  - ../../../skills/engineering/secure_coding/handle_secrets/SKILL.md
external: []
last_verified: 2026-12-11
---

# Applied Cryptography

> **In short:** Don't design cryptography; pick a high-level, maintained library and use it for the job it was built for. Get random bytes from the operating system's secure generator, encrypt with an authenticated mode (AEAD) and never repeat a nonce under one key, derive keys with a KDF suited to the input, and use TLS with verification left on.

OWASP's cryptographic-storage guidance on writing your own algorithm is two words: "Don't do this."[^storage] Most real failures are not broken algorithms. They are wrong tool, repeated nonce, predictable randomness, missing authentication, or switched-off certificate checks.

## What to use for what

| Job | Use | Not |
|---|---|---|
| Tokens, keys, salts, IDs that must be unguessable | `crypto/rand` (Go), `secrets` (Python) | `math/rand`, `random` |
| Encrypt data | An AEAD: AES-GCM or ChaCha20-Poly1305 | Raw AES, ECB, unauthenticated CBC or CTR |
| Prove a message came from a key holder | HMAC | `hash(key + message)` |
| Derive several keys from one strong secret | HKDF | Reusing the master key for every purpose |
| Turn a password into a key or hash | A password hash (see [password storage](password_storage_and_login.md)) | A plain hash, HKDF |
| Compare secrets and tags | Constant-time compare | `==` |
| Talk over a network | TLS with defaults | Custom protocols, disabled verification |

## Randomness

Go's `math/rand/v2` documentation says it should not be used for security-sensitive work and points to `crypto/rand`.[^mathrand] Python's `random` documentation says the same and points to `secrets`.[^random] `crypto/rand.Read` fills a buffer with cryptographically secure bytes and never returns an error; the default reader uses operating-system APIs.[^gorand] Since Go 1.24, `rand.Text()` returns a random string with at least 128 bits of randomness, suitable for tokens and passwords.[^gorand] Python's `secrets` is the module intended for tokens, passwords and similar secrets.[^secrets]

<!-- check: run -->
```python
import hashlib
import hmac
import random
import secrets

# Vulnerable: random is a simulation generator; its output can be predicted.
weak_token = "".join(random.choice("0123456789abcdef") for _ in range(32))

# Fixed: secrets draws from the operating system's secure source.
token = secrets.token_urlsafe(32)
print(len(token), "characters from 32 random bytes")

# A message authentication code: only holders of the key can produce it.
key = secrets.token_bytes(32)
msg = b"user=42&expires=1800000000"
tag = hmac.new(key, msg, hashlib.sha256).digest()

def valid(m: bytes, t: bytes) -> bool:
    expected = hmac.new(key, m, hashlib.sha256).digest()
    return hmac.compare_digest(expected, t)  # constant time, not ==

print(valid(msg, tag), valid(b"user=1&expires=1800000000", tag))
```

<!-- check: output -->
```text
43 characters from 32 random bytes
True False
```

The first token above is the bug; it is built and never used. The fixed version uses `secrets`, and the tag check uses `hmac.compare_digest`, which Python's documentation recommends over `==` to reduce timing attacks.[^hmac]

## Authenticated encryption

Encryption alone hides content but does not stop tampering. An **AEAD** (authenticated encryption with associated data) cipher produces ciphertext plus a tag, and decryption fails if either the ciphertext or the associated data was changed. OWASP says authenticated modes should always be used where available, with GCM and CCM as first preferences, and recommends AES with a key of at least 128 bits (ideally 256).[^storage]

The rule you must not break is the **nonce**. Go's `cipher.AEAD` documentation says the nonce must be unique for all time for a given key.[^goaead] The Python `cryptography` library puts it more bluntly: reusing a nonce with a key compromises the security of any message with that nonce and key.[^cryptography] There are two safe approaches:

- **Random nonces**, with a limit. Go's `NewGCMWithRandomNonce` (Go 1.24) generates a random 96-bit nonce, puts it in front of the ciphertext, and requires that one key not encrypt more than 2^32 messages, to keep the chance of a collision negligible.[^goaead]
- **Counters**, where one process owns the key and numbers each message. This avoids the limit but breaks if two processes share the key or the counter resets after a restart.

<!-- check: run -->
```go
package main

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/hkdf"
	"crypto/rand"
	"crypto/sha256"
	"fmt"
)

func main() {
	master := make([]byte, 32)
	rand.Read(master)

	// One master secret, separate keys per purpose (RFC 5869).
	encKey, err := hkdf.Key(sha256.New, master, nil, "example v1 file encryption", 32)
	if err != nil {
		panic(err)
	}

	block, err := aes.NewCipher(encKey)
	if err != nil {
		panic(err)
	}
	// Go 1.24+: the nonce is random, prepended to the ciphertext and checked on Open.
	aead, err := cipher.NewGCMWithRandomNonce(block)
	if err != nil {
		panic(err)
	}

	header := []byte("invoice-42") // authenticated, not encrypted
	sealed := aead.Seal(nil, nil, []byte("amount=100"), header)

	plain, err := aead.Open(nil, nil, sealed, header)
	fmt.Println(string(plain), err)

	sealed[len(sealed)-1] ^= 1 // flip one bit
	_, err = aead.Open(nil, nil, sealed, header)
	fmt.Println("tampered:", err)

	_, err = aead.Open(nil, nil, sealed, []byte("invoice-43"))
	fmt.Println("wrong header:", err)
}
```

<!-- check: output -->
```text
amount=100 <nil>
tampered: cipher: message authentication failed
wrong header: cipher: message authentication failed
```

The header is authenticated but not encrypted, which is how to bind a ciphertext to its context (a record ID, a user, a version) so it cannot be moved to another place. Changing it makes `Open` fail.

In Python, the `cryptography` package offers `AESGCM` and `ChaCha20Poly1305` with the same shape (`encrypt(nonce, data, associated_data)`), and a `Fernet` recipe that handles the details for simple cases.[^cryptography][^fernet] It is a third-party package, not part of the standard library.

When the data must be readable only by the service that wrote it, OWASP's advice is envelope encryption: data keys protected by a key-encryption key held in a key management service or hardware module. Keep keys apart from the data they protect, so one injection or traversal bug does not yield both.[^storage]

## Deriving keys

HKDF (RFC 5869) follows an extract-then-expand design: it turns input key material that is already high in entropy into one or more keys.[^hkdf] Use a different `info` string for each purpose so a master secret yields independent keys, as the example above does. Go has had `crypto/hkdf` since 1.24.[^gohkdf] HKDF is not for passwords; those need a deliberately slow function.

## Key lifetime

OWASP says keys should be generated with a cryptographically secure function, never from common words or typed characters, and separate keys (such as data-encrypting and key-encrypting) should be fully independent. Rotate them on suspected compromise, when a person with access leaves, after a chosen cryptoperiod, and before the mode's usage limits are reached; it points to NIST SP 800-57 Part 1 for cryptoperiod guidance.[^storage] The practical consequence: store a key ID with every ciphertext so old and new keys can coexist during rotation.

## TLS

TLS 1.3 is specified in RFC 8446, and the protocol is designed to prevent eavesdropping, tampering and message forgery.[^tls13] Go's `crypto/tls` supports TLS 1.2 and 1.3.[^gotls] Its current defaults are sound:

- The minimum version defaults to TLS 1.2 and the maximum to the highest supported, currently 1.3.[^gotls]
- From Go 1.24 the default key exchange includes the X25519MLKEM768 hybrid post-quantum scheme, and Go 1.26 added two more hybrids.[^gotls]
- Leave cipher-suite lists empty: the default list is safe and may change over time.[^gotls]

Python's `ssl.create_default_context()` gives a client context that requires certificates (`CERT_REQUIRED`) and loads the system CA certificates.[^ssl]

**Do not turn verification off.** Go's `InsecureSkipVerify` accepts any certificate and any host name, which leaves TLS open to machine-in-the-middle attacks; the documentation says to use it only for testing or together with custom verification.[^gotls] The usual reason people reach for it is a private or self-signed certificate, and the right fix is to trust that certificate explicitly:

<!-- check: run -->
```go
package main

import (
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
)

func main() {
	srv := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		io.WriteString(w, "hello over TLS")
	}))
	defer srv.Close()

	// Default client: the server's certificate is not signed by a trusted CA.
	_, err := http.Get(srv.URL)
	fmt.Println("default trust store rejects it:", err != nil)

	// Fixed: trust exactly this certificate, and keep verification on.
	pool := x509.NewCertPool()
	pool.AddCert(srv.Certificate())
	client := &http.Client{Transport: &http.Transport{
		TLSClientConfig: &tls.Config{RootCAs: pool, MinVersion: tls.VersionTLS12},
	}}
	resp, err := client.Get(srv.URL)
	if err != nil {
		panic(err)
	}
	body, _ := io.ReadAll(resp.Body)
	resp.Body.Close()
	fmt.Println(string(body))
}
```

<!-- check: output -->
```text
default trust store rejects it: true
hello over TLS
```

(Go also logs the server's side of the first, rejected handshake to standard error.) For a private CA in production, load the CA certificate into an `x509.CertPool` the same way.

## Traps that really bite

- **Reusing a nonce.** Reusing a nonce under one key compromises the messages that share it.[^cryptography]
- **Encrypting without authenticating**, then trusting decrypted data.
- **Comparing MACs or tokens with `==`.**
- **Using a hash as a MAC**, or as a password hash.
- **Checking a signature but not what was signed.** Bind the context with associated data.
- **Hard-coding keys** in source or images. See [secrets management](secrets_management.md).
- **Believing encryption is access control.** Who may ask for decryption is an authorization question.

## References

[^storage]: OWASP Cheat Sheet Series Team, *Cryptographic Storage Cheat Sheet*, sections Algorithms, Custom Algorithms, Cipher Modes, Key Generation, Key Lifetimes and Rotation. https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html (accessed 2026-12-11).
[^mathrand]: The Go Authors, *Package rand (math/rand/v2)*. https://pkg.go.dev/math/rand/v2 (accessed 2026-12-11).
[^random]: Python Software Foundation, *random: Generate pseudo-random numbers*, Python documentation. https://docs.python.org/3/library/random.html (accessed 2026-12-11).
[^gorand]: The Go Authors, *Package crypto/rand*. https://pkg.go.dev/crypto/rand (accessed 2026-12-11).
[^secrets]: Python Software Foundation, *secrets: Generate secure random numbers for managing secrets*, Python documentation. https://docs.python.org/3/library/secrets.html (accessed 2026-12-11).
[^hmac]: Python Software Foundation, *hmac: Keyed-Hashing for Message Authentication*, Python documentation. https://docs.python.org/3/library/hmac.html (accessed 2026-12-11).
[^goaead]: The Go Authors, *Package crypto/cipher*, type AEAD and NewGCMWithRandomNonce. https://pkg.go.dev/crypto/cipher (accessed 2026-12-11).
[^cryptography]: The Cryptography developers, *Authenticated encryption*, pyca/cryptography documentation. https://cryptography.io/en/latest/hazmat/primitives/aead/ (accessed 2026-12-11).
[^fernet]: The Cryptography developers, *Fernet (symmetric encryption)*, pyca/cryptography documentation. https://cryptography.io/en/latest/fernet/ (accessed 2026-12-11).
[^hkdf]: H. Krawczyk and P. Eronen, *RFC 5869: HMAC-based Extract-and-Expand Key Derivation Function (HKDF)*, May 2010. https://www.rfc-editor.org/rfc/rfc5869.html (accessed 2026-12-11).
[^gohkdf]: The Go Authors, *Package crypto/hkdf*. https://pkg.go.dev/crypto/hkdf (accessed 2026-12-11).
[^tls13]: E. Rescorla, *RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3*, August 2018. https://www.rfc-editor.org/rfc/rfc8446.html (accessed 2026-12-11).
[^gotls]: The Go Authors, *Package crypto/tls*, type Config. https://pkg.go.dev/crypto/tls (accessed 2026-12-11).
[^ssl]: Python Software Foundation, *ssl: TLS/SSL wrapper for socket objects*, ssl.create_default_context, Python documentation. https://docs.python.org/3/library/ssl.html (accessed 2026-12-11).
