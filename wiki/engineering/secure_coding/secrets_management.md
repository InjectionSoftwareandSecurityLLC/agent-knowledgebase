---
title: Secrets Management
summary: What counts as a secret, where one may and may not live, how to load one without leaking it into logs, how to detect and rotate leaked ones, and why an exposed secret must be revoked rather than hidden.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/handle_secrets/SKILL.md
external: []
last_verified: 2026-12-11
---

# Secrets Management

> **In short:** A secret is anything that grants access: a password, API key, private key, token, connection string. Keep secrets out of source, images and logs; load them at run time from the platform; give each the least access it needs; make rotation routine; and when one leaks, revoke it, because deleting it from the repository does not un-leak it.

OWASP's secrets-management sheet lists the usual forms: API keys, database credentials, IAM permissions, SSH keys and certificates, and notes that many organisations have them hard-coded in source or scattered through configuration.[^sm] The weakness is rarely the secret's strength. It is where the secret has been copied.

## Where a secret may live

| Place | Verdict |
|---|---|
| Source code and its history | Never; the exposure lives in the commit history too[^sm] |
| Container image layers, `ENV` or `ARG` in a Dockerfile | Never; they leak with the image and container definitions[^sm] |
| Config file kept out of version control | Acceptable if permissions are tight; easy to commit by accident[^12f] |
| Environment variable | Widely used, with known exposure paths |
| File or memory volume injected by the platform | Preferred where available[^sm] |
| A secrets manager the service fetches from | Preferred for rotation and audit |

OWASP's distribution advice is to deliver secrets straight to authorized workloads over a secure channel, or through platform injection such as access-restricted in-memory volume mounts, and to avoid passing them through environment variables where feasible, because those can be exposed through process listings, child-process inheritance, crash dumps and diagnostic logs.[^sm] Go makes the inheritance point concrete: if `exec.Cmd.Env` is nil, the child gets the parent's whole environment.[^exec] Set `Env` explicitly when launching programs that do not need your secrets.

## Perspectives

**Environment variables or files?** The Twelve-Factor App says to store config, including credentials for backing services, in environment variables: they are easy to change between deploys, unlikely to be checked in by accident, and language- and OS-agnostic. It offers a litmus test: could the codebase be open-sourced at any moment without exposing credentials?[^12f] OWASP's secrets guidance, which is about secrets specifically, prefers injected files or volumes and cautions about environment variables.[^sm] The two are compatible if you read the first as *config stays out of code* and the second as *choose the delivery channel for credentials with care*. A reasonable default is env vars for non-secret settings and files or a secrets manager for credentials.

## Load once, redact always

Read secrets at start-up, fail clearly if one is missing, and make the type refuse to print itself. Log lines and error messages are where secrets most often escape.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"log/slog"
	"os"
	"strings"
)

// Secret holds a credential and refuses to print itself.
type Secret string

func (Secret) String() string               { return "[redacted]" }
func (Secret) GoString() string             { return "[redacted]" }
func (Secret) LogValue() slog.Value         { return slog.StringValue("[redacted]") }
func (s Secret) Reveal() string             { return string(s) }
func (Secret) MarshalText() ([]byte, error) { return []byte("[redacted]"), nil }

type Config struct {
	DBURL Secret
	Addr  string
}

func main() {
	dir, _ := os.MkdirTemp("", "cfg")
	defer os.RemoveAll(dir)
	path := dir + "/db_url"
	os.WriteFile(path, []byte("postgres://app:s3cret@db/app\n"), 0o600)

	raw, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	cfg := Config{DBURL: Secret(strings.TrimSpace(string(raw))), Addr: "127.0.0.1:8080"}

	fmt.Printf("%v\n%+v\n", cfg, cfg)
	log := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{
		ReplaceAttr: func(_ []string, a slog.Attr) slog.Attr {
			if a.Key == slog.TimeKey {
				return slog.Attr{}
			}
			return a
		}}))
	log.Info("starting", "config", cfg.DBURL, "addr", cfg.Addr)
}
```

<!-- check: output -->
```text
{[redacted] 127.0.0.1:8080}
{DBURL:[redacted] Addr:127.0.0.1:8080}
level=INFO msg=starting config=[redacted] addr=127.0.0.1:8080
```

The same idea in Python is a dataclass field excluded from `repr`:

<!-- check: run -->
```python
import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    addr: str
    db_password: str = field(repr=False)  # left out of repr(), so out of logs and tracebacks


