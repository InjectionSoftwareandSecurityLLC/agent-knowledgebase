---
title: Password Storage and Login
summary: How to store passwords so a stolen database is not a stolen set of passwords, which password rules current NIST guidance asks for, and how to build a login and session that does not leak information.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/use_cryptography/SKILL.md
  - ../../../skills/engineering/secure_coding/web_app_hardening/SKILL.md
external: []
last_verified: 2026-12-11
---

# Password Storage and Login

> **In short:** Store passwords only as the output of a slow, memory-hard, salted hash (Argon2id first, then scrypt, with bcrypt and PBKDF2 for specific constraints). Accept long passwords, block known-bad ones, and do not force composition rules or periodic changes. Make the login answer the same way whether or not the account exists, throttle guesses, and replace the session ID when the user signs in.

## Why a fast hash is the wrong tool

If an attacker copies the user table, the password hashes are all they need to start guessing offline. A general-purpose hash such as SHA-256 is designed to be fast, which is exactly what a guesser wants. OWASP says plainly that fast hashes such as SHA-256 are not suitable for password storage, and that a unique salt per password defeats precomputed lookup tables.[^pw] A *password hash* is therefore deliberately expensive: it takes time, and ideally memory, so each guess costs the attacker real resources.

Encrypting passwords is the wrong model too. Hashing is one-way, so a stolen database does not reveal them; the only time OWASP accepts encryption is when the system genuinely has to present the original password to another system that offers no better mechanism.[^pw]

## Which algorithm

OWASP's order of preference:[^pw]

| Choice | Minimum parameters from OWASP | Use when |
|---|---|---|
| Argon2id | 19 MiB memory, 2 iterations, 1 degree of parallelism | The default |
| scrypt | N=2^17, r=8, p=1 | Argon2id is not available |
| bcrypt | work factor 10 or more, input limited to 72 bytes | Legacy systems only |
| PBKDF2 | 600,000 or more iterations with HMAC-SHA-256 | FIPS-140 compliance is required |

The sheet lists other equivalent Argon2id settings that trade memory for time (for example 46 MiB with 1 iteration, or 12 MiB with 3).[^pw] Argon2 itself is specified in RFC 9106.[^rfc9106]

## Perspectives

**How much memory?** RFC 9106 recommends, as its first choice, Argon2id with 1 iteration, 4 lanes and 2 GiB of memory, and as a second choice, for memory-constrained environments, 3 iterations, 4 lanes and 64 MiB.[^rfc9106] OWASP's stated minimum is much lower: 19 MiB.[^pw] Go's `argon2` package documentation repeats the RFC's two options.[^goargon] The reconciliation is practical: a login server hashing many passwords at once cannot give each one 2 GiB, so measure how much memory and time per hash your servers can afford under peak login load, and pick the strongest setting under that budget, never below OWASP's floor. This is a judgement, not a rule from either source.

**bcrypt's 72-byte limit and pre-hashing.** OWASP recommends enforcing a maximum password length of 72 bytes for most bcrypt implementations. It describes pre-hashing the password first as dangerous (NUL bytes in the output, and "password shucking"), and says that if you do it, encode the hash as printable text.[^pw]

## Storing and checking

Store the algorithm, its parameters and the salt next to the hash, so you can change parameters later and still verify old records. The common encoded form (`$argon2id$v=19$m=19456,t=2,p=1$salt$hash`) does that. Compare the result with a constant-time function: Python's `hmac.compare_digest` is recommended over `==` to reduce timing attacks,[^hmac] and Go has `subtle.ConstantTimeCompare`.[^subtle]

Python's `hashlib.scrypt` is in the standard library, available only when Python is built with OpenSSL.[^hashlib]

