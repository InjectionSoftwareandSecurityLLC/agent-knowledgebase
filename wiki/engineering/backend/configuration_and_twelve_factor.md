---
title: Configuration and the Twelve-Factor App
summary: How to configure a service across environments without baking settings or secrets into the code, following the twelve-factor separation of config from code.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/build_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Configuration and the Twelve-Factor App

> **In short:** Configuration is everything that differs between running the same code in development, staging and production — database URLs, credentials, feature flags, hostnames. The twelve-factor rule is to keep config out of the code and supply it from the environment, so one build runs anywhere by changing only its inputs. Secrets are config too, and get extra care. The test: could you open-source the codebase right now without leaking anything?

A service runs in several places with the same code but different settings. Where those settings live decides whether a deploy is a config change or a code change, and whether a secret ends up in your git history.

## Separate config from code

The Twelve-Factor App states it plainly: storing config as constants in code "is a violation of twelve-factor, which requires strict separation of config from code",[^12f] because "[c]onfig varies substantially across deploys, code does not".[^12f] The recommended mechanism is to "[s]tore config in the environment"[^env] — environment variables the process reads at startup. One built artifact then runs in every environment; only its inputs change.

The litmus test twelve-factor offers is sharp: could the codebase be made open-source at any moment without exposing any credentials? If not, a secret is in the code.

## What is config, what isn't

- **Config** is anything that changes between deploys: connection strings, credentials, external URLs, bucket names, feature flags, log level, the port to bind.
- **Not config** is anything the same in every environment — that's code or a constant, and belongs in the repo. Over-externalising invariant values just adds knobs nobody turns.

A good shape: the app reads its config once at startup into a typed structure, validates it (fail fast and loudly if a required value is missing), and passes it down — rather than reading environment variables scattered through the code.

## Environment variables, files, or a config service

Twelve-factor says environment variables; practice is more nuanced, and both can be right:

- **Environment variables** are simple, language-agnostic, and unlikely to be committed by accident. Their weaknesses: they're visible to the whole process and child processes, can leak into logs and crash dumps, and are awkward for large or structured config.
- **Config files** (mounted, not committed) suit structured settings and are what some guidance prefers specifically for secrets, because they're easier to scope and rotate.
- **A secrets manager / config service** (Vault, cloud secret stores) is the mature answer for secrets at scale: central, access-controlled, auditable, rotatable.

A reasonable default: environment variables for plain settings, and a file or secrets manager for credentials. The deeper treatment of secrets — never in the repo, rotation, scoping — is in [secrets management](../secure_coding/secrets_management.md).

## Rules

- **Never commit a secret.** Not in code, not in a committed `.env`, not in the git history (which remembers even after you delete it). Add secret file patterns to `.gitignore` from the first commit.
- **Validate config at startup.** A missing or malformed required value should stop the app immediately with a clear message, not surface as a mysterious failure under load.
- **Provide a documented example** (`.env.example` listing every variable with safe placeholder values) so a new developer knows what's needed without seeing real secrets.
- **Don't log config.** It's the easiest way to leak a secret into a log aggregator.
- **One artifact, many environments.** If you're building different binaries per environment, config has leaked into the build.

## Further reading

- Adam Wiggins, [*The Twelve-Factor App*, Config](https://12factor.net/config): the original, short and clear.
- [Secrets management](../secure_coding/secrets_management.md): how to handle the config that must stay secret.

## References

[^12f]: A. Wiggins, *The Twelve-Factor App*, III. Config. https://12factor.net/config (accessed 2026-12-11).
[^env]: *The Twelve-Factor App*, III. Config, "Store config in the environment". https://12factor.net/config (accessed 2026-12-11).
