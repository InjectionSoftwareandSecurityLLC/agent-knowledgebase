# Security Policy

## Scope & threat model

- **KB// Harness** orchestrates local AI coding CLIs with shell and filesystem access on the host machine.
- It binds strictly to `127.0.0.1` by default and requires scrypt password authentication + CSRF protection + optional TOTP 2FA.
- **Tailscale Serve** (private tailnet HTTPS, never Tailscale Funnel) is the only supported out-of-the-box remote access configuration. Exposing KB// Harness directly to the public internet is unsupported and strongly discouraged.

## Reporting a vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities in KB// Harness or KB// Wiki (auth bypass, CSRF/origin bypass, command injection, path traversal, or secret leakage). Report privately to the maintainer via GitHub Security Advisories on this repository with reproduction steps and affected versions.