<!-- check: run -->
```python
import base64
import hashlib
import hmac
import os
import unicodedata

N, R, P = 2**17, 8, 1  # scrypt parameters from the OWASP minimum
MAXMEM = 256 * 1024 * 1024


def hash_password(password: str) -> str:
    pw = unicodedata.normalize("NFC", password).encode()
    salt = os.urandom(16)
    key = hashlib.scrypt(pw, salt=salt, n=N, r=R, p=P, maxmem=MAXMEM, dklen=32)
    b64 = lambda b: base64.b64encode(b).decode()
    return f"scrypt${N}${R}${P}${b64(salt)}${b64(key)}"


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, key = stored.split("$")
    pw = unicodedata.normalize("NFC", password).encode()
    got = hashlib.scrypt(pw, salt=base64.b64decode(salt), n=int(n), r=int(r),
                         p=int(p), maxmem=MAXMEM, dklen=32)
    return hmac.compare_digest(got, base64.b64decode(key))


# Vulnerable: fast, unsalted, so one guess checks every account at once.
weak = hashlib.sha256(b"hunter2").hexdigest()
print("weak hash is the same for every user:", weak == hashlib.sha256(b"hunter2").hexdigest())

stored = hash_password("correct horse battery staple")
print("same password, different stored values:",
      stored != hash_password("correct horse battery staple"))
print(verify_password("correct horse battery staple", stored))
print(verify_password("wrong", stored))
```

<!-- check: output -->
```text
weak hash is the same for every user: True
same password, different stored values: True
True
False
```

Go's standard library has no Argon2; the usual package is `golang.org/x/crypto/argon2`, whose `IDKey` computes Argon2id.[^goargon]

<!-- check: skip: needs golang.org/x/crypto, which the offline checker cannot resolve; run by hand against x/crypto v0.52.0 and it printed true, true, false -->
```go
package main

import (
	"crypto/rand"
	"crypto/subtle"
	"encoding/base64"
	"fmt"
	"strings"

	"golang.org/x/crypto/argon2"
)

// OWASP's minimum: 19 MiB of memory, 2 passes, 1 lane.
const (
	memKiB  = 19 * 1024
	passes  = 2
	lanes   = 1
	keyLen  = 32
	saltLen = 16
)

func Hash(password string) string {
	salt := make([]byte, saltLen)
	rand.Read(salt)
	key := argon2.IDKey([]byte(password), salt, passes, memKiB, lanes, keyLen)
	b64 := base64.RawStdEncoding.EncodeToString
	return fmt.Sprintf("$argon2id$v=19$m=%d,t=%d,p=%d$%s$%s", memKiB, passes, lanes, b64(salt), b64(key))
}

func Verify(password, stored string) bool {
	f := strings.Split(stored, "$")
	if len(f) != 6 {
		return false
	}
	var m, t uint32
	var p uint8
	if _, err := fmt.Sscanf(f[3], "m=%d,t=%d,p=%d", &m, &t, &p); err != nil {
		return false
	}
	salt, err1 := base64.RawStdEncoding.DecodeString(f[4])
	want, err2 := base64.RawStdEncoding.DecodeString(f[5])
	if err1 != nil || err2 != nil {
		return false
	}
	got := argon2.IDKey([]byte(password), salt, t, m, p, uint32(len(want)))
	return subtle.ConstantTimeCompare(got, want) == 1
}

func main() {
	h := Hash("correct horse battery staple")
	fmt.Println(strings.HasPrefix(h, "$argon2id$v=19$m=19456,t=2,p=1$"))
	fmt.Println(Verify("correct horse battery staple", h), Verify("wrong", h))
}
```

Two further details. Normalize Unicode (NFC) before hashing, as NIST advises, so the same typed password always gives the same bytes.[^nist] And bound the length you hash: the `hashlib` documentation suggests that applications limit the password to a sensible length, giving 1024 as an example,[^hashlib] so an attacker cannot make each request expensive with a huge value.

OWASP also describes a *pepper*, a secret held outside the database and mixed in, as defence in depth that adds nothing alone.[^pw] Upgrading an old hash scheme without waiting for users to log in is covered in the same sheet under "Upgrading Legacy Hashes".[^pw]

