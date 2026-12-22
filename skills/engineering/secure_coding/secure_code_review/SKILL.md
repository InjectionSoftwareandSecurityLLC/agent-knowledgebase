---
name: secure_code_review
description: >
  Review code or a diff for security defects: injection, path traversal,
  missing access checks, SSRF, browser-side flaws and memory-safety hazards.
  Use when reviewing a change, auditing a service you are about to extend, or
  checking code you just wrote.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/secure_coding/threat_modeling.md
  - ../../../../wiki/engineering/secure_coding/injection_and_input_validation.md
  - ../../../../wiki/engineering/secure_coding/browser_security.md
  - ../../../../wiki/engineering/secure_coding/access_control_and_ssrf.md
  - ../../../../wiki/engineering/secure_coding/memory_safety_and_languages.md
external: []
---

# Secure Code Review

**Use this when:** reading any change that touches input handling, queries, commands, files, outbound requests, auth, templates or native code. Scope: universal; examples are Go and Python, with a C section.

## Rules
Trace each untrusted input (request fields, headers, file names, uploaded content, environment, anything from another service) to where it is used. At each sink, require the structural fix:

- **SQL:** placeholders for values (`?` or the driver's marker, args passed separately). Never string-build. Sort columns, table names and `ASC`/`DESC` come from a fixed map.
- **Commands:** no shell. Go `exec.Command(prog, args...)`; Python `subprocess.run([...])` with no `shell=True`. Reject values starting with `-` or put `--` before them. Prefer a library call to a command.
- **Files:** a name from outside never goes through `filepath.Join` alone. Go: `os.OpenRoot` (1.24+), else `filepath.IsLocal`. Reject, do not strip.
- **HTML:** Go `html/template`, never `text/template`, for HTML. Python templates with autoescape on. Raw-HTML escape hatches (`dangerouslySetInnerHTML`, `innerHTML`, `template.HTML`) need a sanitizer and a comment.
- **Redirects, links and headers:** build absolute URLs from configuration, not `Host`. Reject CR, LF and NUL in anything written into a header.
- **Object access:** every lookup by ID also filters by the caller (`WHERE id = ? AND owner = ?`). Missing and forbidden give the same response.
- **Writes:** bind request bodies to a type with only the editable fields; unknown fields rejected.
- **Outbound requests to user-supplied URLs:** allowlist the destination; otherwise a dialer-level check of the connected IP (Go `net.Dialer.Control`), redirects off, and block loopback, private, link-local and metadata addresses.
- **Errors and logs:** no secrets, tokens or passwords in log lines or error text; errors to the client are generic.
- **Comparisons of secrets or tags:** `subtle.ConstantTimeCompare` / `hmac.compare_digest`.
- **Randomness for tokens:** `crypto/rand` / `secrets`, never `math/rand` / `random`.
- **Size limits** before parsing: `http.MaxBytesReader`, parser depth limits.

## Steps
1. List the entry points in the diff and the trust boundary each crosses.
2. For each, follow the data to its sinks and apply the matching rule above.
3. Check that tests exist for the access rule: two users, A's objects requested as B.
4. Native code (C, C++, `unsafe`, cgo, `ctypes`): every copy and index has an explicit size and a failure path; build flags per the compiler hardening list; sanitizer and fuzz run in test builds.
5. Go: `go vet ./...`, `go test -race ./...`, `go run golang.org/x/vuln/cmd/govulncheck@latest ./...`.
6. Write findings as sink, input, and the fix; do not mark "validated input" as a fix for injection.

## Decisions
- If input is "already validated" earlier → still use the structural fix at the sink.
- If the code only checks that the user is logged in → it is missing an object-level check.
- If a language escape hatch (`unsafe`, `shell=True`, `InsecureSkipVerify`) appears → ask for the reason in the change; default is to remove it.
- If it is a design flaw rather than a code flaw → open a threat-model update instead of patching around it.
- If unsure → grill the maintainer.