def load() -> Config:
    # Read at start-up; refuse to run without it.
    try:
        password = os.environ["APP_DB_PASSWORD"]
    except KeyError:
        raise SystemExit("APP_DB_PASSWORD is not set") from None
    return Config(addr=os.environ.get("APP_ADDR", "127.0.0.1:8080"), db_password=password)


os.environ["APP_DB_PASSWORD"] = "s3cret"  # for this demonstration only
cfg = load()
print(cfg)
print(len(cfg.db_password))
```

<!-- check: output -->
```text
Config(addr='127.0.0.1:8080')
6
```

Redaction by type is a safety net, not a licence to log secrets: never log a request's `Authorization` header or a submitted password.

## Least privilege and lifetime

- **Each secret has one purpose and one owner.** OWASP wants to know who has access, how it is rotated and what depends on it for each secret.[^sm]
- **Short-lived beats long-lived.** Where backing services support it, generate ephemeral credentials on demand per workload; this reduces the blast radius.[^sm] For pipelines, OWASP recommends short-lived OIDC tokens through workload identity federation instead of stored keys, and keeping runtime secrets out of the pipeline.[^sm]
- **Rotate by schedule and by event.** Automate rotation of machine credentials and API keys. If a service allows only one active credential per identity, rotation can break it instantly, so prefer overlapping credentials or separate identities where continuity matters.[^sm]
- **Don't force human password rotation.** For memorized passwords, follow NIST SP 800-63B-4: no periodic changes, but a forced change on evidence of compromise.[^sm]

## Finding leaked secrets

OWASP recommends detecting secrets before they are committed (in the editor or a pre-commit hook), treating secrets as part of the attack surface in threat modeling, using more than one detection tool, and covering every kind of secret: config files, connection strings, API keys, private keys, session tokens and platform-specific types.[^sm] Detection is imperfect: formats with consistent shapes are caught easily, while human-chosen passwords may not match any rule.[^sm]

## When a secret leaks

Treat the secret as public from the moment it was exposed. OWASP's containment steps are revocation (immediately de-authorize the exposed key), rotation (issue a new one, preferably by automation), deletion from the exposed place, and logging who had access, when they used it and when it was last rotated.[^sm] OWASP says commit history can be rewritten to before the secret was introduced, but that this rewrites history and breaks other links to commits,[^sm] so it is a clean-up step after revocation, never a substitute.

## Traps that really bite

- **Debug and crash output.** Config dumps, error pages, and crash reports can include environment variables.[^sm]
- **A secrets manager as a single point of failure.** It sits on the critical path for start-up and for incident recovery, so design for its availability.[^sm]

Encryption keys are secrets with extra rules; see [applied cryptography](applied_cryptography.md).

**Defending it in operation:** [Workload Identity and Least-Privilege Cloud Access](../../defensive_security/identity_and_access/workload_identity.md); after a leak, [The Security Incident Response Lifecycle](../../defensive_security/incident_response/incident_response_lifecycle.md) (Defensive Security).

## References

[^sm]: OWASP Cheat Sheet Series Team, *Secrets Management Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html (accessed 2026-12-11).
[^12f]: Adam Wiggins, *The Twelve-Factor App: III. Config*. https://12factor.net/config (accessed 2026-12-11).
[^exec]: The Go Authors, *Package os/exec*, type Cmd, field Env. https://pkg.go.dev/os/exec (accessed 2026-12-11).