## What the password rules should be

NIST SP 800-63B-4 (July 2025) is the current US digital-identity guidance. For passwords, its verifier requirements include:[^nist]

- Minimum 15 characters when the password is the only factor; 8 if it is only one part of multi-factor authentication.
- Allow a maximum length of at least 64 characters, and accept Unicode and the space character.
- **Do not** impose composition rules such as mixed character types.
- **Do not** require periodic changes, but force a change if there is evidence of compromise.
- Check chosen passwords against a blocklist of commonly used, expected or compromised values, and tell the user why one was rejected.
- Verify the entire submitted password; do not truncate it.
- Allow password managers, autofill and paste.
- Limit consecutive failed attempts, with 100 per authenticator as an upper bound.

Where an older house rule conflicts, the guidance is the stronger argument: composition rules and forced rotation are listed as things verifiers shall not do.

## The login flow

- **Same answer either way.** Respond identically, in text and status, whether the user ID or the password was wrong, or the account is locked; otherwise attackers can test which accounts exist. The same applies to registration and password reset. OWASP also notes that a quick exit for unknown users makes the response time differ, so do the same hashing work either way.[^auth]
- **Throttle.** Rate-limit failures per account, as above, and consider that locking an account lets an attacker lock out the real owner; NIST lists mitigations for that.[^nist]
- **Renew the session ID on login.** Regenerate the session identifier after any privilege change, which includes signing in; this prevents session fixation.[^session]
- **Make session IDs unguessable.** At least 64 bits of entropy from a cryptographically secure random generator.[^session]
- **TLS for the login page and everything after it**, or the form can be altered and the session read.[^auth]

Sessions, tokens and OAuth are the backend slice's subject; this section covers only what the login itself must do.

## Traps that really bite

- **Unsalted or fast hashes** (the weak line in the sample above).
- **A fixed work factor forever.** Hardware improves; record parameters and re-hash at the next successful login when they fall below policy.
- **Silent truncation** at 72 bytes (bcrypt) or by a database column.
- **Different errors** for "no such user" and "wrong password".
- **Logging submitted passwords**, including in failed-login logs.

**Defending it in operation:** [Phishing-Resistant Authentication and Admin Accounts](../../defensive_security/identity_and_access/phishing_resistant_authentication.md) (Defensive Security).

## References

[^pw]: OWASP Cheat Sheet Series Team, *Password Storage Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html (accessed 2026-12-11).
[^rfc9106]: A. Biryukov, D. Dinu, D. Khovratovich and S. Josefsson, *RFC 9106: Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications*, September 2021, section 4. https://www.rfc-editor.org/rfc/rfc9106.html (accessed 2026-12-11).
[^goargon]: The Go Authors, *Package argon2*, golang.org/x/crypto. https://pkg.go.dev/golang.org/x/crypto/argon2 (accessed 2026-12-11).
[^hmac]: Python Software Foundation, *hmac: Keyed-Hashing for Message Authentication*, Python documentation. https://docs.python.org/3/library/hmac.html (accessed 2026-12-11).
[^subtle]: The Go Authors, *Package crypto/subtle*. https://pkg.go.dev/crypto/subtle (accessed 2026-12-11).
[^hashlib]: Python Software Foundation, *hashlib*, hashlib.scrypt, Python documentation. https://docs.python.org/3/library/hashlib.html (accessed 2026-12-11).
[^nist]: National Institute of Standards and Technology, *SP 800-63B-4: Digital Identity Guidelines: Authentication and Authenticator Management*, July 2025, sections 3.1.1 and 3.2.2. https://pages.nist.gov/800-63-4/sp800-63b.html (accessed 2026-12-11).
[^auth]: OWASP Cheat Sheet Series Team, *Authentication Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html (accessed 2026-12-11).
[^session]: OWASP Cheat Sheet Series Team, *Session Management Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html (accessed 2026-12-11).
