---
name: dump_credentials
description: >
  Gather credential material already present on a compromised host: OS
  caches and memory, insecurely stored plaintext, and password-store
  artifacts. Use once an engagement has a foothold on a target system and
  scope allows credential-access actions on it.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/credentials/credential_dumping.md
external: []
---

# Dump Credentials

**Use this when:** an engagement already has a foothold (interactive access, code execution, or equivalent) on an in-scope host, and the rules of engagement allow credential-access actions on it.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). This skill assumes a foothold already exists; it never establishes one — that's initial access/exploitation territory, out of this skill's scope.
- This technique has no live login to protect, so there's no lockout risk the way there is for spraying or brute forcing — but it does touch the host directly (reading process memory, registry hives, files), so stability and detection risk on that host are the operational concerns instead.
- Dual-use tooling (the same tools a defender's own IR team would use) is normal here; that doesn't relax the authorization requirement.
- Treat everything recovered as the client's sensitive data under the engagement's data-handling terms from the moment it's read, not just once it's written to a report.
- Note *where* each credential was found (process, file path, store) as part of the finding — the location is itself evidence of an exposure the client needs to fix, separate from the credential's validity.

## Steps
1. Confirm the host is in scope and credential-access actions are listed as allowed for it ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
2. Decide which of the three sources applies, since the technique differs by source:
   - **OS caches/memory** (T1003) — process memory (e.g. LSASS on Windows), registry hives (SAM), or OS files (`/etc/shadow` on Linux). Expect hashes more often than plaintext; hand those to [crack_hashes](../crack_hashes/SKILL.md).
   - **Insecurely stored plaintext** (T1552) — search likely locations: shell history, config files, scripts, scheduled-task definitions, private key files. This is opportunistic, not a single tool run.
   - **Password stores** (T1555) — browser-saved passwords, OS-level credential managers, and any password-manager vault or cloud secrets store the host has access to.
3. Extract the material with the tooling appropriate to the host and source; prefer read-only extraction over anything that modifies the target process or file.
4. Record source, location, and extraction method for each item found, alongside the item itself, in the engagement's evidence store.
5. Route each recovered item to its next step: a hash to [crack_hashes](../crack_hashes/SKILL.md), a plaintext credential to validation (confirm it still authenticates) before reporting, a reused-looking credential to the data-handling process rather than to further testing on your own initiative.
6. Clean up anything written to the host during extraction, per the engagement's rules, before moving on.

## Decisions
- If the host isn't explicitly listed for credential-access actions, even though it's in scope for other testing → stop and ask; don't assume broader scope than what's written.
- If material is found for an account or system outside scope (e.g. a saved credential for an out-of-scope third-party service) → report it, don't use it.
- If extraction risks crashing or destabilizing the host (e.g. a memory-read technique known to be unstable on the target's patch level) → prefer a less invasive source first, and get sign-off before anything with real crash risk.
- If unsure → grill the maintainer.
