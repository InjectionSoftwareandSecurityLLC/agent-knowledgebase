---
title: Secure Defaults and Least Privilege
summary: The design principles behind most secure software (deny by default, least privilege, complete mediation, simple mechanisms) and how they show up as configuration, error handling and resource limits.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/threat_model/SKILL.md
  - ../../../skills/engineering/secure_coding/web_app_hardening/SKILL.md
external: []
last_verified: 2026-12-11
---

# Secure Defaults and Least Privilege

> **In short:** Most security failures are a default that was too open, a privilege that was too broad, or an error path that failed in the attacker's favour. Make the safe thing the default, give every program and user only what the job needs, check every access, and when something goes wrong, stop in the closed state.

## The classic principles

In their paper *The Protection of Information in Computer Systems*, Saltzer and Schroeder list design principles that have outlived the systems they were written for. Several are worth knowing by name:[^ss]

| Principle | What it asks for |
|---|---|
| Economy of mechanism | Keep the design as simple and small as possible |
| Fail-safe defaults | Base access decisions on permission rather than exclusion: the default is no access |
| Complete mediation | Check every access to every object for authority |
| Open design | The design should not be secret; protection rests on keys and passwords, not ignorance of the mechanism |
| Separation of privilege | Where feasible, require two keys rather than one |
| Least privilege | Every program and user operates with the least set of privileges necessary for the job |
| Least common mechanism | Minimize the mechanism shared between users and depended on by all |
| Psychological acceptability | Design the human interface so people routinely and automatically apply protections correctly |

Their reason for economy of mechanism is that design and implementation errors that open unwanted access paths do not show up in normal use, so a smaller mechanism leaves fewer places to look.[^ss]

## Secure defaults

A default is a decision made for everyone who never changes it. OWASP's *Security Misconfiguration* category lists what goes wrong: unnecessary features, ports, accounts and sample pages left enabled; default accounts and passwords unchanged; error handling that reveals stack traces; security settings left at insecure values; and excessive prioritisation of backward compatibility that leads to insecure configuration.[^a02]

Practical consequences:

- **Ship closed.** A new route requires authentication unless someone writes down that it is public. The code in [access control](access_control_and_ssrf.md) does this with an allowlist of public paths.
- **Bind narrowly.** A development server should listen on loopback, not on every interface, until someone chooses otherwise. (This is a judgement; no source sets a rule.)
- **Make unsafe options awkward and visible.** Go names its certificate-check bypass `InsecureSkipVerify`, and its documentation confines it to testing or custom verification.[^gotls]
- **One hardening recipe.** OWASP asks for a repeatable, automated hardening process, a minimal platform without unneeded features or samples, identical configuration in development, QA and production with different credentials in each, and automated verification of the settings.[^a02]
- **Prefer the platform's short-lived identity** to embedding static keys in code, configuration or pipelines.[^a02] See [secrets management](secrets_management.md).

## Least privilege in practice

The principle applies at three levels:

- **Users and roles.** Grant what the role needs and no more; it is easier to add permissions than to take them back later.[^authz]
- **Processes.** OWASP's command-injection guidance says to run applications with the lowest privileges that the task requires, and to use isolated accounts with limited privileges for a single task where possible.[^cmd]
- **Credentials.** One credential per purpose, short-lived where possible, scoped to the resources it needs.[^a02]

A process with narrow privileges turns many bugs into small ones: the same injection flaw does less damage when the account behind it can read one table, not all of them, and run no commands.

OWASP also recommends segmenting the architecture, with segmentation, containerization or cloud security groups to separate components or tenants.[^a02]

## Fail closed

OWASP's 2025 category *Mishandling of Exceptional Conditions* describes programs that do not prevent, detect or respond well to unusual situations, with results ranging from crashes to vulnerabilities. Its prevention advice includes handling each error where it occurs, rolling back an entire transaction rather than recovering part-way (failing closed), handling errors in one central place the same way each time, and putting limits on everything: "Nothing in information technology should be limitless."[^a10]

Two Go habits follow. First, an authorization function that returns an error must be treated as a denial, never as *no rule matched, so allow*. Second, put a ceiling on any input the caller controls:

<!-- check: run -->
```go
package main

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
)

func upload(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, 1024) // refuse bodies over 1 KiB
	if _, err := io.ReadAll(r.Body); err != nil {
		http.Error(w, "request too large", http.StatusRequestEntityTooLarge)
		return
	}
	fmt.Fprintln(w, "stored")
}

func main() {
	for _, n := range []int{100, 5000} {
		req := httptest.NewRequest("POST", "/upload", strings.NewReader(strings.Repeat("x", n)))
		rec := httptest.NewRecorder()
		upload(rec, req)
		fmt.Printf("%d bytes: %d\n", n, rec.Code)
	}
}
```

<!-- check: output -->
```text
100 bytes: 200
5000 bytes: 413
```

`http.MaxBytesReader` is intended for limiting the size of incoming request bodies.[^go-http] Timeouts, header limits and graceful shutdown for the same server are in [HTTP services in Go](../languages/go/http_services.md).

## Show less to the outside

A common pattern is to keep the full error in the log, tagged with an identifier, and return a short generic message carrying that identifier to the user. OWASP lists stack traces and over-informative errors as a misconfiguration, and suggests a central handler as a backstop to intercept excessive error messages.[^a02] Log failed access checks so repeated denials can raise an alert.[^a01]

## Traps that really bite

- **Deny rules instead of allow rules.** A list of forbidden things is incomplete by construction; a list of permitted things fails closed.[^ss]
- **Trusting the framework default** without checking it. OWASP's authorization sheet prefers explicit configuration to relying on defaults that may change.[^authz]
- **Environments that differ.** OWASP asks for development, QA and production to be configured identically, with different credentials in each.[^a02]
- **Catching an error and carrying on** as if the check had passed; OWASP counts inconsistent or missing exception handling as a way systems fall into an unpredictable state.[^a10]
- **Defaults that need a human to remember**, such as *remember to add the auth middleware*. Put it in the router so forgetting is safe.

## References

[^ss]: Jerome H. Saltzer and Michael D. Schroeder, *The Protection of Information in Computer Systems*, section I.A.3, design principles. https://web.mit.edu/Saltzer/www/publications/protection/Basic.html (accessed 2026-12-11).
[^a02]: OWASP Top 10 Team, *A02:2025 Security Misconfiguration*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A02_2025-Security_Misconfiguration/ (accessed 2026-12-11).
[^a10]: OWASP Top 10 Team, *A10:2025 Mishandling of Exceptional Conditions*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A10_2025-Mishandling_of_Exceptional_Conditions/ (accessed 2026-12-11).
[^a01]: OWASP Top 10 Team, *A01:2025 Broken Access Control*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A01_2025-Broken_Access_Control/ (accessed 2026-12-11).
[^authz]: OWASP Cheat Sheet Series Team, *Authorization Cheat Sheet*, sections Enforce Least Privileges and Deny by Default. https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html (accessed 2026-12-11).
[^cmd]: OWASP Cheat Sheet Series Team, *OS Command Injection Defense Cheat Sheet*, Additional Defenses. https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html (accessed 2026-12-11).
[^gotls]: The Go Authors, *Package crypto/tls*, type Config. https://pkg.go.dev/crypto/tls (accessed 2026-12-11).
[^go-http]: The Go Authors, *Package net/http*, MaxBytesReader. https://pkg.go.dev/net/http (accessed 2026-12-11).
