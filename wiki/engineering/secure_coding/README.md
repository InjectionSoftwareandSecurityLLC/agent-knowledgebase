---
sensitivity: public
---

# Secure Coding

How to build software that resists attack: the threats to plan for, the defences that work, and the traps that undo them. This section is the builder's side only; defending what you run (pipelines, hardening, detection, incidents) is in [Defensive Security](../../defensive_security/README.md). The matching how-to skills are in [skills/engineering/secure_coding](../../../skills/engineering/secure_coding/README.md).

| Article | What it explains |
|---|---|
| [Threat Modeling](threat_modeling.md) | The four questions, data flow diagrams, STRIDE, and turning threats into requirements |
| [Injection and Input Validation](injection_and_input_validation.md) | Parameterized queries, argument lists, traversal-resistant file access, and what validation can and cannot do |
| [Browser Security](browser_security.md) | Same-origin policy, XSS, CSP, CSRF, CORS and cookie attributes |
| [Access Control and SSRF](access_control_and_ssrf.md) | Deny by default, object-level checks, roles against attributes, and safe outbound requests |
| [Password Storage and Login](password_storage_and_login.md) | Argon2id and its alternatives, NIST password rules, and a login that leaks nothing |
| [Applied Cryptography](applied_cryptography.md) | Randomness, authenticated encryption and nonces, key derivation, MACs and TLS |
| [Secrets Management](secrets_management.md) | Where secrets may live, loading and redacting them, rotation, and response to a leak |
| [Software Supply Chain](software_supply_chain.md) | Lockfiles, hashes, install scripts, typosquatting, SBOMs, SLSA and signing |
| [Memory Safety and Languages](memory_safety_and_languages.md) | Memory-bug classes, where each language's guarantees stop, and hardening C |
| [Secure Defaults and Least Privilege](secure_defaults_and_least_privilege.md) | Saltzer and Schroeder's principles, secure configuration, failing closed |
